# API reference

Base path `/api`. All responses are JSON. Common query parameters: `lat` (-90..90), `lon` (-180..180),
`scale` (`us` | `eu` | `in`, default from `DEFAULT_AQI_SCALE`).

Errors: `{"error": {"code", "message", "retry_after"}}` with status 400 `invalid_request`, 404 `not_found`,
409 `conflict`, 429 `rate_limited` (also sets `Retry-After`), 502 `provider_error`, 503 `not_configured` /
`storage_unavailable`, 504 `provider_timeout`, 500 `internal_error` (no internal detail is returned).

| Endpoint | Purpose |
|---|---|
| `GET /health` | Storage check. |
| `GET /config` | `default_scale`, `stations_enabled`, `activities`, `max_places`. |
| `GET /search?q=` | Place search (2-80 chars). Returns `{results: [{name, region, lat, lon}]}`. |
| `GET /overview` | `{air, weather, errors}`. Air and weather fail independently; 5xx only if both fail. |
| `GET /windows` | Ranked time windows. Extra: `activity` (walk/run/cycle/play), `duration` 1-4, `earliest`/`latest` (local hours), `sensitive` 0/1. |
| `GET /history?days=7..90` | Modelled daily means, hour-of-day profile and insights. |
| `GET /stations` | OpenAQ stations within 25 km, nearest first. Needs `OPENAQ_API_KEY` (else 503 `not_configured`). |
| `GET /compare?p=lat,lon,name` | Repeat `p` 2-6 times. Cleanest first; a failed place carries `error`. |
| `GET /places` -> `{places: [...]}`; `GET .../snapshots` -> `{snapshots: [...]}`. `GET/POST /places`, `DELETE /places/<id>` | Saved places (max 20). POST needs a JSON body `{name, lat, lon}`. |
| `GET /places/<id>/snapshots?days=1..90` | Readings recorded by the collector. |

## Data semantics

* `air.kind = "model"`: a CAMS model forecast, **not** a sensor reading. `air.uncertainty` states its limits.
* `air.us_aqi` / `air.european_aqi` are the provider's indices, labelled by `system`. `scale=in` is the Indian
  NAQI **calculated by this app** from modelled concentrations and may differ from official CPCB figures.
* `/stations` returns concentrations in µg/m³ only. No AQI is attached to them. `average_24h` is a plain mean
  and appears only if at least 16 hourly values exist.
* Missing values are `null` (the UI shows "Data unavailable"). Nothing is defaulted to zero.
* `freshness.status`: fresh (<=2 h), delayed (<=6 h), stale (<=24 h), offline, unknown.
* `served_stale: true` means the provider failed and a cached answer (<=6 h old) was returned; `fetched_at` says when.
