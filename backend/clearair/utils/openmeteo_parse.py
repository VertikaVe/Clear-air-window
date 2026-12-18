"""Validate Open-Meteo column-oriented responses and turn them into one dict per hour."""

import math

from ..errors import ProviderError
from .timeutil import from_unix


def _number(value):
    """A finite number, or None for anything else (missing stays missing)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) else None


def parse_hourly(body: dict, hourly_names, current_names, provider: str) -> dict:
    try:
        hourly = body["hourly"]
        times = [from_unix(t) for t in hourly["time"]]
        columns = {name: hourly.get(name) or [None] * len(times) for name in hourly_names}
        if any(len(column) != len(times) for column in columns.values()):
            raise ValueError("column length mismatch")
        rows = [
            {"time": moment, **{name: _number(columns[name][i]) for name in hourly_names}}
            for i, moment in enumerate(times)
        ]
        result = {"hourly": rows, "utc_offset": int(body.get("utc_offset_seconds", 0))}
        if current_names:
            current = body["current"]
            result["current"] = {
                "time": from_unix(current["time"]),
                **{n: _number(current.get(n)) for n in current_names},
            }
    except (KeyError, TypeError, ValueError, OverflowError, OSError, AttributeError):
        raise ProviderError(f"{provider} sent an unexpected response.") from None
    if not rows:
        raise ProviderError(f"{provider} returned no data for this location.")
    return result
