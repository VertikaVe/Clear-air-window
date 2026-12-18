from datetime import timedelta

import pytest
from clearair.domain import aqi
from clearair.domain.freshness import freshness
from clearair.domain.history import summarize
from clearair.domain.windows import best_windows
from clearair.services.location_service import distance_km
from clearair.utils.openmeteo_parse import parse_hourly

from .. import fakes


@pytest.mark.parametrize("scale,pollutant,concentration,expected", [
    ("in", "pm2_5", 45, 75),  # worked example in CPCB material
    ("in", "pm2_5", 30, 50), ("in", "pm2_5", 250, 400), ("in", "pm10", 100, 100),
    ("us", "pm2_5", 9.0, 50), ("us", "pm2_5", 35.4, 100), ("us", "pm2_5", 125.4, 200),
    ("eu", "pm2_5", 10, 20), ("us", "pm2_5", 9999, 500), ("us", "pm2_5", -5, 0),
])
def test_sub_index_breakpoints(scale, pollutant, concentration, expected):
    assert aqi.sub_index(scale, pollutant, concentration) == expected


@pytest.mark.parametrize("scale,value,category", [
    ("in", 50, "good"), ("in", 51, "satisfactory"), ("in", 450, "severe"),
    ("us", 101, "moderate"), ("eu", 101, "severe"),
])
def test_categories(scale, value, category):
    result = aqi.describe(scale, value)
    assert result["category"] == category
    assert result["explanation"] and result["advice"]


def test_no_value_means_no_category():
    assert aqi.describe("us", None) is None


def rows(hours=30, **values):
    start = fakes.NOW - timedelta(hours=hours)
    return [{"time": start + timedelta(hours=i), **values} for i in range(hours)]


def test_india_aqi_needs_three_pollutants_including_particles():
    assert aqi.india_aqi_at(rows(pm2_5=45, pm10=50), 29) == (None, None)
    assert aqi.india_aqi_at(rows(nitrogen_dioxide=10, ozone=10, sulphur_dioxide=10), 29) == (None, None)
    assert aqi.india_aqi_at(rows(pm2_5=45, pm10=50, ozone=10), 29) == (75, "pm2_5")


def test_india_aqi_needs_sixteen_hours():
    assert aqi.india_aqi_at(rows(hours=10, pm2_5=45, pm10=50, ozone=10), 9) == (None, None)


def parsed(body, names):
    return parse_hourly(body, names, (), "test")


AIR = ("pm2_5", "pm10", "us_aqi", "european_aqi", "nitrogen_dioxide", "ozone",
       "sulphur_dioxide", "carbon_monoxide")
WEATHER = tuple(k for k in fakes.weather_body()["hourly"] if k != "time")


def windows(**options):
    air = parsed(fakes.air_body(), AIR)["hourly"]
    weather = options.pop("weather", None) or parsed(fakes.weather_body(), WEATHER)["hourly"]
    return best_windows(air, weather, now=fakes.NOW, utc_offset=fakes.OFFSET, **options)


def test_windows_prefer_clean_hours_and_do_not_overlap():
    result = windows(duration=2, earliest=0, latest=24)
    best = result["windows"][0]
    assert best["local_start"][11:13] in ("19", "20")  # synthetic minimum is 20:00
    assert best["cleaner_than_typical_percent"] > 0
    spans = sorted((w["start"], w["end"]) for w in result["windows"])
    assert all(first[1] <= second[0] for first, second in zip(spans, spans[1:], strict=False))


@pytest.mark.parametrize("scale", ["us", "eu", "in"])
def test_windows_respect_allowed_hours_and_future_only(scale):
    for window in windows(scale=scale, earliest=7, latest=10)["windows"]:
        assert 7 <= int(window["local_start"][11:13]) < 10
        assert window["start"] > "2026-12-17T06:40"


def test_rain_moves_the_recommendation():
    weather = parsed(fakes.weather_body(), WEATHER)["hourly"]
    for row in weather:
        if 17 <= (row["time"] + timedelta(seconds=fakes.OFFSET)).hour <= 23:
            row["precipitation_probability"] = 100
    best = windows(weather=weather, earliest=0, latest=24)["windows"][0]
    assert not 17 <= int(best["local_start"][11:13]) <= 23


def test_polluted_best_window_carries_a_caution():
    air = [{**row, "pm2_5": row["pm2_5"] + 100} for row in parsed(fakes.air_body(), AIR)["hourly"]]
    result = best_windows(air, [], now=fakes.NOW, utc_offset=fakes.OFFSET)
    assert "comparatively better" in result["caution"]


def test_clean_best_window_has_no_caution():
    assert windows(earliest=0, latest=24)["caution"] is None


def test_no_forecast_hours_gives_no_windows():
    result = best_windows([], [], now=fakes.NOW, utc_offset=0)
    assert result["windows"] == [] and result["caution"]


def test_history_excludes_today_and_future():
    air = parsed(fakes.air_body(past_days=14), AIR)["hourly"]
    result = summarize(air, now=fakes.NOW, utc_offset=fakes.OFFSET, scale="us")
    assert len(result["daily"]) == 14
    assert max(d["date"] for d in result["daily"]) == "2026-12-16"
    assert any("cleanest around 20:00" in text for text in result["insights"])


def test_history_without_data():
    result = summarize(rows(pm2_5=None, pm10=None, us_aqi=None), now=fakes.NOW, utc_offset=0, scale="us")
    assert result["daily"] == [] and "Not enough" in result["insights"][0]


@pytest.mark.parametrize("minutes,status", [(10, "fresh"), (200, "delayed"), (600, "stale"), (3000, "offline")])
def test_freshness(minutes, status):
    assert freshness(fakes.NOW - timedelta(minutes=minutes), fakes.NOW)["status"] == status


def test_freshness_unknown():
    assert freshness(None, fakes.NOW)["status"] == "unknown"


def test_distance():
    assert distance_km(0, 0, 0, 0) == 0
    assert distance_km(28.6139, 77.2090, 19.0760, 72.8777) == pytest.approx(1148, rel=0.01)


@pytest.mark.parametrize("pm25,expected", [(9.0, 50), (9.1, 51), (35.4, 100), (35.5, 101), (55.5, 151), (225.5, 301)])
def test_us_bands_start_one_step_above_the_previous(pm25, expected):
    assert aqi.sub_index("us", "pm2_5", pm25) == expected


def test_hour_with_missing_pm_is_not_scored():
    assert aqi.hourly_score("us", {"pm2_5": None, "pm10": 5}) is None


def test_hours_without_weather_are_not_recommended():
    air = parsed(fakes.air_body(), AIR)["hourly"]
    weather = parsed(fakes.weather_body(), WEATHER)["hourly"]
    gap = next(w["time"] for w in weather if w["time"] > fakes.NOW + timedelta(hours=14))
    weather = [w for w in weather if w["time"] != gap]
    result = best_windows(air, weather, now=fakes.NOW, utc_offset=fakes.OFFSET, earliest=0, latest=24, count=20)
    assert all(w["start"] != gap.strftime("%Y-%m-%dT%H:%M:%SZ") for w in result["windows"])
