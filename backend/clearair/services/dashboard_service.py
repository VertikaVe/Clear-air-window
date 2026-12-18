"""Use cases: combine providers, caching and domain rules into API-ready results."""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from ..domain.aqi import aqi_at, describe, hourly_score
from ..domain.freshness import freshness
from ..domain.history import summarize
from ..domain.windows import best_windows
from ..errors import AppError, ProviderError
from ..utils.cache import TTLCache
from ..utils.timeutil import iso, local_time, utc_now
from .location_service import distance_km

log = logging.getLogger(__name__)

AIR_TTL, WEATHER_TTL, STATION_TTL, GEO_TTL = 600, 600, 600, 86400
MAX_STALE = 6 * 3600
INACTIVE_AFTER = timedelta(days=7)
MODEL_SOURCE = "CAMS atmospheric model via Open-Meteo (estimate, not a sensor reading)"
UNCERTAINTY = (
    "Model forecast on a coarse grid (about 11 km in Europe, about 45 km elsewhere). It can miss local "
    "sources such as traffic or burning, and accuracy falls further ahead. No error range is published."
)


class DashboardService:
    def __init__(self, forecast, weather, locations, openaq, cache=None, clock=utc_now):
        self.forecast, self.weather, self.locations = forecast, weather, locations
        self.openaq, self.clock = openaq, clock
        self.cache = cache or TTLCache()

    # -- cached provider access ------------------------------------------------
    def _cached(self, key, ttl, loader):
        value, stale = self.cache.get_or_load(key, ttl, lambda: (loader(), iso(self.clock())), MAX_STALE)
        return value[0], {"fetched_at": value[1], "served_stale": stale}

    def _air(self, lat, lon, past_days=2, forecast_days=4):
        key = ("air", round(lat, 3), round(lon, 3), past_days, forecast_days)
        return self._cached(key, AIR_TTL, lambda: self.forecast.fetch(lat, lon, past_days, forecast_days))

    def _weather(self, lat, lon):
        key = ("weather", round(lat, 3), round(lon, 3))
        return self._cached(key, WEATHER_TTL, lambda: self.weather.fetch(lat, lon))

    def search(self, query):
        results, _ = self._cached(("geo", query.lower()), GEO_TTL, lambda: self.locations.search(query))
        return results

    # -- use cases ---------------------------------------------------------------
    def current_air(self, lat, lon, scale) -> dict:
        data, meta = self._air(lat, lon)
        now = self.clock()
        rows = data["hourly"]
        index = _current_index(rows, now)
        row = rows[index]
        if row.get("pm2_5") is None and row.get("pm10") is None:
            raise ProviderError("No current air-quality data is available for this location.")
        value, dominant = aqi_at(scale, rows, index)
        forecast = [
            {"time": _local(r["time"], data), "pm2_5": r["pm2_5"], "pm10": r["pm10"],
             "score": hourly_score(scale, r), "us_aqi": r.get("us_aqi"), "european_aqi": r.get("european_aqi")}
            for r in rows[index : index + 49]
        ]
        return {
            "aqi": describe(scale, value, dominant),
            "us_aqi": describe("us", row.get("us_aqi")),
            "european_aqi": describe("eu", row.get("european_aqi")),
            "pm2_5": row.get("pm2_5"),
            "pm10": row.get("pm10"),
            "observed_at": iso(row["time"]),
            "observed_local": _local(row["time"], data),
            "utc_offset_seconds": data["utc_offset"],
            "uncertainty": UNCERTAINTY,
            "freshness": freshness(row["time"], now),
            "source": MODEL_SOURCE,
            "kind": "model",
            "forecast": forecast,
            **meta,
        }

    def current_weather(self, lat, lon) -> dict:
        data, meta = self._weather(lat, lon)
        current = dict(data["current"])
        observed = current.pop("time")
        upcoming = [
            {"time": _local(r["time"], data), **{k: v for k, v in r.items() if k != "time"}}
            for r in data["hourly"] if r["time"] >= observed
        ][:24]
        return {**current, "hourly": upcoming, "source": "Open-Meteo weather forecast", "observed_at": iso(observed), "freshness": freshness(observed, self.clock()), **meta}

    def overview(self, lat, lon, scale) -> dict:
        """Air and weather fail independently; raise only if both are unavailable."""
        result, errors = {"air": None, "weather": None}, {}
        first_error = None
        for name, loader in (("air", lambda: self.current_air(lat, lon, scale)),
                             ("weather", lambda: self.current_weather(lat, lon))):
            try:
                result[name] = loader()
            except AppError as exc:
                first_error = first_error or exc
                errors[name] = exc.message
        if len(errors) == 2:
            raise first_error
        return {**result, "errors": errors}

    def windows(self, lat, lon, scale, **options) -> dict:
        data, meta = self._air(lat, lon)
        try:
            weather, _ = self._weather(lat, lon)
            weather_rows = weather["hourly"]
        except AppError as exc:
            log.warning("Recommending without weather: %s", exc.code)
            weather_rows = None
        result = best_windows(
            data["hourly"], weather_rows, now=self.clock(), utc_offset=data["utc_offset"],
            scale=scale, **options,
        )
        return {**result, **meta, "source": MODEL_SOURCE, "uncertainty": UNCERTAINTY}

    def history(self, lat, lon, scale, days) -> dict:
        data, meta = self._air(lat, lon, past_days=days, forecast_days=1)
        summary = summarize(data["hourly"], now=self.clock(), utc_offset=data["utc_offset"], scale=scale)
        return {"days": days, "scale": scale, "source": MODEL_SOURCE, **summary, **meta}

    def compare(self, places, scale) -> dict:
        def one(place):
            entry = {"name": place["name"], "lat": place["lat"], "lon": place["lon"]}
            try:
                air = self.current_air(place["lat"], place["lon"], scale)
            except AppError as exc:
                return {**entry, "error": exc.message}
            air.pop("forecast")
            return {**entry, **air, "error": None}

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(one, places))

        def rank(entry):
            aqi = entry.get("aqi")
            pm = entry.get("pm2_5")
            return (aqi is None, aqi["value"] if aqi else 0, pm is None, pm or 0)

        return {"scale": scale, "results": sorted(results, key=rank)}

    # -- monitoring stations -----------------------------------------------------
    def stations(self, lat, lon, limit=5) -> dict:
        key = (round(lat, 3), round(lon, 3))
        found, meta = self._cached(("stations", *key), STATION_TTL, lambda: self.openaq.locations(lat, lon))
        now = self.clock()
        active = [s for s in found if s["last_seen"] and now - s["last_seen"] <= INACTIVE_AFTER]
        active.sort(key=lambda s: distance_km(lat, lon, s["lat"], s["lon"]))

        stations, detailed = [], False
        for station in active[:limit]:
            entry = {
                "id": station["id"],
                "name": station["name"],
                "provider": station["provider"],
                "is_reference_monitor": station["is_reference_monitor"],
                "lat": station["lat"], "lon": station["lon"],
                "country": station["country"], "timezone": station["timezone"],
                "first_seen": station["first_seen"] and iso(station["first_seen"]),
                "distance_km": round(distance_km(lat, lon, station["lat"], station["lon"]), 2),
                "pm2_5": None, "pm10": None, "pm2_5_at": None, "pm10_at": None,
                "observed_at": None, "error": None, "average_24h": None,
            }
            newest = None
            try:
                readings, _ = self._cached(("latest", station["id"]), STATION_TTL,
                                           lambda s=station: self.openaq.latest(s))
                if readings:
                    newest = max(moment for _, moment in readings.values())
                for pollutant, (value, moment) in readings.items():
                    # Do not pair a current value with one from days earlier.
                    if newest - moment <= timedelta(hours=3):
                        entry[pollutant] = value
                        entry[f"{pollutant}_at"] = iso(moment)
            except AppError as exc:
                entry["error"] = exc.message
            entry["observed_at"] = iso(newest) if newest else None
            entry["freshness"] = freshness(newest, now)
            if not detailed and entry["freshness"]["status"] in ("fresh", "delayed"):
                entry["average_24h"] = self._station_average(station, now)
                detailed = True
            stations.append(entry)
        return {
            "stations": stations,
            "found": len(found),
            "inactive_hidden": len(found) - len(active),
            "source": "OpenAQ (measurements from the listed station providers)",
            "note": "Measured concentrations in µg/m³. These are not AQI values.",
            **meta,
        }

    def _station_average(self, station, now) -> dict | None:
        """24 h mean concentration per pollutant (needs 16 of 24 hours). Not an AQI."""
        end = now.replace(minute=0, second=0, microsecond=0)
        averages, hours = {}, {}
        for sensor_id, pollutant in station["sensors"].items():
            if pollutant in averages:
                continue
            try:
                series, _ = self._cached(
                    ("hours", sensor_id, iso(end)), STATION_TTL,
                    lambda sid=sensor_id: self.openaq.hourly(sid, end - timedelta(hours=24), end),
                )
            except AppError as exc:
                log.warning("Station history unavailable: %s", exc.code)
                continue
            by_hour = dict(series)
            if len(by_hour) >= 16:
                averages[pollutant] = round(sum(by_hour.values()) / len(by_hour), 1)
                hours[pollutant] = len(by_hour)
        return {"values": averages, "hours_used": hours} if averages else None


def _current_index(rows, now) -> int:
    past = [i for i, row in enumerate(rows) if row["time"] <= now]
    if not past or now - rows[past[-1]]["time"] > timedelta(hours=3):
        raise ProviderError("The provider's data does not cover the current time.")
    return past[-1]


def _local(moment, data) -> str:
    return local_time(moment, data["utc_offset"]).strftime("%Y-%m-%dT%H:%M")
