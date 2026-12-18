"""AQI scales.

European: index from Open-Meteo (bands as documented there). India: CPCB National AQI (2014). US: EPA AQI with the 2024 PM2.5 breakpoints.
Each pollutant has (concentration, index) knots; values in between are linear.
Units are µg/m³ except India CO, which is mg/m³.
"""

from dataclasses import dataclass
from itertools import pairwise


def _knots(concentrations, indices):
    return tuple(zip(concentrations, indices, strict=False))


_IN = (0, 50, 100, 200, 300, 400, 500)
_US = (0, 50, 100, 150, 200, 300, 500)

BREAKPOINTS = {
    "in": {
        "pm2_5": _knots((0, 30, 60, 90, 120, 250, 380), _IN),
        "pm10": _knots((0, 50, 100, 250, 350, 430, 510), _IN),
        "nitrogen_dioxide": _knots((0, 40, 80, 180, 280, 400, 520), _IN),
        "ozone": _knots((0, 50, 100, 168, 208, 748, 1000), _IN),
        "carbon_monoxide": _knots((0, 1, 2, 10, 17, 34, 51), _IN),
        "sulphur_dioxide": _knots((0, 40, 80, 380, 800, 1600, 2400), _IN),
    },
    "eu": {
        "pm2_5": _knots((0, 10, 20, 25, 50, 75, 800), (0, 20, 40, 60, 80, 100, 500)),
        "pm10": _knots((0, 20, 40, 50, 100, 150, 1200), (0, 20, 40, 60, 80, 100, 500)),
    },
    "us": {
        "pm2_5": _knots((0, 9.0, 35.4, 55.4, 125.4, 225.4, 325.4), _US),
        "pm10": _knots((0, 54, 154, 254, 354, 424, 604), _US),
    },
}

# India: averaging window in hours and minimum hours of data required.
IN_WINDOWS = {
    "pm2_5": (24, 16), "pm10": (24, 16), "nitrogen_dioxide": (24, 16),
    "sulphur_dioxide": (24, 16), "ozone": (8, 6), "carbon_monoxide": (8, 6),
}

POLLUTANT_LABELS = {
    "pm2_5": "PM2.5", "pm10": "PM10", "nitrogen_dioxide": "NO₂",
    "sulphur_dioxide": "SO₂", "ozone": "O₃", "carbon_monoxide": "CO",
}


SCALE_NAMES = {"us": "US AQI", "eu": "European AQI", "in": "India NAQI (calculated by this app)"}
PROVIDER_FIELDS = {"us": "us_aqi", "eu": "european_aqi"}


@dataclass(frozen=True)
class Category:
    upper: int
    key: str
    label: str
    explanation: str
    advice: str
    sensitive_advice: str


CATEGORIES = {
    "in": (
        Category(50, "good", "Good", "Minimal health impact.",
                 "A fine time to be outdoors.", "Enjoy normal outdoor activity."),
        Category(100, "satisfactory", "Satisfactory", "May cause minor breathing discomfort to sensitive people.",
                 "Outdoor activity is fine for most people.", "Watch for coughing or breathlessness during hard exercise."),
        Category(200, "moderate", "Moderately polluted",
                 "May cause breathing discomfort to people with lung or heart disease, children and older adults.",
                 "Prefer lighter or shorter exercise outdoors.", "Limit prolonged or strenuous outdoor activity."),
        Category(300, "poor", "Poor", "May cause breathing discomfort to most people on prolonged exposure.",
                 "Reduce long or strenuous outdoor activity.", "Stay indoors where you can; keep medication handy."),
        Category(400, "very_poor", "Very poor", "May cause respiratory illness on prolonged exposure.",
                 "Avoid outdoor exercise.", "Stay indoors and follow your doctor's plan."),
        Category(500, "severe", "Severe", "Affects healthy people and seriously impacts those with existing disease.",
                 "Stay indoors and keep activity light.", "Stay indoors; seek medical help if symptoms worsen."),
    ),
    "eu": tuple(
        Category(upper, key, label, f"European AQI band: {label.lower()}.", advice, sensitive)
        for upper, key, label, advice, sensitive in (
            (20, "good", "Good", "A fine time to be outdoors.", "Enjoy normal outdoor activity."),
            (40, "satisfactory", "Fair", "Outdoor activity is fine for most people.", "Watch for symptoms."),
            (60, "moderate", "Moderate", "Ease off if you notice symptoms.", "Consider lighter activity."),
            (80, "poor", "Poor", "Reduce intense outdoor activity.", "Reduce outdoor activity."),
            (100, "very_poor", "Very poor", "Avoid strenuous outdoor activity.", "Stay indoors."),
            (500, "severe", "Extremely poor", "Stay indoors where you can.", "Stay indoors."),
        )
    ),
    "us": (
        Category(50, "good", "Good", "Air quality poses little or no risk.",
                 "A fine time to be outdoors.", "Enjoy normal outdoor activity."),
        Category(100, "satisfactory", "Moderate", "Acceptable, with some risk for unusually sensitive people.",
                 "Outdoor activity is fine for most people.", "Consider shorter, easier exertion."),
        Category(150, "moderate", "Unhealthy for sensitive groups", "Sensitive groups may experience health effects.",
                 "Take breaks during hard exercise.", "Reduce prolonged or heavy exertion."),
        Category(200, "poor", "Unhealthy", "Some of the public, and more of the sensitive groups, may feel effects.",
                 "Reduce prolonged or heavy exertion.", "Avoid prolonged or heavy exertion."),
        Category(300, "very_poor", "Very unhealthy", "Health alert: risk is increased for everyone.",
                 "Avoid prolonged or heavy exertion.", "Stay indoors."),
        Category(500, "severe", "Hazardous", "Emergency conditions: everyone is more likely to be affected.",
                 "Avoid all outdoor exertion.", "Stay indoors and keep activity light."),
    ),
}


