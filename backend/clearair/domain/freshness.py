from datetime import datetime

# Upper bounds in minutes.
THRESHOLDS = ((120, "fresh"), (360, "delayed"), (1440, "stale"))


def freshness(observed: datetime | None, now: datetime) -> dict:
    if observed is None:
        return {"status": "unknown", "age_minutes": None}
    age = max(0, int((now - observed).total_seconds() // 60))
    status = next((name for limit, name in THRESHOLDS if age <= limit), "offline")
    return {"status": status, "age_minutes": age}
