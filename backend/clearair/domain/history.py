"""Summaries of the hourly modelled series: daily means and a time-of-day profile."""

from ..utils.timeutil import local_time
from .aqi import PROVIDER_FIELDS, aqi_at

MIN_HOURS_PER_DAY = 16


def _mean(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 1) if values else None


def summarize(rows, *, now, utc_offset, scale) -> dict:
    """Only past hours are used, so forecasts never leak into history."""
    days: dict[str, list[int]] = {}
    hour_of_day: list[list[dict]] = [[] for _ in range(24)]
    for index, row in enumerate(rows):
        if row["time"] > now:
            break
        local = local_time(row["time"], utc_offset)
        days.setdefault(local.date().isoformat(), []).append(index)
        hour_of_day[local.hour].append(row)

    today = local_time(now, utc_offset).date().isoformat()
    daily = []
    for date, indexes in sorted(days.items()):
        # Skip today and incomplete days: a half day is not comparable.
        usable = [i for i in indexes if rows[i].get("pm2_5") is not None]
        if date == today or len(usable) < MIN_HOURS_PER_DAY:
            continue
        if scale == "in":
            aqi, _ = aqi_at(scale, rows, indexes[-1])
        else:
            values = [rows[i].get(PROVIDER_FIELDS[scale]) for i in indexes]
            usable_index = [v for v in values if v is not None]
            aqi = round(sum(usable_index) / len(usable_index)) if len(usable_index) >= MIN_HOURS_PER_DAY else None
        daily.append(
            {
                "date": date,
                "aqi": aqi,
                "pm2_5": _mean(rows[i].get("pm2_5") for i in indexes),
                "pm10": _mean(rows[i].get("pm10") for i in indexes),
            }
        )

    profile = [
        {"hour": hour, "pm2_5": _mean(r.get("pm2_5") for r in group)}
        for hour, group in enumerate(hour_of_day)
    ]
    return {"daily": daily, "hour_of_day": profile, "insights": _insights(daily, profile)}


def _insights(daily, profile) -> list[str]:
    insights = []
    measured = [d for d in daily if d["pm2_5"] is not None]
    if not measured:
        return ["Not enough history is available for this location yet."]
    best = min(measured, key=lambda d: d["pm2_5"])
    worst = max(measured, key=lambda d: d["pm2_5"])
    insights.append(f"Average PM2.5 over {len(measured)} days: {_mean(d['pm2_5'] for d in measured)} µg/m³.")
    if len(measured) > 1:
        insights.append(f"Cleanest day: {best['date']} ({best['pm2_5']} µg/m³). "
                        f"Most polluted: {worst['date']} ({worst['pm2_5']} µg/m³).")
    if len(measured) >= 14:
        recent = _mean(d["pm2_5"] for d in measured[-7:])
        before = _mean(d["pm2_5"] for d in measured[-14:-7])
        if before:
            change = round((recent - before) / before * 100)
            direction = "higher" if change > 0 else "lower"
            insights.append(
                f"The last 7 days were {abs(change)}% {direction} in PM2.5 than the 7 days before."
                if change else "PM2.5 is level with the previous week."
            )
    hours = [p for p in profile if p["pm2_5"] is not None]
    if len(hours) == 24:
        low = min(hours, key=lambda p: p["pm2_5"])
        high = max(hours, key=lambda p: p["pm2_5"])
        insights.append(f"Typically cleanest around {low['hour']:02d}:00 and worst around {high['hour']:02d}:00.")
    return insights
