"""Runtime configuration for the KramaGrid backend.

Everything is read from environment variables at call time so tests,
local development and deployments can override values without editing
code.
"""

from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
SEED_PATH = DATA_DIR / "seed_college.json"
DATASET_PATH = DATA_DIR / "dataset.json"


def db_path() -> str:
    """Path to the SQLite database used for schedules and versions."""
    return os.environ.get("KRAMAGRID_DB", str(DATA_DIR / "schedules.db"))


def default_time_limit() -> float:
    """Default CP-SAT time budget per variant, in seconds."""
    try:
        value = float(os.environ.get("KRAMAGRID_TIME_LIMIT", "2.0"))
    except ValueError:
        value = 2.0
    return max(0.5, value)


def default_seed() -> int:
    """Default solver random seed."""
    try:
        return int(os.environ.get("KRAMAGRID_SEED", "42"))
    except ValueError:
        return 42


def cors_origins() -> list[str]:
    """Allowed CORS origins for the API (comma-separated env value)."""
    raw = os.environ.get("KRAMAGRID_CORS_ORIGINS", "*")
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    return origins or ["*"]
