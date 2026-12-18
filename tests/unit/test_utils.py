import pytest
import requests
from clearair.config import ConfigError, Settings
from clearair.errors import ProviderError, ProviderTimeoutError, RateLimitedError, ValidationError
from clearair.utils import validation
from clearair.utils.cache import TTLCache
from clearair.utils.http_client import HttpClient
from clearair.utils.ratelimit import SlidingWindowLimiter

from .. import fakes

URL = "https://air-quality-api.open-meteo.com/v1/air-quality"


@pytest.mark.parametrize("lat,lon", [("91", "0"), ("0", "181"), ("abc", "0"), ("nan", "0"),
                                     ("inf", "0"), (None, "0"), (True, "0")])
def test_invalid_coordinates(lat, lon):
    with pytest.raises(ValidationError):
        validation.parse_coordinates(lat, lon)


def test_clean_text_strips_control_characters():
    assert validation.clean_text("  New\x00\u202e \n Delhi ", "name") == "New Delhi"
    for bad in ("", "\x00\x01", "x" * 81, None, 5):
        with pytest.raises(ValidationError):
            validation.clean_text(bad, "name")


def client(session, retries=2):
    waits = []
    return HttpClient(timeout=1, retries=retries, session=session, sleep=waits.append), waits


def fetch(http):
    return http.get_json("Test", URL, {"past_days": 0, "forecast_days": 1})


def test_retries_server_errors_then_succeeds():
    session = fakes.FakeSession(air=[fakes.down(503), fakes.FakeResponse({"ok": 1})])
    http, waits = client(session)
    assert fetch(http) == {"ok": 1}
    assert len(waits) == 1


def test_timeout_is_retried_then_reported():
    session = fakes.FakeSession(air=fakes.TIMEOUT)
    http, _ = client(session)
    with pytest.raises(ProviderTimeoutError):
        fetch(http)
    assert len(session.calls) == 3


def test_connection_error():
    http, _ = client(fakes.FakeSession(air=requests.ConnectionError("x")))
    with pytest.raises(ProviderError, match="Could not connect"):
        fetch(http)


@pytest.mark.parametrize("status,message,calls", [(401, "API key", 1), (403, "API key", 1),
                                                  (400, "HTTP 400", 1), (500, "HTTP 500", 3)])
def test_http_errors(status, message, calls):
    session = fakes.FakeSession(air=fakes.down(status))
    http, _ = client(session)
    with pytest.raises(ProviderError, match=message):
        fetch(http)
    assert len(session.calls) == calls


def test_long_rate_limit_is_not_waited_for():
    session = fakes.FakeSession(air=fakes.FakeResponse({}, 429, {"Retry-After": "120"}))
    http, waits = client(session)
    with pytest.raises(RateLimitedError) as error:
        fetch(http)
    assert error.value.retry_after == 120 and waits == []


def test_short_rate_limit_is_honoured():
    session = fakes.FakeSession(air=[fakes.FakeResponse({}, 429, {"x-ratelimit-reset": "2"}),
                                     fakes.FakeResponse({"ok": 1})])
    http, waits = client(session)
    assert fetch(http) == {"ok": 1} and waits == [2.0]


@pytest.mark.parametrize("body", ["<html>oops</html>", "[1, 2]"])
def test_bad_body(body):
    http, _ = client(fakes.FakeSession(air=fakes.FakeResponse(body)))
    with pytest.raises(ProviderError):
        fetch(http)


def test_cache_serves_stale_only_within_limit():
    now = [0.0]
    cache = TTLCache(clock=lambda: now[0])

    def fail():
        raise ProviderError("down")

    assert cache.get_or_load("k", 10, lambda: "v", 100) == ("v", False)
    assert cache.get_or_load("k", 10, fail, 100) == ("v", False)
    now[0] = 50
    assert cache.get_or_load("k", 10, fail, 100) == ("v", True)
    now[0] = 200
    with pytest.raises(ProviderError):
        cache.get_or_load("k", 10, fail, 100)


def test_cache_is_bounded():
    cache = TTLCache(max_entries=2)
    for key in range(5):
        cache.get_or_load(key, 10, lambda: key)
    assert len(cache._data) == 2


def test_limiter():
    now = [0.0]
    limiter = SlidingWindowLimiter(2, 60, clock=lambda: now[0])
    assert limiter.acquire("a") == 0 and limiter.acquire("a") == 0
    assert limiter.acquire("a") > 0 and limiter.acquire("b") == 0
    now[0] = 61
    assert limiter.acquire("a") == 0


def test_settings_defaults_need_no_variables():
    settings = Settings.from_env({})
    assert settings.default_scale == "us" and not settings.stations_enabled


@pytest.mark.parametrize("name,value", [("PORT", "abc"), ("PORT", "70000"), ("HTTP_RETRIES", "-1"),
                                        ("STORAGE_BACKEND", "mongo"), ("DEFAULT_AQI_SCALE", "xx"),
                                        ("LOG_LEVEL", "loud")])
def test_settings_reject_bad_values(name, value):
    with pytest.raises(ConfigError, match=name):
        Settings.from_env({name: value})


def test_settings_never_print_the_key():
    assert "s3cret" not in repr(Settings.from_env({"OPENAQ_API_KEY": "s3cret"}))
