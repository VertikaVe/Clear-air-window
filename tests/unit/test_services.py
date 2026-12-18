import pytest
from clearair.config import Settings
from clearair.container import build_dashboard_service
from clearair.errors import NotConfiguredError, ProviderError

from .. import fakes


def service(session, key="test-key"):
    settings = Settings(openaq_api_key=key, http_retries=0)
    return build_dashboard_service(settings, session=session, clock=lambda: session.now)


def stations(session, **kwargs):
    return service(session, **kwargs).stations(fakes.LAT, fakes.LON)


def test_stations_sorted_by_distance_with_metadata_and_inactive_hidden():
    result = stations(fakes.FakeSession())
    assert [s["name"] for s in result["stations"]] == ["Near Test Station", "Far Test Station"]
    near = result["stations"][0]
    assert near["distance_km"] == pytest.approx(1.11, abs=0.02)
    assert (near["lat"], near["lon"]) == (fakes.LAT + 0.01, fakes.LON)
    assert near["pm2_5"] == 88.0 and near["pm2_5_at"] == "2026-12-17T06:10:00Z"
    assert near["average_24h"]["values"] == {"pm2_5": 75.0, "pm10": 75.0}
    assert result["inactive_hidden"] == 1


def test_station_output_never_claims_an_aqi():
    for station in stations(fakes.FakeSession())["stations"]:
        assert not any("aqi" in key.lower() or key == "index" for key in station)


def test_api_key_goes_in_the_header_only():
    session = fakes.FakeSession()
    stations(session)
    for call in session.calls:
        assert call["headers"]["X-API-Key"] == "test-key"
        assert "test-key" not in call["url"] + str(call["params"])


def test_missing_key():
    with pytest.raises(NotConfiguredError):
        stations(fakes.FakeSession(), key="")


def test_invalid_key():
    with pytest.raises(ProviderError, match="API key"):
        stations(fakes.FakeSession(locations=fakes.down(401)))


def test_empty_station_results():
    result = stations(fakes.FakeSession(locations=fakes.FakeResponse({"results": []})))
    assert result["stations"] == [] and result["found"] == 0


@pytest.mark.parametrize("results", [
    [], [{"sensorsId": 11, "value": -999, "datetime": {"utc": "2026-12-17T06:00:00Z"}}],
    [{"sensorsId": 11, "value": None, "datetime": {"utc": "2026-12-17T06:00:00Z"}}],
    [{"nonsense": True}],
])
def test_missing_measurements_stay_missing(results):
    session = fakes.FakeSession(latest=fakes.FakeResponse({"results": results}),
                                hours=fakes.FakeResponse({"results": []}))
    near = stations(session)["stations"][0]
    assert near["pm2_5"] is None and near["pm10"] is None and near["observed_at"] is None
    assert near["freshness"]["status"] == "unknown" and near["average_24h"] is None


def test_short_history_gives_no_average():
    session = fakes.FakeSession(hours=fakes.FakeResponse(fakes.hours_body(count=10)))
    assert stations(session)["stations"][0]["average_24h"] is None


def test_one_station_failing_does_not_hide_the_others():
    session = fakes.FakeSession(latest=[fakes.down(500), fakes.FakeResponse(fakes.latest_body(2))])
    result = stations(session)["stations"]
    assert result[0]["error"] and result[1]["pm2_5"] == 88.0


def test_malformed_station_records_are_skipped():
    body = fakes.locations_body()
    body["results"].append({"id": "x"})
    body["results"].append(None)
    result = stations(fakes.FakeSession(locations=fakes.FakeResponse(body)))
    assert len(result["stations"]) == 2


@pytest.mark.parametrize("key,body", [
    ("air", {}), ("air", {"hourly": {"time": [1, 2], "pm2_5": [1]}}), ("air", {"hourly": {"time": []}}),
])
def test_malformed_forecast(key, body):
    with pytest.raises(ProviderError):
        service(fakes.FakeSession(**{key: fakes.FakeResponse(body)})).current_air(1, 1, "us")


def test_all_null_forecast_is_unavailable_not_zero():
    body = fakes.air_body()
    for name, column in body["hourly"].items():
        if name != "time":
            body["hourly"][name] = [None] * len(column)
    with pytest.raises(ProviderError, match="No current"):
        service(fakes.FakeSession(air=fakes.FakeResponse(body))).current_air(1, 1, "us")


def test_outdated_forecast_is_rejected():
    old = fakes.air_body(now=fakes.NOW.replace(month=11))
    with pytest.raises(ProviderError, match="current time"):
        service(fakes.FakeSession(air=fakes.FakeResponse(old))).current_air(1, 1, "us")


def test_search_with_no_matches():
    session = fakes.FakeSession(geo=fakes.FakeResponse({"generationtime_ms": 1}))
    assert service(session).search("zzzz") == []


def test_responses_are_cached():
    session = fakes.FakeSession()
    dashboard = service(session)
    dashboard.current_air(1, 1, "us")
    dashboard.current_air(1, 1, "eu")
    assert len(session.calls) == 1


def test_unit_symbol_variants_are_accepted():
    body = fakes.locations_body()
    for item in body["results"]:
        for sensor in item["sensors"]:
            sensor["parameter"]["units"] = sensor["parameter"]["units"].replace("µ", "μ")  # Greek mu
    assert len(stations(fakes.FakeSession(locations=fakes.FakeResponse(body)))["stations"]) == 2
