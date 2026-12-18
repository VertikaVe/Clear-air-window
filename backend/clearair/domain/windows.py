"""Rank forecast time windows for outdoor activity.

score = pollution score (0-500, from hourly PM) + weather penalties. Lower is better.
The result is comparative: it never claims a window is safe.
"""

from datetime import timedelta

from ..utils.timeutil import iso, local_time
from .aqi import CATEGORIES, categorize, hourly_score

# name: (comfortable feels-like range °C, weight on pollution)
ACTIVITIES = {
    "walk": ((10, 30), 1.0),
    "run": ((8, 26), 1.3),
    "cycle": ((10, 28), 1.2),
    "play": ((15, 30), 1.3),
}
SENSITIVE_WEIGHT = 1.3


def weather_penalty(activity: str, weather: dict | None) -> tuple[float, list[str]]:
    if weather is None:
        return 0.0, []
    (low, high), _ = ACTIVITIES[activity]
    penalty, notes = 0.0, []
    feels = weather.get("apparent_temperature")
    if feels is not None and feels < low:
        penalty += (low - feels) * 4
        notes.append("cold")
    elif feels is not None and feels > high:
        penalty += (feels - high) * 6
        notes.append("hot")
    rain = weather.get("precipitation_probability")
    if rain is not None and rain >= 30:
        penalty += rain * 0.8
        notes.append("rain likely")
    code = weather.get("weather_code")
    if code in (45, 48):
        penalty += 30
        notes.append("fog")
    elif code is not None and code >= 95:
        penalty += 200
        notes.append("thunderstorm")
    uv = weather.get("uv_index")
    if uv is not None and uv >= 6:
        penalty += (uv - 5) * 8
        notes.append("strong sun")
    wind = weather.get("wind_speed_10m")
    if wind is not None and wind >= 30:
        penalty += wind - 25
        notes.append("windy")
    return penalty, notes


def best_windows(
    air_rows, weather_rows, *, now, utc_offset, scale="in", activity="walk", duration=1,
    sensitive=False, earliest=5, latest=22, horizon_hours=48, count=3,
) -> dict:
    """Return up to `count` non-overlapping windows within the horizon.

    Hours are local to the place. A window must lie within [earliest, latest],
    start no earlier than the next full hour and have data for every hour.
    """
    weather_by_time = {row["time"]: row for row in weather_rows or []}
    weight = ACTIVITIES[activity][1] * (SENSITIVE_WEIGHT if sensitive else 1.0)
    hours = {}
    for row in air_rows:
        start = row["time"]
        if not now < start <= now + timedelta(hours=horizon_hours):
            continue
        local = local_time(start, utc_offset)
        pollution = hourly_score(scale, row)
        if pollution is None or not earliest <= local.hour < latest:
            continue
        if weather_by_time and start not in weather_by_time:
            continue  # unknown weather must not look like perfect weather
        penalty, notes = weather_penalty(activity, weather_by_time.get(start))
        # Penalties are tuned for 0-500 scales; shrink them for the narrower European one.
        penalty *= CATEGORIES[scale][2].upper / 200 if scale == "eu" else 1
        hours[start] = (pollution * weight + penalty, pollution, notes, row)

    candidates = []
    for start in hours:
        span = [start + timedelta(hours=i) for i in range(duration)]
        if not all(moment in hours for moment in span):
            continue
        parts = [hours[m] for m in span]
        candidates.append((sum(p[0] for p in parts) / duration, start, parts))
    candidates.sort(key=lambda c: (c[0], c[1]))

    typical = sum(h[1] for h in hours.values()) / len(hours) if hours else None
    chosen = []
    for score, start, parts in candidates:
        end = start + timedelta(hours=duration)
        if any(start < w_end and end > w_start for w_start, w_end, *_ in chosen):
            continue
        chosen.append((start, end, score, parts))
        if len(chosen) == count:
            break

    windows = [_describe_window(scale, utc_offset, typical, weather_by_time, w) for w in chosen]
    return {
        "activity": activity,
        "duration_hours": duration,
        "scale": scale,
        "weather_considered": bool(weather_by_time),
        "windows": windows,
        "caution": _caution(scale, windows, sensitive),
    }


def _describe_window(scale, utc_offset, typical, weather_by_time, window) -> dict:
    start, end, score, parts = window
    pollution = sum(p[1] for p in parts) / len(parts)
    notes = sorted({n for p in parts for n in p[2]})

    def average(rows, key):
        values = [r[key] for r in rows if r and r.get(key) is not None]
        return round(sum(values) / len(values), 1) if values else None

    weather = [weather_by_time.get(start + timedelta(hours=i)) for i in range(len(parts))]
    change = round((typical - pollution) / typical * 100) if typical else 0
    return {
        "start": iso(start),
        "end": iso(end),
        "local_start": local_time(start, utc_offset).strftime("%Y-%m-%dT%H:%M"),
        "local_end": local_time(end, utc_offset).strftime("%Y-%m-%dT%H:%M"),
        "score": round(score, 1),
        "pollution_score": round(pollution),
        "category": categorize(scale, pollution).key,
        "label": categorize(scale, pollution).label,
        "cleaner_than_typical_percent": change,
        "pm2_5": average([p[3] for p in parts], "pm2_5"),
        "pm10": average([p[3] for p in parts], "pm10"),
        "feels_like": average(weather, "apparent_temperature"),
        "weather_notes": notes,
    }


def _caution(scale, windows, sensitive) -> str | None:
    if not windows:
        return "Not enough forecast data to compare time windows."
    # "Acceptable" ends at the third band (second for sensitive people).
    limit = CATEGORIES[scale][1 if sensitive else 2].upper
    best = windows[0]
    if best["pollution_score"] > limit:
        return (
            f"Even the best window is forecast at '{best['label']}' levels. "
            "It is only comparatively better - consider staying indoors."
        )
    return None
