"""Wire objects together from settings."""

from .services.air_quality_forecast_service import AirQualityForecastService
from .services.dashboard_service import DashboardService
from .services.location_service import LocationService
from .services.openaq_service import OpenAQService
from .services.weather_service import WeatherService
from .utils.cache import TTLCache
from .utils.http_client import HttpClient


def build_dashboard_service(settings, session=None, clock=None, recorder=None) -> DashboardService:
    http = HttpClient(settings.http_timeout, settings.http_retries, session=session, recorder=recorder)
    extra = {"clock": clock} if clock else {}
    return DashboardService(
        AirQualityForecastService(http, settings),
        WeatherService(http, settings),
        LocationService(http, settings),
        OpenAQService(http, settings),
        TTLCache(),
        **extra,
    )
