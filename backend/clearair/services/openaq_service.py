"""OpenAQ v3: measurements from physical monitoring stations (needs a free API key).

OpenAQ returns pollutant concentrations, never an AQI, and nothing here derives one.

https://docs.openaq.org
"""

import logging
import math
import unicodedata

from ..errors import NotConfiguredError, ProviderError, RateLimitedError
from ..utils.ratelimit import SlidingWindowLimiter
from ..utils.timeutil import iso, parse_iso

PARAMETERS = {"pm25": "pm2_5", "pm10": "pm10"}
MAX_RADIUS_M = 25_000
log = logging.getLogger(__name__)


def _norm(text) -> str:
    return unicodedata.normalize("NFKC", str(text)).strip()


def _utc(value):
    return parse_iso(value["utc"]) if value and value.get("utc") else None


def _concentration(raw) -> float:
    """Negative values (e.g. -999) are provider "no data" markers."""
    value = float(raw)
    if not math.isfinite(value) or not 0 <= value <= 100_000:
        raise ValueError("not a concentration")
    return value


class OpenAQService:
    def __init__(self, http, settings):
        self.http, self.settings = http, settings
        self._limiter = SlidingWindowLimiter(55)  # documented limit is 60/minute

    def _get(self, path: str, params=None) -> list:
        if not self.settings.stations_enabled:
            raise NotConfiguredError("Station data is off. Set OPENAQ_API_KEY to enable it.")
        wait = self._limiter.acquire()
        if wait:
            raise RateLimitedError("Station request budget used up. Try again shortly.", retry_after=wait)
        body = self.http.get_json(
            "OpenAQ",
            f"{self.settings.openaq_url}{path}",
            params,
            {"X-API-Key": self.settings.openaq_api_key},
        )
        results = body.get("results")
        if not isinstance(results, list):
            raise ProviderError("OpenAQ sent an unexpected response.")
        return results

    def locations(self, lat: float, lon: float, radius_m: int = MAX_RADIUS_M) -> list[dict]:
        raw = self._get(
            "/locations",
            {"coordinates": f"{lat:.4f},{lon:.4f}", "radius": min(radius_m, MAX_RADIUS_M), "limit": 200},
        )
        stations = []
        for item in raw:
            try:
                sensors = {}
                for sensor in item.get("sensors") or []:
                    name = PARAMETERS.get((sensor.get("parameter") or {}).get("name"))
                    units = (sensor.get("parameter") or {}).get("units")
                    if name and _norm(units) == _norm("µg/m³"):
                        sensors[int(sensor["id"])] = name
                if not sensors:
                    continue
                stations.append(
                    {
                        "id": int(item["id"]),
                        "name": str(item.get("name") or f"Station {item['id']}"),
                        "provider": str((item.get("provider") or {}).get("name") or "Unknown provider"),
                        "is_reference_monitor": bool(item.get("isMonitor")),
                        "lat": float(item["coordinates"]["latitude"]),
                        "lon": float(item["coordinates"]["longitude"]),
                        "country": str((item.get("country") or {}).get("name") or "") or None,
                        "timezone": str(item.get("timezone") or "") or None,
                        "first_seen": _utc(item.get("datetimeFirst")),
                        "last_seen": _utc(item.get("datetimeLast")),
                        "sensors": sensors,
                    }
                )
            except (KeyError, TypeError, ValueError, AttributeError):
                log.warning("Skipped a malformed OpenAQ station record")
        return stations

    def latest(self, station: dict) -> dict:
        """Newest PM reading per pollutant: {'pm2_5': (value, time)}."""
        readings = {}
        for item in self._get(f"/locations/{station['id']}/latest"):
            try:
                name = station["sensors"].get(int(item["sensorsId"]))
                value = _concentration(item["value"])
                moment = parse_iso(item["datetime"]["utc"])
            except (KeyError, TypeError, ValueError):
                continue
            if name and (name not in readings or moment > readings[name][1]):
                readings[name] = (value, moment)
        return readings

    def hourly(self, sensor_id: int, start, end) -> list[tuple]:
        """Hourly means for one sensor: [(period_end, value)]."""
        raw = self._get(
            f"/sensors/{int(sensor_id)}/hours",
            {"datetime_from": iso(start), "datetime_to": iso(end), "limit": 100},
        )
        series = []
        for item in raw:
            try:
                value = _concentration(item["value"])
                moment = parse_iso(item["period"]["datetimeTo"]["utc"])
            except (KeyError, TypeError, ValueError):
                continue
            if start < moment <= end:
                series.append((moment, value))
        return series
