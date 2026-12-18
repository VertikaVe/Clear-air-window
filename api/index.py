import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"

sys.path.insert(0, str(BACKEND))

from clearair.api.app import create_app
from clearair.config import Settings

settings = Settings.from_env()
app = create_app(settings)