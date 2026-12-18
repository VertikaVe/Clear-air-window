import pytest

from .. import fakes

HERE = f"lat={fakes.LAT}&lon={fakes.LON}"


def test_static_frontend_and_security_headers(client):
    page = client.get("/")
    assert page.status_code == 200 and b"Clear Air Window" in page.data
    assert "default-src 'self'" in page.headers["Content-Security-Policy"]
    for asset in ("/js/main.js", "/js/views.js", "/css/styles.css", "/vendor/chart.umd.js"):
        assert client.get(asset).status_code == 200


def test_health_and_config(client):
    assert client.get("/api/health").json["status"] == "ok"
    assert client.get("/api/config").json["stations_enabled"] is True


@pytest.mark.parametrize("scale,value_field", [("us", "us_aqi"), ("eu", "european_aqi"), ("in", None)])
def test_overview(client, scale, value_field):
    body = client.get(f"/api/overview?{HERE}&scale={scale}").json
    air = body["air"]
    assert air["aqi"]["scale"] == scale and air["pm2_5"] > 0 and air["pm10"] > 0
    if value_field:
        assert air["aqi"]["value"] == air[value_field]["value"]
    assert air["us_aqi"]["system"] == "US AQI" and air["european_aqi"]["system"] == "European AQI"
    assert air["kind"] == "model" and "not a sensor" in air["source"] and air["uncertainty"]
    assert body["weather"]["temperature_2m"] == 19.2 and len(body["weather"]["hourly"]) == 24
    assert body["errors"] == {}


@pytest.mark.parametrize("path", [
    f"/api/windows?{HERE}&activity=run&duration=2&sensitive=1", f"/api/history?{HERE}&days=14",
    f"/api/stations?{HERE}", "/api/search?q=Test",
    "/api/compare?p=28.6,77.2,A&p=19.0,72.8,B%2C%20west",
])
def test_read_endpoints(client, path):
    assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", [
    "/api/overview", "/api/overview?lat=100&lon=0", "/api/overview?lat=1&lon=x",
    f"/api/overview?{HERE}&scale=cn", "/api/search?q=a", f"/api/windows?{HERE}&activity=swim",
    f"/api/windows?{HERE}&duration=9", f"/api/windows?{HERE}&earliest=10&latest=10",
    f"/api/history?{HERE}&days=1000", "/api/compare?p=1,1,A", "/api/compare?p=1,1&p=2,2",
    "/api/places/nothex/snapshots",
])
def test_invalid_input(client, path):
    response = client.get(path)
    assert response.status_code == 400
    assert response.json["error"]["code"] == "invalid_request"


def test_unknown_route_and_method_are_json(client):
    assert client.get("/api/nope").status_code == 404
    assert client.put("/api/places").status_code == 405


def test_place_lifecycle(client):
    first = client.post("/api/places", json={"name": "Home", "lat": 28.6, "lon": 77.2})
    assert first.status_code == 201
    client.post("/api/places", json={"name": "Home again", "lat": 28.6, "lon": 77.2})
    places = client.get("/api/places").json["places"]
    assert [p["name"] for p in places] == ["Home again"]
    pid = places[0]["id"]
    assert client.get(f"/api/places/{pid}/snapshots").json == {"snapshots": []}
    assert client.delete(f"/api/places/{pid}").status_code == 204
    assert client.delete(f"/api/places/{pid}").status_code == 404


def test_place_validation_and_limit(client):
    assert client.post("/api/places", data="name=x&lat=1&lon=1",
                       content_type="application/x-www-form-urlencoded").status_code == 400
    assert client.post("/api/places", json=[1]).status_code == 400
    assert client.post("/api/places", json={"name": "x" * 9000, "lat": 1, "lon": 1}).status_code in (400, 413)
    for i in range(20):
        assert client.post("/api/places", json={"name": f"p{i}", "lat": i, "lon": 0}).status_code == 201
    assert client.post("/api/places", json={"name": "extra", "lat": 50, "lon": 0}).status_code == 409


def test_sql_like_names_are_stored_as_text(client):
    name = "Robert'); DROP TABLE places;--"
    client.post("/api/places", json={"name": name, "lat": 1, "lon": 1})
    assert client.get("/api/places").json["places"][0]["name"] == name


def test_weather_failure_still_returns_air(make_app):
    client = make_app(fakes.FakeSession(weather=fakes.down())).test_client()
    body = client.get(f"/api/overview?{HERE}").json
    assert body["weather"] is None and body["air"] and "weather" in body["errors"]
    windows = client.get(f"/api/windows?{HERE}").json
    assert windows["weather_considered"] is False and windows["windows"]


def test_air_failure_still_returns_weather(make_app):
    body = make_app(fakes.FakeSession(air=fakes.TIMEOUT)).test_client().get(f"/api/overview?{HERE}").json
    assert body["air"] is None and body["weather"] and "in time" in body["errors"]["air"]


@pytest.mark.parametrize("failure,status,code", [
    (fakes.TIMEOUT, 504, "provider_timeout"),
    (fakes.down(500), 502, "provider_error"),
    (fakes.FakeResponse({}, 429, {"Retry-After": "90"}), 429, "rate_limited"),
])
def test_total_provider_failure(make_app, failure, status, code):
    client = make_app(fakes.FakeSession(air=failure, weather=failure)).test_client()
    response = client.get(f"/api/overview?{HERE}")
    assert response.status_code == status and response.json["error"]["code"] == code
    assert "air" not in response.json


def test_compare_reports_partial_failure(make_app):
    session = fakes.FakeSession(air=[fakes.down(), fakes.FakeResponse(fakes.air_body())])
    body = make_app(session).test_client().get("/api/compare?p=1,1,A&p=2,2,B").json
    assert sorted(bool(r["error"]) for r in body["results"]) == [False, True]
    assert body["results"][-1]["error"]  # failures sort last


def test_stations_without_key(make_app):
    client = make_app(key="").test_client()
    response = client.get(f"/api/stations?{HERE}")
    assert response.status_code == 503 and "OPENAQ_API_KEY" in response.json["error"]["message"]
    assert client.get(f"/api/overview?{HERE}").status_code == 200


def test_own_rate_limit(make_app):
    client = make_app(api_rate_limit_per_minute=2).test_client()
    assert [client.get("/api/config").status_code for _ in range(3)] == [200, 200, 429]
    assert client.get("/").status_code == 200


def test_unexpected_errors_do_not_leak(make_app):
    app = make_app()
    app.testing = False
    app.extensions["dashboard_service"].search = lambda q: (_ for _ in ()).throw(RuntimeError("secret detail"))
    response = app.test_client().get("/api/search?q=abc")
    assert response.status_code == 500 and b"secret detail" not in response.data


def test_unknown_host_is_rejected(client):
    assert client.get("/api/config", headers={"Host": "evil.example"}).status_code == 400
    assert client.get("/api/config", headers={"Host": "localhost:5000"}).status_code == 200
