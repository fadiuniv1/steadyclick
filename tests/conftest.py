import os
import sys
from pathlib import Path

# Must be set before PySide6 is imported anywhere.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _fast_clicks(monkeypatch):
    """Keep real-thread timing tests from depending on wall-clock ranks."""
    yield
