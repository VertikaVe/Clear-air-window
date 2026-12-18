"""Settings are read from environment variables only (optionally loaded from .env)."""

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ConfigError(ValueError):
    """Raised at startup when an environment variable has an unusable value."""


def _number(env, name, default, cast, minimum, maximum):
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = cast(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from None
    if not minimum <= value <= maximum:
        raise ConfigError(f"{name} must be between {minimum} and {maximum}, got {raw}")
    return value


def _choice(env, name, default, allowed):
    value = env.get(name, "").strip().lower() or default
    if value not in allowed:
        raise ConfigError(f"{name} must be one of {', '.join(allowed)}; got {value!r}")
    return value


@dataclass(frozen=True)
class Settings:
    openaq_api_key: str = field(default="", repr=False)  # never printed or logged
    default_scale: str = "us"
    storage_backend: str = "sqlite"
    database_path: str = str(PROJECT_ROOT / "instance" / "clearair.db")
    dynamodb_table: str = "ClearAirWindow"
    dynamodb_endpoint_url: str = ""
    aws_region: str = "ap-south-1"
    snapshot_retention_days: int = 90
    http_timeout: float = 8.0
    http_retries: int = 2
    api_rate_limit_per_minute: int = 120
    allowed_hosts: tuple = ()
    log_level: str = "INFO"
    host: str = "127.0.0.1"
    port: int = 5000
    air_quality_url: str = "https://air-quality-api.open-meteo.com/v1/air-quality"
    weather_url: str = "https://api.open-meteo.com/v1/forecast"
    geocoding_url: str = "https://geocoding-api.open-meteo.com/v1/search"
    openaq_url: str = "https://api.openaq.org/v3"

    @property
    def stations_enabled(self) -> bool:
        return bool(self.openaq_api_key)

    @classmethod
    def from_env(cls, env=None) -> "Settings":
        env = os.environ if env is None else env
        d = cls()

        def text(name, default):
            return env.get(name, "").strip() or default

        return cls(
            openaq_api_key=env.get("OPENAQ_API_KEY", "").strip(),
            default_scale=_choice(env, "DEFAULT_AQI_SCALE", d.default_scale, ("us", "eu", "in")),
            storage_backend=_choice(env, "STORAGE_BACKEND", d.storage_backend, ("sqlite", "dynamodb")),
            database_path=text("DATABASE_PATH", d.database_path),
            dynamodb_table=text("DYNAMODB_TABLE", d.dynamodb_table),
            dynamodb_endpoint_url=env.get("DYNAMODB_ENDPOINT_URL", "").strip(),
            aws_region=text("AWS_REGION", d.aws_region),
            snapshot_retention_days=_number(env, "SNAPSHOT_RETENTION_DAYS", 90, int, 1, 3650),
            http_timeout=_number(env, "HTTP_TIMEOUT_SECONDS", 8.0, float, 1, 60),
            http_retries=_number(env, "HTTP_RETRIES", 2, int, 0, 5),
            api_rate_limit_per_minute=_number(env, "API_RATE_LIMIT_PER_MINUTE", 120, int, 1, 100000),
            allowed_hosts=tuple(h.strip().lower() for h in env.get("ALLOWED_HOSTS", "").split(",") if h.strip()),
            log_level=_choice(env, "LOG_LEVEL", "info", ("debug", "info", "warning", "error")).upper(),
            host=text("HOST", d.host),
            port=_number(env, "PORT", 5000, int, 1, 65535),
            air_quality_url=text("OPEN_METEO_AIR_URL", d.air_quality_url),
            weather_url=text("OPEN_METEO_WEATHER_URL", d.weather_url),
            geocoding_url=text("OPEN_METEO_GEOCODING_URL", d.geocoding_url),
            openaq_url=text("OPENAQ_URL", d.openaq_url).rstrip("/"),
        )
