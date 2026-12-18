"""HTTP layer: parse and validate input, call a service, return JSON."""

from flask import Blueprint, current_app, jsonify, request

from ..domain.windows import ACTIVITIES
from ..errors import ValidationError
from ..services.places_service import MAX_PLACES
from ..utils.validation import (
    clean_text,
    parse_choice,
    parse_coordinates,
    parse_float,
    parse_int,
    parse_place_id,
)

api = Blueprint("api", __name__, url_prefix="/api")

SCALES = ("us", "eu", "in")


def _service():
    return current_app.extensions["dashboard_service"]


def _places():
    return current_app.extensions["place_service"]


def _location():
    lat, lon = parse_coordinates(request.args.get("lat"), request.args.get("lon"))
    default = current_app.config["SETTINGS"].default_scale
    return lat, lon, parse_choice(request.args.get("scale"), "scale", SCALES, default)


@api.get("/health")
def health():
    settings = current_app.config["SETTINGS"]
    _places().list_all()  # raises StorageError if the database is unreachable
    return jsonify(status="ok", storage=settings.storage_backend, stations_enabled=settings.stations_enabled)


@api.get("/config")
def config():
    settings = current_app.config["SETTINGS"]
    return jsonify(
        default_scale=settings.default_scale,
        stations_enabled=settings.stations_enabled,
        activities=list(ACTIVITIES),
        max_places=MAX_PLACES,
    )


@api.get("/search")
def search():
    query = clean_text(request.args.get("q"), "q", minimum=2)
    return jsonify(results=_service().search(query))


@api.get("/overview")
def overview():
    lat, lon, scale = _location()
    return jsonify(_service().overview(lat, lon, scale))


@api.get("/windows")
def windows():
    lat, lon, scale = _location()
    args = request.args
    earliest = parse_int(args.get("earliest"), "earliest", 0, 23, 5)
    latest = parse_int(args.get("latest"), "latest", 1, 24, 22)
    duration = parse_int(args.get("duration"), "duration", 1, 4, 1)
    if latest - earliest < duration:
        raise ValidationError("The time range is shorter than the activity duration")
    return jsonify(
        _service().windows(
            lat, lon, scale,
            activity=parse_choice(args.get("activity"), "activity", ACTIVITIES, "walk"),
            duration=duration,
            sensitive=parse_choice(args.get("sensitive"), "sensitive", ("0", "1"), "0") == "1",
            earliest=earliest,
            latest=latest,
        )
    )


@api.get("/history")
def history():
    lat, lon, scale = _location()
    days = parse_int(request.args.get("days"), "days", 7, 90, 30)
    return jsonify(_service().history(lat, lon, scale, days))


@api.get("/stations")
def stations():
    lat, lon, _ = _location()
    return jsonify(_service().stations(lat, lon))


@api.get("/compare")
def compare():
    """?p=lat,lon,name repeated 2 to 6 times."""
    raw = request.args.getlist("p")
    if not 2 <= len(raw) <= 6:
        raise ValidationError("Choose between 2 and 6 places to compare")
    places = []
    for item in raw:
        parts = item.split(",", 2)
        if len(parts) != 3:
            raise ValidationError("Each place must be lat,lon,name")
        places.append(
            {"lat": parse_float(parts[0], "lat", -90, 90), "lon": parse_float(parts[1], "lon", -180, 180),
             "name": clean_text(parts[2], "name")}
        )
    default = current_app.config["SETTINGS"].default_scale
    scale = parse_choice(request.args.get("scale"), "scale", SCALES, default)
    return jsonify(_service().compare(places, scale))


@api.get("/places")
def list_places():
    return jsonify(places=_places().list_all())


@api.post("/places")
def add_place():
    # Requiring JSON blocks cross-site HTML form posts.
    body = request.get_json(silent=True) if request.is_json else None
    if not isinstance(body, dict):
        raise ValidationError("Send a JSON object with name, lat and lon")
    name = clean_text(body.get("name"), "name")
    lat, lon = parse_coordinates(body.get("lat"), body.get("lon"))
    return jsonify(_places().add(name, lat, lon)), 201


@api.delete("/places/<pid>")
def delete_place(pid):
    _places().delete(parse_place_id(pid))
    return "", 204


@api.get("/places/<pid>/snapshots")
def snapshots(pid):
    days = parse_int(request.args.get("days"), "days", 1, 90, 7)
    return jsonify(snapshots=_places().snapshots(parse_place_id(pid), days))
