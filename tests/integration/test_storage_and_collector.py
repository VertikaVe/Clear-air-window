import pytest
from clearair.config import Settings
from clearair.container import build_dashboard_service
from clearair.errors import StorageError
from clearair.services.collector import collect_snapshots
from clearair.storage import create_storage
from clearair.storage.sqlite import SQLiteStorage

from .. import fakes

PLACE = {"id": "a" * 16, "name": "Home", "latitude": fakes.LAT, "longitude": fakes.LON,
         "created_at": "2026-12-01T00:00:00Z"}


@pytest.fixture(params=["sqlite", "dynamodb"])
def storage(request, tmp_path):
    if request.param == "sqlite":
        yield SQLiteStorage(str(tmp_path / "sub" / "s.db"), retention_days=3650)
        return
    moto = pytest.importorskip("moto")
    boto3 = pytest.importorskip("boto3")
    with moto.mock_aws():
        boto3.client("dynamodb", region_name="ap-south-1").create_table(
            TableName="ClearAirWindow", BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"},
                                  {"AttributeName": "sk", "AttributeType": "S"}],
        )
        yield create_storage(Settings(storage_backend="dynamodb"))


def test_places_and_snapshots(storage):
    storage.add_place(PLACE)
    storage.add_place({**PLACE, "name": "Renamed"})
    assert [p["name"] for p in storage.list_places()] == ["Renamed"]
    reading = {"place_id": PLACE["id"], "source": "model", "observed_at": "2026-12-17T06:00:00Z",
               "pm2_5": 61.5, "pm10": None, "us_aqi": 151}
    storage.save_snapshot(reading)
    storage.save_snapshot({**reading, "pm2_5": 62.0})  # same hour replaces
    saved = storage.list_snapshots(PLACE["id"], "2026-12-01T00:00:00Z")
    assert len(saved) == 1 and saved[0]["pm2_5"] == 62 and saved[0].get("pm10") is None
    assert storage.list_snapshots(PLACE["id"], "2027-01-01T00:00:00Z") == []
    assert storage.delete_place(PLACE["id"]) is True
    assert storage.list_snapshots(PLACE["id"], "2026-01-01T00:00:00Z") == []
    assert storage.delete_place(PLACE["id"]) is False


def dashboard(session, key="test-key"):
    settings = Settings(openaq_api_key=key, http_retries=0)
    return build_dashboard_service(settings, session=session, clock=lambda: session.now)


def test_collector_records_model_and_station_separately(storage):
    storage.add_place(PLACE)
    result = collect_snapshots(dashboard(fakes.FakeSession()), storage, "us", True)
    assert result == {"places": 1, "saved": 2, "failures": []}
    saved = {s["source"]: s for s in storage.list_snapshots(PLACE["id"], "2026-01-01T00:00:00Z")}
    assert saved["model"]["us_aqi"] and saved["model"]["eu_aqi"] and saved["model"]["in_aqi"]
    assert saved["station"]["pm2_5"] == 88 and saved["station"]["station_name"] == "Near Test Station"
    assert saved["station"].get("us_aqi") is None


def test_collector_writes_nothing_when_providers_fail(storage):
    storage.add_place(PLACE)
    session = fakes.FakeSession(air=fakes.TIMEOUT, locations=fakes.down())
    result = collect_snapshots(dashboard(session), storage, "us", True)
    assert result["saved"] == 0 and len(result["failures"]) == 2
    assert storage.list_snapshots(PLACE["id"], "2026-01-01T00:00:00Z") == []


def test_unusable_database(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(StorageError):
        SQLiteStorage(str(blocker / "db.sqlite"))


def test_dynamodb_emulator_not_running():
    pytest.importorskip("boto3")
    with pytest.raises(StorageError):
        create_storage(Settings(storage_backend="dynamodb", dynamodb_endpoint_url="http://127.0.0.1:9"))
