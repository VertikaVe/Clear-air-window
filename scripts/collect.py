"""Record one reading for every saved place (local alternative to the AWS Lambda).

python scripts/collect.py
"""

import json
import sys

import _bootstrap  # noqa: F401
from clearair.config import ConfigError, Settings
from clearair.container import build_dashboard_service
from clearair.errors import AppError
from clearair.logging_config import configure_logging
from clearair.services.collector import collect_snapshots
from clearair.storage import create_storage


def main() -> int:
    try:
        settings = Settings.from_env()
        configure_logging(settings.log_level)
        result = collect_snapshots(
            build_dashboard_service(settings), create_storage(settings),
            settings.default_scale, settings.stations_enabled,
        )
    except (ConfigError, AppError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    if not result["places"]:
        print("No saved places yet. Save one in the dashboard first.")
    return 1 if result["places"] and not result["saved"] else 0


if __name__ == "__main__":
    sys.exit(main())
