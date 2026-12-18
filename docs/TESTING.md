# Testing

```powershell
python -m pytest -q                               # offline suite
python -m pytest --cov=clearair --cov-report=term # with coverage
ruff check backend scripts run.py tests
python scripts/verify_live.py                     # REAL APIs; writes live_verification/REPORT.md
```

Offline tests use `tests/fakes.py`: **synthetic** data in the providers' response shapes and a fake HTTP session.
It is test-only and never imported by the app. Because it is synthetic, passing these tests proves the code
handles that shape, **not** that the real APIs return it. Run `verify_live.py` for that.

Covered: successful responses; invalid/missing API key; missing, negative and null measurements; empty station
results; malformed records; timeouts (fake and a real socket); 429 with and without Retry-After; 5xx retries;
invalid coordinates and parameters; partial provider failure; stale-cache fallback; the app's own rate limit;
SQL-like input; SQLite and DynamoDB storage (same tests); the collector; the Lambda handler; process start-up with no
keys; clear errors for bad configuration; and secrets never appearing in URLs or `repr`.

`tests/live/` runs `verify_live.py` when `RUN_LIVE_TESTS=1`. `tests/e2e/serve_synthetic.py` serves the real app
over a synthetic stub for browser checks and screenshots.
