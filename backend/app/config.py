"""Runtime configuration for the KramaGrid backend.

Everything is read from environment variables at call time so tests,
local development and deployments can override values without editing
code.
"""

from __future__ import annotations

import math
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
    """Default CP-SAT time budget per variant, in seconds (clamped 0.5-30)."""
    try:
        value = float(os.environ.get("KRAMAGRID_TIME_LIMIT", "2.0"))
    except ValueError:
        value = 2.0
    if not math.isfinite(value):
        value = 2.0
    return max(0.5, min(30.0, value))


def default_seed() -> int:
    """Default solver random seed."""
    try:
        return int(os.environ.get("KRAMAGRID_SEED", "42"))
    except ValueError:
        return 42


def version_retention() -> int:
    """Maximum historical snapshots retained per schedule (default 20)."""
    try:
        value = int(os.environ.get("KRAMAGRID_VERSION_RETENTION", "20"))
    except ValueError:
        value = 20
    return max(1, value)


def cors_origins() -> list[str]:
    """Explicitly allowed CORS origins (empty by default = same-origin only).

    A wildcard value is intentionally ignored so a browser origin boundary is
    never disabled by configuration accident.
    """
    raw = os.environ.get("KRAMAGRID_CORS_ORIGINS", "")
    return [o.strip() for o in raw.split(",") if o.strip() and o.strip() != "*"]


def api_token() -> str | None:
    """Optional operator token required on mutating routes when configured."""
    value = os.environ.get("KRAMAGRID_API_TOKEN", "").strip()
    return value or None


def basic_auth_credentials() -> tuple[str, str] | None:
    """Optional app-level HTTP Basic Auth credentials.

    Enabled only when both username and password env vars are non-empty.
    """
    user = os.environ.get("KRAMAGRID_BASIC_AUTH_USER", "").strip()
    password = os.environ.get("KRAMAGRID_BASIC_AUTH_PASSWORD", "")
    if not user or not password:
        return None
    return user, password


def _positive_int_env(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except ValueError:
        value = default
    return max(1, value)


def rate_limit_generate_per_minute() -> int:
    """Maximum POST /api/generate requests per client per minute."""
    return _positive_int_env("KRAMAGRID_RATE_LIMIT_GENERATE", 6)


def rate_limit_move_per_minute() -> int:
    """Maximum POST /api/schedules/{id}/move requests per client per minute."""
    return _positive_int_env("KRAMAGRID_RATE_LIMIT_MOVE", 30)


def max_body_bytes() -> int:
    """Maximum accepted HTTP request body size in bytes."""
    try:
        value = int(os.environ.get("KRAMAGRID_MAX_BODY_BYTES", "2000000"))
    except ValueError:
        value = 2_000_000
    return max(1, value)


def solver_concurrency() -> int:
    """Maximum number of concurrent CP-SAT solves in this process."""
    try:
        value = int(os.environ.get("KRAMAGRID_SOLVER_CONCURRENCY", "1"))
    except ValueError:
        value = 1
    return max(1, min(8, value))


def hsts_enabled() -> bool:
    """Enable HSTS only when explicitly requested (HTTPS deployments)."""
    return os.environ.get("KRAMAGRID_ENABLE_HSTS", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def docs_disabled() -> bool:
    """Optionally disable interactive API docs in exposed deployments."""
    return os.environ.get("KRAMAGRID_DISABLE_DOCS", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
