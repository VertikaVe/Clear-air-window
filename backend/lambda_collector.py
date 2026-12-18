"""AWS Lambda entry point: record a reading for every saved place (run on a schedule)."""

from clearair.config import Settings
from clearair.container import build_dashboard_service
from clearair.logging_config import configure_logging
from clearair.services.collector import collect_snapshots
from clearair.storage import create_storage


def handler(event, context):
    settings = Settings.from_env()
    configure_logging(settings.log_level)
    storage = create_storage(settings)
    result = collect_snapshots(
        build_dashboard_service(settings), storage, settings.default_scale, settings.stations_enabled
    )
    if result["places"] and not result["saved"]:
        # Fail the invocation so it shows up in Lambda metrics and logs.
        raise RuntimeError(f"Nothing could be collected: {result['failures']}")
    return result
