"""Flask application factory."""

import logging

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from ..config import PROJECT_ROOT, Settings
from ..container import build_dashboard_service
from ..errors import AppError
from ..logging_config import configure_logging
from ..services.places_service import PlaceService
from ..storage import create_storage
from ..utils.ratelimit import SlidingWindowLimiter
from .routes import api

log = logging.getLogger(__name__)

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(self), camera=(), microphone=()",
}


def create_app(settings: Settings | None = None, *, dashboard_service=None, storage=None) -> Flask:
    settings = settings or Settings.from_env()
    configure_logging(settings.log_level)

    app = Flask(__name__, static_folder=str(PROJECT_ROOT / "frontend"), static_url_path="")
    app.config.update(SETTINGS=settings, MAX_CONTENT_LENGTH=8 * 1024)
    app.extensions["dashboard_service"] = dashboard_service or build_dashboard_service(settings)
    app.extensions["place_service"] = PlaceService(storage or create_storage(settings))
    app.register_blueprint(api)

    if not settings.stations_enabled:
        log.warning("OPENAQ_API_KEY is not set: station features are disabled.")

    limiter = SlidingWindowLimiter(settings.api_rate_limit_per_minute)

    allowed_hosts = {"localhost", "127.0.0.1", "[::1]", settings.host.lower(), *settings.allowed_hosts}

    @app.before_request
    def check_host():
        # Blocks DNS-rebinding: a hostile site resolving to 127.0.0.1 would otherwise be same-origin.
        if request.host.rsplit(":", 1)[0].lower() not in allowed_hosts and request.host.lower() not in allowed_hosts:
            return _error(400, "invalid_host", "This host name is not allowed. Set ALLOWED_HOSTS to add it.")
        return None

    @app.before_request
    def rate_limit():
        if request.path.startswith("/api/"):
            wait = limiter.acquire(request.remote_addr or "")
            if wait:
                return _error(429, "rate_limited", "Too many requests. Please slow down.", wait)
        return None

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.after_request
    def headers(response):
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(AppError)
    def app_error(exc):
        return _error(exc.status, exc.code, exc.message, exc.retry_after)

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return _error(exc.code, exc.name.lower().replace(" ", "_"), exc.description)

    @app.errorhandler(Exception)
    def unexpected(exc):
        log.exception("Unhandled error on %s", request.path)
        return _error(500, "internal_error", "Something went wrong on our side.")

    return app


def _error(status, code, message, retry_after=None):
    response = jsonify(error={"code": code, "message": message, "retry_after": retry_after})
    if retry_after:
        response.headers["Retry-After"] = str(retry_after)
    return response, status
