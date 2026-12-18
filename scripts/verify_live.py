"""Verify the integrations against the REAL APIs and keep the evidence.

    python scripts/verify_live.py                    (New Delhi)
    python scripts/verify_live.py 19.076 72.8777     (any lat lon)

Writes live_verification/REPORT.md and the raw responses in live_verification/samples/.
API keys are sent as headers and are never written anywhere.
"""

import json
import re
import sys
from dataclasses import replace
from datetime import datetime, timezone

import _bootstrap
from clearair.config import Settings
from clearair.container import build_dashboard_service
from clearair.errors import AppError

OUT = _bootstrap.ROOT / "live_verification"
OCEAN = (-48.8767, -123.3933)  # Point Nemo: no stations anywhere near


def main() -> int:
    lat, lon = (float(sys.argv[1]), float(sys.argv[2])) if len(sys.argv) == 3 else (28.6139, 77.2090)
    settings = Settings.from_env()
    samples = OUT / "samples"
    samples.mkdir(parents=True, exist_ok=True)
    for old in samples.glob("*.json"):
        old.unlink()
    calls, results = [], []

    def record(provider, url, params, status, body):
        slug = re.sub(r"[^a-z0-9]+", "-", f"{provider}-{url.split('//', 1)[1]}".lower()).strip("-")
        name = f"{len(calls) + 1:02d}-{slug[:80]}-{status}.json"
        (samples / name).write_text(body, encoding="utf-8")
        calls.append((status, url, json.dumps(params), name))

    service = build_dashboard_service(settings, recorder=record)

    def check(label, call, summary):
        try:
            results.append(("PASS", label, summary(call())))
        except AppError as exc:
            results.append(("FAIL", label, exc.message))
        except AssertionError as exc:
            results.append(("FAIL", label, f"Unexpected result: {exc}"))

    def need(condition, value, problem):
        assert condition, problem
        return value

    check("Geocoding", lambda: service.search("Delhi"),
          lambda r: need(r, f"{len(r)} matches", "no matches"))
    check("Air quality forecast", lambda: service.current_air(lat, lon, "us"),
          lambda r: need(r["us_aqi"] and r["european_aqi"],
                         f"US AQI {r['us_aqi']['value']}, European AQI {r['european_aqi']['value']}, "
                         f"PM2.5 {r['pm2_5']}, PM10 {r['pm10']} at {r['observed_at']}",
                         "an AQI field is missing"))
    check("Weather", lambda: service.current_weather(lat, lon),
          lambda r: need(r["temperature_2m"] is not None and r["wind_speed_10m"] is not None,
                         f"{r['temperature_2m']} C, humidity {r['relative_humidity_2m']}%, "
                         f"wind {r['wind_speed_10m']} km/h", "temperature or wind missing"))
    check("30-day history", lambda: service.history(lat, lon, "us", 30),
          lambda r: need(r["daily"], f"{len(r['daily'])} days", "no days"))
    check("Time windows", lambda: service.windows(lat, lon, "us"),
          lambda r: need(r["windows"], f"{len(r['windows'])} windows", "no windows"))

    if settings.stations_enabled:
        def stations_summary(r):
            need(r["stations"], None, "no active stations (try another city)")
            need(any(s["pm2_5"] is not None or s["pm10"] is not None for s in r["stations"]), None,
                 "no PM readings parsed")
            need(any(s["average_24h"] for s in r["stations"]), None,
                 "no 24 h average parsed (check the /sensors/{id}/hours sample)")
            return "; ".join(f"{s['name']} ({s['distance_km']} km, PM2.5 {s['pm2_5']}, PM10 {s['pm10']}, "
                             f"{s['observed_at']})" for s in r["stations"][:3])

        check("OpenAQ stations", lambda: service.stations(lat, lon), stations_summary)
        check("OpenAQ empty area", lambda: service.stations(*OCEAN),
              lambda r: need(r["stations"] == [], "empty list handled", "expected no stations"))
        bad = build_dashboard_service(replace(settings, openaq_api_key="invalid-key-test"), recorder=record)
        try:
            bad.stations(lat, lon)
            results.append(("FAIL", "OpenAQ invalid key", "the request was accepted"))
        except AppError as exc:
            ok = "API key" in exc.message
            results.append(("PASS" if ok else "FAIL", "OpenAQ invalid key", exc.message))
    else:
        results.append(("SKIP", "OpenAQ", "OPENAQ_API_KEY is not set"))

    lines = ["# Live API verification", "",
             f"Run at {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC for {lat}, {lon}.", "",
             "| Result | Check | Detail |", "|---|---|---|"]
    lines += [f"| {state} | {label} | {detail.replace('|', '/')} |" for state, label, detail in results]
    lines += ["", "## Requests made", "", "| HTTP | URL | Parameters | Sample |", "|---|---|---|---|"]
    lines += [f"| {status} | {url} | `{params}` | {name} |" for status, url, params, name in calls]
    (OUT / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    for state, label, detail in results:
        print(f"[{state:4}] {label}: {detail}")
    print(f"\nReport: {OUT / 'REPORT.md'}")
    states = {state for state, *_ in results}
    return 1 if "FAIL" in states else 2 if "SKIP" in states else 0


if __name__ == "__main__":
    sys.exit(main())
