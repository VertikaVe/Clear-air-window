"""Calls the REAL providers. Skipped unless RUN_LIVE_TESTS=1."""

import os
import subprocess
import sys

import pytest

from ..conftest import ROOT

pytestmark = [pytest.mark.live,
              pytest.mark.skipif(os.environ.get("RUN_LIVE_TESTS") != "1", reason="set RUN_LIVE_TESTS=1")]


def test_live_integrations():
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_live.py")],
                            capture_output=True, text=True, timeout=180)
    assert result.returncode != 1, result.stdout + result.stderr
    if result.returncode == 2:
        pytest.skip("Open-Meteo verified; OpenAQ skipped because OPENAQ_API_KEY is not set")
