"""Open-Meteo Weather Forecast API. https://open-meteo.com/en/docs"""

from ..utils.openmeteo_parse import parse_hourly

CURRENT = (
    "temperature_2m", "apparent_temperature", "relative_humidity_2m", "precipitation",
    "weather_code", "wind_speed_10m", "wind_direction_10m", "is_day",
)
HOURLY = (
    "temperature_2m", "apparent_temperature", "relative_humidity_2m", "precipitation_probability",
    "precipitation", "weather_code", "wind_speed_10m", "uv_index", "is_day",
)


class WeatherService:
    def __init__(self, http, settings):
        self.http, self.url = http, settings.weather_url

    def fetch(self, lat: float, lon: float) -> dict:
        body = self.http.get_json(
            "Open-Meteo weather",
            self.url,
            {
                "latitude": round(lat, 4),
                "longitude": round(lon, 4),
                "current": ",".join(CURRENT),
                "hourly": ",".join(HOURLY),
                "forecast_days": 4,
                "timezone": "auto",
                "timeformat": "unixtime",
            },
        )
        return parse_hourly(body, HOURLY, CURRENT, "Open-Meteo weather")
