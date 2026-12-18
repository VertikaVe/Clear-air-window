# Architecture

```
Browser (frontend/: HTML, CSS, ES modules, Chart.js vendored)
   |  JSON over /api
Flask app (backend/clearair/api)         routes validate input, call services, map errors to JSON
   |
services/
  dashboard_service            combines providers + domain rules, caching, stale fallback
  air_quality_forecast_service Open-Meteo air quality (model: PM, US + European AQI)
  weather_service              Open-Meteo weather
  location_service             Open-Meteo geocoding, haversine distance
  openaq_service               OpenAQ v3 stations/measurements (X-API-Key header, own 55/min limiter)
  places_service, collector    saved places; snapshot recording
domain/    pure functions: aqi scales, windows ranking, history, freshness (no I/O)
storage/   SQLiteStorage | DynamoStorage (same interface)
utils/     http_client (timeout, retry, 429 handling), cache, rate limiter, validation
aws/       SAM template; lambda_collector.py -> collector -> DynamoDB
```

Decisions
* **Model vs measurement** are separate code paths and separate UI sections; labels, `kind` and sources differ.
* **No fabricated data**: parse failures raise `ProviderError`; missing values stay `null`.
* **Time-window score** = max(PM2.5, PM10 sub-index) x activity weight + weather penalties (cold, heat, rain
  probability, fog, thunder, UV, wind). Only hours at least one hour ahead, within the chosen local hours, are compared.
  It is relative ranking, not an official AQI. Weights are heuristics, not clinical guidance.
* **India NAQI** follows the CPCB breakpoints (>=3 pollutants incl. PM, 24 h / 8 h means); it is computed from
  modelled data, so it is labelled "calculated".
* **Security**: keys only from environment; never logged or put in URLs; CSP and other headers; JSON-only writes;
  text rendered via `textContent`; per-IP rate limit; coordinates are not logged.
