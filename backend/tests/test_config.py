"""Tests for runtime configuration defaults."""

import pytest

from app.api import GenerateRequest
from app.config import default_seed, default_time_limit, version_retention


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0.1", 0.5),
        ("0.5", 0.5),
        ("5", 5.0),
        ("30", 30.0),
        ("99", 30.0),
        ("nan", 2.0),
        ("inf", 2.0),
        ("not-a-number", 2.0),
    ],
)
def test_default_time_limit_is_validated_and_clamped(monkeypatch, raw, expected):
    monkeypatch.setenv("KRAMAGRID_TIME_LIMIT", raw)
    assert default_time_limit() == expected


def test_default_time_limit_uses_default_when_unset(monkeypatch):
    monkeypatch.delenv("KRAMAGRID_TIME_LIMIT", raising=False)
    assert default_time_limit() == 2.0


def test_default_seed_reads_env_and_falls_back(monkeypatch):
    monkeypatch.setenv("KRAMAGRID_SEED", "7")
    assert default_seed() == 7
    monkeypatch.setenv("KRAMAGRID_SEED", "bad")
    assert default_seed() == 42
    monkeypatch.delenv("KRAMAGRID_SEED", raising=False)
    assert default_seed() == 42


def test_generate_request_uses_env_defaults(monkeypatch):
    monkeypatch.setenv("KRAMAGRID_TIME_LIMIT", "0.1")
    monkeypatch.setenv("KRAMAGRID_SEED", "7")
    req = GenerateRequest()
    # Time limit is clamped to the API's documented 0.5-30 range.
    assert req.time_limit == 0.5
    assert req.seed == 7

    explicit = GenerateRequest(time_limit=1.5, seed=99)
    assert explicit.time_limit == 1.5
    assert explicit.seed == 99


def test_version_retention_is_validated(monkeypatch):
    monkeypatch.delenv("KRAMAGRID_VERSION_RETENTION", raising=False)
    assert version_retention() == 20
    monkeypatch.setenv("KRAMAGRID_VERSION_RETENTION", "5")
    assert version_retention() == 5
    monkeypatch.setenv("KRAMAGRID_VERSION_RETENTION", "0")
    assert version_retention() == 1
    monkeypatch.setenv("KRAMAGRID_VERSION_RETENTION", "not-a-number")
    assert version_retention() == 20
