"""Record one reading per saved place. Used by the CLI script and the AWS Lambda."""

import logging

from ..errors import AppError

log = logging.getLogger(__name__)


def _value(index):
    return index["value"] if index else None


def collect_snapshots(service, storage, scale: str, include_stations: bool) -> dict:
    places = storage.list_places()
    saved, failures = 0, []
    for place in places:
        lat, lon = place["latitude"], place["longitude"]
        try:
            current = service.current_air(lat, lon, scale)
            india = service.current_air(lat, lon, "in")["aqi"]
            if current["served_stale"]:
                raise AppError("Only stale data was available; nothing recorded.")
            storage.save_snapshot(
                {
                    "place_id": place["id"], "source": "model", "observed_at": current["observed_at"],
                    "pm2_5": current["pm2_5"], "pm10": current["pm10"],
                    "us_aqi": _value(current["us_aqi"]),
                    "eu_aqi": _value(current["european_aqi"]),
                    "in_aqi": _value(india),
                }
            )
            saved += 1
        except AppError as exc:
            failures.append({"place": place["name"], "source": "model", "error": exc.message})

        if not include_stations:
            continue
        try:
            nearest = next(
                (s for s in service.stations(lat, lon, limit=3)["stations"]
                 if s["freshness"]["status"] in ("fresh", "delayed")),
                None,
            )
            if nearest:
                storage.save_snapshot(
                    {
                        "place_id": place["id"], "source": "station", "observed_at": nearest["observed_at"],
                        "pm2_5": nearest["pm2_5"], "pm10": nearest["pm10"],
                        "station_name": nearest["name"], "distance_km": nearest["distance_km"],
                    }
                )
                saved += 1
        except AppError as exc:
            failures.append({"place": place["name"], "source": "station", "error": exc.message})

    log.info("Collection finished: places=%d saved=%d failed=%d", len(places), saved, len(failures))
    return {"places": len(places), "saved": saved, "failures": failures}
