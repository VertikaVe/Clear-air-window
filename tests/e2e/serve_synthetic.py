"""Runs the real app against a local stub that serves SYNTHETIC data (for screenshots and browser tests only)."""
import json
import os
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "backend"))
from tests import fakes  # noqa: E402


class Stub(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path); now = datetime.now(timezone.utc); q = parse_qs(url.query)
        if url.path == "/air":
            body = fakes.air_body(now, int(q["past_days"][0]), int(q["forecast_days"][0]))
        elif url.path == "/weather":
            body = fakes.weather_body(now)
        elif url.path == "/geo":
            body = fakes.GEOCODE
        elif url.path == "/v3/locations":
            body = fakes.locations_body(now)
        elif url.path.endswith("/latest"):
            body = fakes.latest_body(int(url.path.split("/")[-2]), now)
        elif url.path.endswith("/hours"):
            body = fakes.hours_body(now)
        else:
            body = {}
        data = json.dumps(body).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def log_message(self, *a):
        pass


def main(port):
    stub = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=stub.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{stub.server_address[1]}"
    os.environ.update(OPEN_METEO_AIR_URL=f"{base}/air", OPEN_METEO_WEATHER_URL=f"{base}/weather",
                      OPEN_METEO_GEOCODING_URL=f"{base}/geo", OPENAQ_URL=f"{base}/v3", OPENAQ_API_KEY="synthetic",
                      DATABASE_PATH=os.environ.get("DATABASE_PATH", "/tmp/synthetic.db"), PORT=str(port))
    from clearair.api.app import create_app
    from waitress import serve
    serve(create_app(), host="127.0.0.1", port=port)


if __name__ == "__main__":
    main(int(sys.argv[1]))
