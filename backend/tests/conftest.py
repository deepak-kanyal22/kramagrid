"""Shared fixtures for backend tests."""

import pytest

from app.dataset import load_seed
from app.security import reset_rate_limits
from app.solver import TimetableSolver


@pytest.fixture(autouse=True)
def reset_rate_limit_state():
    """Keep in-memory rate limits isolated between tests."""
    reset_rate_limits()
    yield
    reset_rate_limits()


@pytest.fixture(scope="session")
def seed_ds():
    return load_seed()


@pytest.fixture(scope="session")
def solved_balanced(seed_ds):
    """One valid balanced timetable reused across read-only tests."""
    return TimetableSolver(
        seed_ds, profile="balanced", time_limit=1.0, random_seed=42
    ).solve()
