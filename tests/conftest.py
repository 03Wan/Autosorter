from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# The ``pytest`` console entry point does not consistently prepend the current
# project directory on every supported Python/Windows combination.  Make test
# imports deterministic for local runs and CI alike.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Collection imports main.py; isolate its user-data paths before test modules load.
os.environ.setdefault("AUTOSORTER_DATA_DIR", tempfile.mkdtemp(prefix="autosorter-tests-"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app
