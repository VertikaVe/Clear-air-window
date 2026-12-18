import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from clearair.api.app import create_app
from clearair.config import Settings
from clearair.container import build_dashboard_service
from clearair.storage.sqlite import SQLiteStorage

from . import fakes


@pytest.fixture(autouse=True)
def isolate_environment(monkeypatch, request):
    """The developer's own keys and AWS credentials must never influence offline tests."""
    if request.node.get_closest_marker("live"):
        return
    for name in list(os.environ):
        if name.startswith(("OPENAQ_", "OPEN_METEO_", "AWS_", "DYNAMODB_", "STORAGE_", "DATABASE_")):
            monkeypatch.delenv(name)


@pytest.fixture
def make_app(tmp_path):
    def build(session=None, key="test-key", **settings_overrides):
        settings = Settings(openaq_api_key=key, database_path=str(tmp_path / "test.db"),
                            http_retries=0, **settings_overrides)
        session = session or fakes.FakeSession()
        service = build_dashboard_service(settings, session=session, clock=lambda: session.now)
        storage = SQLiteStorage(settings.database_path, retention_days=3650)
        app = create_app(settings, dashboard_service=service, storage=storage)
        app.testing = True
        return app

    return build


@pytest.fixture
def client(make_app):
    return make_app().test_client()
