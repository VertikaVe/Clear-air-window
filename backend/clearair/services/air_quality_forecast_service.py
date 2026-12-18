"""Open-Meteo Air Quality API (CAMS model output, not station measurements).

https://open-meteo.com/en/docs/air-quality-api  - data CC BY 4.0, free for non-commercial use.
"""

from ..utils.openmeteo_parse import parse_hourly

VARIABLES = (
    "pm2_5", "pm10", "nitrogen_dioxide", "sulphur_dioxide", "ozone", "carbon_monoxide",
    "us_aqi", "european_aqi",
)


class AirQualityForecastService:
    def __init__(self, http, settings):
        self.http, self.url = http, settings.air_quality_url

    def fetch(self, lat: float, lon: float, past_days: int = 2, forecast_days: int = 4) -> dict:
        body = self.http.get_json(
            "Open-Meteo air quality",
            self.url,
            {
                "latitude": round(lat, 4),
                "longitude": round(lon, 4),
                "hourly": ",".join(VARIABLES),
                "past_days": past_days,
                "forecast_days": forecast_days,
                "timezone": "auto",
                "timeformat": "unixtime",
            },
        )
        return parse_hourly(body, VARIABLES, (), "Open-Meteo air quality")
