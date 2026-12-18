"""Input validation and sanitisation for everything that arrives from a client."""

import hashlib
import math
import re
import unicodedata

from ..errors import ValidationError

MAX_NAME_LENGTH = 80
_PLACE_ID = re.compile(r"^[0-9a-f]{16}$")


def parse_float(value, name: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool):
        raise ValidationError(f"{name} must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{name} must be a number") from None
    if not math.isfinite(number) or not minimum <= number <= maximum:
        raise ValidationError(f"{name} must be between {minimum:g} and {maximum:g}")
    return number


def parse_int(value, name: str, minimum: int, maximum: int, default: int) -> int:
    if value is None or value == "":
        return default
    try:
        number = int(str(value))
    except ValueError:
        raise ValidationError(f"{name} must be a whole number") from None
    if not minimum <= number <= maximum:
        raise ValidationError(f"{name} must be between {minimum} and {maximum}")
    return number


def parse_coordinates(lat, lon) -> tuple[float, float]:
    return parse_float(lat, "lat", -90, 90), parse_float(lon, "lon", -180, 180)


def parse_choice(value, name: str, allowed, default: str) -> str:
    if value is None or value == "":
        return default
    if value not in allowed:
        raise ValidationError(f"{name} must be one of: {', '.join(allowed)}")
    return value


def clean_text(value, name: str, *, minimum: int = 1, maximum: int = MAX_NAME_LENGTH) -> str:
    """Strip control characters and collapse whitespace; enforce length."""
    if not isinstance(value, str):
        raise ValidationError(f"{name} is required")
    value = "".join(" " if c.isspace() else c for c in value)
    value = "".join(c for c in value if unicodedata.category(c)[0] != "C")
    value = " ".join(value.split())
    if not minimum <= len(value) <= maximum:
        raise ValidationError(f"{name} must be {minimum}-{maximum} characters")
    return value


def place_id(lat: float, lon: float) -> str:
    """Stable id, so saving the same spot twice (~100 m) does not create duplicates."""
    key = f"{lat + 0.0:.3f},{lon + 0.0:.3f}"
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def parse_place_id(value: str) -> str:
    if not _PLACE_ID.match(value or ""):
        raise ValidationError("Invalid place id")
    return value
