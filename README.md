# Clear Air Window

A smart air-quality assistant: it shows the current modelled AQI (US, European or India), PM2.5/PM10, weather,
nearby **measured** station readings with distance and freshness, history, a multi-place comparison, and
**comparatively better time windows** for outdoor activity. Built for WeMakeDevs Winter Hacks with an AWS Lambda +
DynamoDB collector (see [docs/AWS.md](docs/AWS.md)).

> **Status:** all code is tested offline with synthetic provider responses. It has **not yet been run against the
> real OpenAQ/Open-Meteo APIs** (they were unreachable where it was built). Run `python scripts/verify_live.py`
> first; it checks every integration and saves the evidence. Screenshots in `docs/screenshots/` are labelled
> synthetic for the same reason.

| Data | Provider | Key |
|---|---|---|
| Air-quality forecast, US + European AQI, PM2.5/PM10 (model) | Open-Meteo Air Quality (CAMS) | none |
| Weather, place search | Open-Meteo | none |
| Station measurements (PM2.5/PM10 in µg/m³, no AQI) | OpenAQ v3 | free `OPENAQ_API_KEY` |

Without an OpenAQ key everything works except the station panel, which says "Data unavailable".

## Run on Windows PowerShell (Python 3.10+)

```powershell
git clone <your-repo-url> clear-air-window; cd clear-air-window
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope Process Bypass
python -m pip install -r requirements.txt
Copy-Item .env.example .env           # optional: add OPENAQ_API_KEY=... (https://explore.openaq.org/register)
python scripts/verify_live.py         # checks the real APIs (exit 0 = all passed)
python run.py                         # open http://127.0.0.1:5000
```

Tests: `python -m pip install -r requirements-dev.txt; python -m pytest -q`.
Record readings locally: `python scripts/collect.py` (after saving a place in the UI; schedule it with Task Scheduler if wanted).

## Project layout

```
backend/clearair/   api, services, domain, storage, utils      backend/lambda_collector.py  AWS handler
frontend/           index.html, css/, js/ (ES modules), vendor/chart.umd.js (MIT)
aws/                SAM template, docker-compose, sample events
scripts/            verify_live.py, collect.py, local_dynamodb.py
tests/              unit, integration, live (opt-in), e2e helper
docs/               ARCHITECTURE, API, DATABASE, TESTING, AWS, LIMITATIONS, screenshots
```

Configuration is in [.env.example](.env.example). Invalid values stop start-up with a clear message.
Troubleshooting: "Data unavailable: ... API key" means the key is wrong; a "rate limit" message means wait and retry;
port in use: set `PORT`.

Docs: [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Database](docs/DATABASE.md) ·
[Testing](docs/TESTING.md) · [AWS](docs/AWS.md) · [Limitations](docs/LIMITATIONS.md)

Attribution: air-quality data from CAMS (Copernicus) via Open-Meteo, CC BY 4.0; station data from OpenAQ and its
providers. This is general information, not medical advice. AI coding tool used: Claude (Anthropic).
Deployment configuration updated.
done successfully and retested.

