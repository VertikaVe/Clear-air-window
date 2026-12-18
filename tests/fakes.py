"""SYNTHETIC test data in the providers' response shapes.

Nothing here is real air quality or weather. It is only used by tests; the application
never imports this module.
"""

import json
import math
from datetime import datetime, timedelta, timezone

import requests

UTC = timezone.utc
NOW = datetime(2026, 12, 17, 6, 40, tzinfo=UTC)  # 12:10 in India
OFFSET = 19800
LAT, LON = 28.6139, 77.2090


def _unix(moment):
    return int(moment.timestamp())


def _local_midnight(now, offset):
    local = now + timedelta(seconds=offset)
    return local.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(seconds=offset)


def air_body(now=NOW, past_days=2, forecast_days=4, offset=OFFSET):
    start = _local_midnight(now, offset) - timedelta(days=past_days)
    times = [start + timedelta(hours=i) for i in range((past_days + forecast_days) * 24)]
    # Daily cycle: dirtiest at 08:00 local, cleanest at 20:00.
    wave = [math.cos(((t.timestamp() + offset) / 3600 % 24 - 8) / 24 * 2 * math.pi) for t in times]
    columns = {
        "pm2_5": [round(60 + 35 * w, 1) for w in wave],
        "pm10": [round(110 + 60 * w, 1) for w in wave],
        "nitrogen_dioxide": [30.0] * len(times),
        "sulphur_dioxide": [10.0] * len(times),
        "ozone": [40.0] * len(times),
        "carbon_monoxide": [600.0] * len(times),
        "us_aqi": [round(150 + 20 * w) for w in wave],
        "european_aqi": [round(70 + 15 * w) for w in wave],
    }
    return {"utc_offset_seconds": offset, "hourly": {"time": [_unix(t) for t in times], **columns}}


def weather_body(now=NOW, offset=OFFSET):
    start = _local_midnight(now, offset)
    times = [start + timedelta(hours=i) for i in range(96)]
    n = len(times)
    hourly = {
        "time": [_unix(t) for t in times], "temperature_2m": [18.0] * n, "apparent_temperature": [18.0] * n,
        "relative_humidity_2m": [55] * n, "precipitation_probability": [0] * n, "precipitation": [0.0] * n,
        "weather_code": [1] * n, "wind_speed_10m": [6.0] * n, "uv_index": [2.0] * n, "is_day": [1] * n,
    }
    current = {
        "time": _unix(now - timedelta(minutes=10)), "temperature_2m": 19.2, "apparent_temperature": 18.4,
        "relative_humidity_2m": 52, "precipitation": 0.0, "weather_code": 1, "wind_speed_10m": 7.5,
        "wind_direction_10m": 290, "is_day": 1,
    }
    return {"utc_offset_seconds": offset, "current": current, "hourly": hourly}


GEOCODE = {"results": [{"name": "Testville", "admin1": "Test State", "country": "India",
                        "latitude": LAT, "longitude": LON}]}


def _stamp(moment):
    return {"utc": moment.strftime("%Y-%m-%dT%H:%M:%SZ"), "local": moment.isoformat()}


def location(station_id, name, lat, lon, last_seen):
    return {
        "id": station_id, "name": name, "isMonitor": True, "timezone": "Asia/Kolkata",
        "country": {"code": "IN", "name": "India"}, "provider": {"id": 1, "name": "Test Provider"},
        "coordinates": {"latitude": lat, "longitude": lon},
        "datetimeFirst": _stamp(last_seen - timedelta(days=400)), "datetimeLast": _stamp(last_seen),
        "sensors": [
            {"id": station_id * 10 + 1, "parameter": {"name": "pm25", "units": "µg/m³"}},
            {"id": station_id * 10 + 2, "parameter": {"name": "pm10", "units": "µg/m³"}},
            {"id": station_id * 10 + 3, "parameter": {"name": "no2", "units": "ppm"}},
        ],
    }


def locations_body(now=NOW):
    return {"results": [
        location(2, "Far Test Station", LAT + 0.1, LON, now - timedelta(hours=1)),
        location(1, "Near Test Station", LAT + 0.01, LON, now - timedelta(minutes=30)),
        location(3, "Retired Test Station", LAT, LON, now - timedelta(days=90)),
    ]}


def latest_body(station_id, now=NOW):
    moment = _stamp(now - timedelta(minutes=30))
    return {"results": [
        {"sensorsId": station_id * 10 + 1, "value": 88.0, "datetime": moment},
        {"sensorsId": station_id * 10 + 2, "value": 140.0, "datetime": moment},
    ]}


def hours_body(now=NOW, count=24, value=75.0):
    end = now.replace(minute=0, second=0, microsecond=0)
    return {"results": [{"value": value, "period": {"datetimeTo": _stamp(end - timedelta(hours=i))}}
                        for i in range(count)]}


class FakeResponse:
    def __init__(self, body, status=200, headers=None):
        self.status_code, self.headers = status, headers or {}
        self.text = body if isinstance(body, str) else json.dumps(body)

    def json(self):
        return json.loads(self.text)


class FakeSession:
    """Stands in for requests.Session. `overrides` maps a key to a response or exception."""

    def __init__(self, now=NOW, **overrides):
        self.now, self.overrides, self.calls = now, overrides, []

    def get(self, url, params=None, headers=None, timeout=None):
        assert timeout, "every request needs a timeout"
        key = self._key(url)
        self.calls.append({"key": key, "url": url, "params": params, "headers": headers})
        outcome = self.overrides.get(key)
        if isinstance(outcome, list):
            outcome = outcome.pop(0) if len(outcome) > 1 else outcome[0]
        if isinstance(outcome, Exception):
            raise outcome
        if outcome is not None:
            return outcome
        return FakeResponse(self._default(key, url, params))

    @staticmethod
    def _key(url):
        for marker, key in (("air-quality", "air"), ("geocoding", "geo"), ("api.open-meteo", "weather"),
                            ("/latest", "latest"), ("/hours", "hours"), ("/locations", "locations")):
            if marker in url:
                return key
        raise AssertionError(f"unexpected URL {url}")

    def _default(self, key, url, params):
        if key == "air":
            return air_body(self.now, params["past_days"], params["forecast_days"])
        if key == "latest":
            return latest_body(int(url.split("/")[-2]), self.now)
        return {"weather": lambda: weather_body(self.now), "geo": lambda: GEOCODE,
                "locations": lambda: locations_body(self.now), "hours": lambda: hours_body(self.now)}[key]()


def down(status=500):
    return FakeResponse({"error": True}, status)


TIMEOUT = requests.Timeout("timed out")
