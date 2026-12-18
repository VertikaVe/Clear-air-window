"""Place search (Open-Meteo geocoding) and distance calculation."""

from math import asin, cos, radians, sin, sqrt

from ..errors import ProviderError


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle (haversine) distance."""
    d_lat, d_lon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lon / 2) ** 2
    return 2 * 6371.0 * asin(min(1.0, sqrt(a)))


class LocationService:
    def __init__(self, http, settings):
        self.http, self.url = http, settings.geocoding_url

    def search(self, query: str, count: int = 6) -> list[dict]:
        body = self.http.get_json(
            "Open-Meteo geocoding", self.url,
            {"name": query, "count": count, "language": "en", "format": "json"},
        )
        items = body.get("results") or []  # the API omits "results" when nothing matches
        if not isinstance(items, list):
            raise ProviderError("Open-Meteo geocoding sent an unexpected response.")
        results = []
        for item in items:
            try:
                results.append(
                    {
                        "name": str(item["name"]),
                        "region": ", ".join(str(item[k]) for k in ("admin1", "country") if item.get(k)),
                        "lat": float(item["latitude"]),
                        "lon": float(item["longitude"]),
                    }
                )
            except (KeyError, TypeError, ValueError):
                continue
        return results
