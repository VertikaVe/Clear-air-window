"""HTTP client shared by all providers: timeouts, bounded retries, rate limits."""

import logging
import random
import time

import requests

from ..errors import ProviderError, ProviderTimeoutError, RateLimitedError

log = logging.getLogger(__name__)

MAX_RETRY_WAIT = 5.0
RETRY_STATUSES = {500, 502, 503, 504}


class HttpClient:
    def __init__(self, timeout: float = 8.0, retries: int = 2, session=None, sleep=time.sleep, recorder=None):
        self.timeout, self.retries, self._sleep = timeout, retries, sleep
        self.recorder = recorder  # optional callback(provider, url, params, status, body)
        self.session = session or requests.Session()

    def get_json(self, provider: str, url: str, params=None, headers=None) -> dict:
        """GET a JSON object. Never logs parameters or headers (coordinates, API keys)."""
        headers = {"User-Agent": "ClearAirWindow/1.0", "Accept": "application/json", **(headers or {})}
        for attempt in range(self.retries + 1):
            last = attempt == self.retries
            wait = 0.5 * (2**attempt) + random.uniform(0, 0.25)
            try:
                response = self.session.get(url, params=params, headers=headers, timeout=self.timeout)
            except requests.Timeout:
                log.warning("%s timed out (attempt %d)", provider, attempt + 1)
                if last:
                    raise ProviderTimeoutError(f"{provider} did not respond in time.") from None
            except requests.RequestException as exc:
                log.warning("%s connection failed: %s", provider, type(exc).__name__)
                if last:
                    raise ProviderError(f"Could not connect to {provider}.") from None
            else:
                status = response.status_code
                if self.recorder:
                    self.recorder(provider, url, params, status, response.text)
                if status == 200:
                    try:
                        body = response.json()
                    except ValueError:
                        raise ProviderError(f"{provider} sent an unreadable response.") from None
                    if not isinstance(body, dict):
                        raise ProviderError(f"{provider} sent an unexpected response.")
                    return body
                log.warning("%s returned HTTP %s (attempt %d)", provider, status, attempt + 1)
                if status == 429:
                    retry_after = _retry_after(response)
                    if last or retry_after > MAX_RETRY_WAIT:
                        raise RateLimitedError(
                            f"{provider} rate limit reached. Please try again shortly.",
                            retry_after=int(retry_after) or 60,
                        )
                    wait = max(wait, retry_after)
                elif status in (401, 403):
                    raise ProviderError(f"{provider} rejected the request. Check the API key.")
                elif status not in RETRY_STATUSES or last:
                    raise ProviderError(f"{provider} returned an error (HTTP {status}).")
            self._sleep(min(wait, MAX_RETRY_WAIT))
        raise AssertionError("unreachable")  # pragma: no cover


def _retry_after(response) -> float:
    raw = response.headers.get("Retry-After") or response.headers.get("x-ratelimit-reset") or ""
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 0.0
