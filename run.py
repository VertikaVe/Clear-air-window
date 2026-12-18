"""Start Clear Air Window:  python run.py"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

try:
    from clearair.api.app import create_app
    from clearair.config import ConfigError, Settings
    from clearair.errors import AppError
    from dotenv import load_dotenv
    from waitress import serve
except ImportError as exc:
    sys.exit(f"Missing dependency ({exc.name}). Run: python -m pip install -r requirements.txt")


def main() -> None:
    load_dotenv(ROOT / ".env")  # real environment variables take precedence
    try:
        settings = Settings.from_env()
        app = create_app(settings)
    except ConfigError as exc:
        sys.exit(f"Configuration error: {exc}")
    except ImportError as exc:
        sys.exit(f"Missing dependency ({exc.name}). Run: python -m pip install -r requirements-aws.txt")
    except AppError as exc:
        sys.exit(f"Startup failed: {exc.message}")
    print(f"Clear Air Window is running at http://{settings.host}:{settings.port}  (Ctrl+C to stop)", flush=True)
    serve(app, host=settings.host, port=settings.port, threads=8)


if __name__ == "__main__":
    main()
