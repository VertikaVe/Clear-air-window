"""Real processes and real sockets: startup, timeouts, the Lambda handler and DynamoDB over HTTP."""

import json
import os
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest
import requests
from clearair.errors import ProviderTimeoutError
from clearair.utils.http_client import HttpClient

from .. import fakes
from ..conftest import ROOT


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Stub(BaseHTTPRequestHandler):
    """Local HTTP stand-in for the providers, serving synthetic data for the current time."""

    def do_GET(self):
        url = urlparse(self.path)
        now = datetime.now(timezone.utc)
        if url.path == "/slow":
            time.sleep(1.5)
        if url.path == "/air":
            query = parse_qs(url.query)
            body = fakes.air_body(now, int(query["past_days"][0]), int(query["forecast_days"][0]))
        elif url.path == "/weather":
            body = fakes.weather_body(now)
        else:
            body = {}
        data = json.dumps(body).encode()
        try:
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except OSError:
            pass  # the client gave up (timeout test)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def stub():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def test_real_network_timeout(stub):
    with pytest.raises(ProviderTimeoutError):
        HttpClient(timeout=0.3, retries=0).get_json("Stub", f"{stub}/slow")


def clean_env(tmp_path, **extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OPENAQ_", "AWS_", "STORAGE_", "DYNAMODB_"))}
    env.update(DATABASE_PATH=str(tmp_path / "run.db"), PYTHONUNBUFFERED="1", OPENAQ_API_KEY="",
               STORAGE_BACKEND="sqlite", **extra)
    return env


def test_run_py_starts_and_serves_without_any_keys(tmp_path, stub):
    port = free_port()
    env = clean_env(tmp_path, PORT=str(port), OPEN_METEO_AIR_URL=f"{stub}/air",
                    OPEN_METEO_WEATHER_URL=f"{stub}/weather")
    process = subprocess.Popen([sys.executable, str(ROOT / "run.py")], cwd=tmp_path, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                requests.get(f"{base}/api/health", timeout=1)
                break
            except requests.ConnectionError:
                time.sleep(0.2)
        assert requests.get(base, timeout=5).status_code == 200
        overview = requests.get(f"{base}/api/overview?lat=28.6&lon=77.2", timeout=10).json()
        assert overview["air"]["aqi"]["value"] and overview["weather"]
    finally:
        process.terminate()
        process.wait(10)


def test_run_py_explains_bad_configuration(tmp_path):
    result = subprocess.run([sys.executable, str(ROOT / "run.py")], env=clean_env(tmp_path, PORT="nope"),
                            capture_output=True, text=True, timeout=30)
    assert result.returncode != 0 and "Configuration error: PORT" in result.stderr


def test_lambda_handler_with_dynamodb_over_http(monkeypatch, stub):
    """Same code path as `sam local invoke`, against an emulator on a real port."""
    server_module = pytest.importorskip("moto.server")
    port = free_port()
    server = server_module.ThreadedMotoServer(ip_address="127.0.0.1", port=port, verbose=False)
    server.start()
    try:
        monkeypatch.setenv("STORAGE_BACKEND", "dynamodb")
        monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", f"http://127.0.0.1:{port}")
        monkeypatch.setenv("OPEN_METEO_AIR_URL", f"{stub}/air")

        import lambda_collector
        from clearair.config import Settings
        from clearair.storage import create_storage

        storage = create_storage(Settings.from_env())
        assert lambda_collector.handler({}, None)["places"] == 0
        storage.add_place({"id": "b" * 16, "name": "Home", "latitude": 28.6, "longitude": 77.2,
                           "created_at": "2026-12-17T00:00:00Z"})
        assert lambda_collector.handler({}, None)["saved"] == 1
        assert storage.list_snapshots("b" * 16, "2000-01-01T00:00:00Z")[0]["source"] == "model"

        monkeypatch.setenv("OPEN_METEO_AIR_URL", "http://127.0.0.1:9/air")
        monkeypatch.setenv("HTTP_RETRIES", "0")
        with pytest.raises(RuntimeError, match="Nothing could be collected"):
            lambda_collector.handler({}, None)
    finally:
        server.stop()