US_STEP = {"pm2_5": 0.1, "pm10": 1}


def _us_sub_index(pollutant: str, concentration: float) -> int:
    """EPA method: truncate, then bands start one step (and one index point) above the previous band."""
    step = US_STEP[pollutant]
    concentration = int(max(0.0, concentration) / step + 1e-9) * step
    knots = BREAKPOINTS["us"][pollutant]
    for n, ((_, i_prev), (c_high, i_high)) in enumerate(pairwise(knots)):
        c_low, i_low = (0.0, 0) if n == 0 else (knots[n][0] + step, i_prev + 1)
        if concentration <= c_high + 1e-9:
            return round(i_low + (concentration - c_low) * (i_high - i_low) / (c_high - c_low))
    return 500


def sub_index(scale: str, pollutant: str, concentration: float) -> int:
    if scale == "us":
        return _us_sub_index(pollutant, concentration)
    knots = BREAKPOINTS[scale][pollutant]
    concentration = max(0.0, concentration)
    for (c_low, i_low), (c_high, i_high) in pairwise(knots):
        if concentration <= c_high:
            return round(i_low + (concentration - c_low) * (i_high - i_low) / (c_high - c_low))
    return 500


def categorize(scale: str, aqi: float) -> Category:
    for category in CATEGORIES[scale]:
        if round(aqi) <= category.upper:
            return category
    return CATEGORIES[scale][-1]


def describe(scale: str, aqi: int | None, dominant: str | None = None) -> dict | None:
    if aqi is None:
        return None
    category = categorize(scale, aqi)
    return {
        "scale": scale,
        "value": round(aqi),
        "system": SCALE_NAMES[scale],
        "category": category.key,
        "label": category.label,
        "explanation": category.explanation,
        "advice": category.advice,
        "sensitive_advice": category.sensitive_advice,
        "dominant_pollutant": POLLUTANT_LABELS.get(dominant),
    }


def _mean_at(rows, index, pollutant, hours, minimum):
    window = rows[max(0, index - hours + 1) : index + 1]
    values = [r[pollutant] for r in window if r.get(pollutant) is not None]
    return sum(values) / len(values) if len(values) >= minimum else None


def india_aqi_at(rows: list[dict], index: int) -> tuple[int | None, str | None]:
    """National AQI for the hour at `index` of a gap-free hourly series.

    CPCB requires at least three pollutants, one of which is PM2.5 or PM10.
    """
    indices = {}
    for pollutant, (hours, minimum) in IN_WINDOWS.items():
        mean = _mean_at(rows, index, pollutant, hours, minimum)
        if mean is None:
            continue
        if pollutant == "carbon_monoxide":
            mean /= 1000  # provider gives µg/m³
        indices[pollutant] = sub_index("in", pollutant, mean)
    if len(indices) < 3 or not {"pm2_5", "pm10"} & indices.keys():
        return None, None
    dominant = max(indices, key=indices.get)
    return indices[dominant], dominant


def provider_aqi_at(rows: list[dict], index: int, field: str) -> tuple[int | None, str | None]:
    """US or European AQI as computed by the provider (all pollutants)."""
    value = rows[index].get(field)
    return (None if value is None else round(value)), None


def aqi_at(scale: str, rows: list[dict], index: int):
    if scale == "in":
        return india_aqi_at(rows, index)
    return provider_aqi_at(rows, index, PROVIDER_FIELDS[scale])


def hourly_score(scale: str, row: dict) -> int | None:
    """Comparison score for ONE hour from PM concentrations.

    This is not an official AQI (those use 24 h averages). It is used only to rank
    forecast hours against each other.
    """
    if row.get("pm2_5") is None or row.get("pm10") is None:
        return None  # a missing component could hide the dominant pollutant
    return max(sub_index(scale, p, row[p]) for p in ("pm2_5", "pm10"))
