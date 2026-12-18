# Known limitations and future work

* **Live verification pending.** The OpenAQ field mapping was written from OpenAQ's documentation; the exact
  `/sensors/{id}/hours` response was not available to read. Run `python scripts/verify_live.py` and fix any mismatch it reports.
* OpenAQ `/locations` is requested once (limit 200, no paging): in very dense cities the nearest active PM station could fall outside that page. Unconfirmed without live access.
* Daily US/European "AQI" in history is the mean of hourly provider indices (needs 16 hours), not an official daily AQI.
* Window badges describe a single forecast hour's particle level against AQI bands; they are not official AQI.
* Forecasts are CAMS model output on a coarse grid; no uncertainty range is published, so none is shown.
  Places within the same grid cell show identical values.
* Open-Meteo's free endpoint is for non-commercial use; commercial use needs a paid plan.
* Open-Meteo's `us_aqi`/`european_aqi` are model-derived and may differ from official reports.
* The window ranking uses PM only (not NO2/O3) and heuristic weather weights; it is not medical advice.
* India NAQI is calculated from modelled data, not official CPCB readings.
* OpenAQ station coverage varies; many cities have few active stations. The free key allows 60 requests/minute.
* One shared set of saved places (no user accounts); the app is meant for local or single-user use.
* Rate limiting and caches are in-process (not shared between several server processes).
* Future: Cognito sign-in, SSM/Secrets Manager for keys, API Gateway + Lambda for the web API, S3/CloudFront for the
  frontend, alerts via SNS, NO2/O3 in the ranking.
