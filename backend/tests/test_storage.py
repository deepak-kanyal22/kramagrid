"""Tests for SQLite schedule storage and version history."""

import json
import sqlite3

import pytest

from app import storage
from app.dataset import load_seed
from app.models import Timetable


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("KRAMAGRID_DB", str(tmp_path / "test.db"))
    storage.clear_all()
    yield


def make_tt(
    tt_id="sched1", version=1, name="Balanced", status="draft", dataset=None
) -> Timetable:
    return Timetable(
        id=tt_id,
        name=name,
        profile="balanced",
        created_at="2026-01-01T00:00:00+00:00",
        assignments=[],
        metrics=None,
        status=status,
        version=version,
        dataset=dataset,
    )


def test_dataset_snapshot_roundtrip():
    ds = load_seed()
    storage.save_schedule(make_tt(dataset=ds))
    loaded = storage.get_schedule("sched1")
    assert loaded is not None
    assert loaded.dataset is not None
    assert loaded.dataset.college == ds.college
    assert loaded.dataset.semester == ds.semester
    assert len(loaded.dataset.courses) == len(ds.courses)


def test_version_restore_restores_dataset_snapshot():
    ds1 = load_seed()
    ds2 = ds1.model_copy(deep=True)
    ds2.college = "Edited College"
    storage.save_schedule(make_tt(version=1, name="First", dataset=ds1))
    storage.save_schedule(make_tt(version=2, name="Second", dataset=ds2))

    old = storage.get_version("sched1", 1)
    assert old is not None and old.dataset is not None
    assert old.dataset.college == ds1.college

    restored = storage.restore_version("sched1", 1)
    assert restored is not None and restored.dataset is not None
    assert restored.version == 3
    assert restored.dataset.college == ds1.college
    # The restored live row still carries the old dataset, while the
    # pre-restore version snapshot keeps the newer dataset.
    v2 = storage.get_version("sched1", 2)
    assert v2 is not None and v2.dataset is not None
    assert v2.dataset.college == "Edited College"


def test_database_uses_wal_schema_version_and_busy_timeout(tmp_path, monkeypatch):
    path = tmp_path / "wal.db"
    monkeypatch.setenv("KRAMAGRID_DB", str(path))
    storage.save_schedule(make_tt())

    conn = sqlite3.connect(path)
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert conn.execute("PRAGMA user_version").fetchone()[0] == storage.SCHEMA_VERSION
    finally:
        conn.close()

    conn = storage._connect()
    try:
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
    finally:
        conn.close()


def test_save_schedules_rolls_back_on_failure(monkeypatch):
    real_save = storage._save_schedule_row
    calls = {"n": 0}

    def flaky_save(conn, tt):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("simulated write failure")
        real_save(conn, tt)

    monkeypatch.setattr(storage, "_save_schedule_row", flaky_save)
    with pytest.raises(RuntimeError, match="simulated write failure"):
        storage.save_schedules([make_tt("a"), make_tt("b")])
    assert storage.list_schedules() == []


def test_legacy_database_is_migrated_with_dataset_column(tmp_path, monkeypatch):
    legacy = tmp_path / "legacy.db"
    conn = sqlite3.connect(legacy)
    conn.execute(
        """
        CREATE TABLE schedules (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            profile TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft',
            version INTEGER NOT NULL DEFAULT 1,
            score REAL,
            metrics_json TEXT,
            assignments_json TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE schedule_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            schedule_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            name TEXT NOT NULL,
            profile TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL,
            score REAL,
            metrics_json TEXT,
            assignments_json TEXT NOT NULL,
            saved_at TEXT NOT NULL,
            UNIQUE(schedule_id, version)
        )
        """
    )
    conn.execute(
        "INSERT INTO schedules (id, name, profile, created_at, status, version, assignments_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("legacy", "Legacy", "balanced", "2026-01-01T00:00:00+00:00", "draft", 1, json.dumps([])),
    )
    conn.commit()
    conn.close()
    monkeypatch.setenv("KRAMAGRID_DB", str(legacy))

    loaded = storage.get_schedule("legacy")
    assert loaded is not None
    assert loaded.dataset is None
    # Column was added, so saving a snapshot now works on the old DB.
    storage.save_schedule(loaded.model_copy(update={"dataset": load_seed(), "version": 2}))
    assert storage.get_schedule("legacy").dataset.college == load_seed().college


def test_save_and_get_roundtrip():
    storage.save_schedule(make_tt())
    loaded = storage.get_schedule("sched1")
    assert loaded is not None
    assert loaded.id == "sched1"
    assert loaded.name == "Balanced"
    assert loaded.version == 1
    assert loaded.assignments == []


def test_first_save_creates_no_versions():
    storage.save_schedule(make_tt())
    assert storage.list_versions("sched1") == []


def test_update_snapshots_previous_version():
    storage.save_schedule(make_tt(version=1, name="First"))
    storage.save_schedule(make_tt(version=2, name="Second"))
    versions = storage.list_versions("sched1")
    assert len(versions) == 1
    assert versions[0]["version"] == 1
    assert versions[0]["name"] == "First"
    assert storage.get_schedule("sched1").name == "Second"


def test_get_version_returns_snapshot_content():
    storage.save_schedule(make_tt(version=1, name="First"))
    storage.save_schedule(make_tt(version=2, name="Second"))
    old = storage.get_version("sched1", 1)
    assert old is not None
    assert old.name == "First"
    assert old.version == 1
    assert storage.get_version("sched1", 2) is None


def test_restore_version_creates_new_draft_version():
    storage.save_schedule(make_tt(version=1, name="First"))
    storage.save_schedule(make_tt(version=2, name="Second", status="published"))
    restored = storage.restore_version("sched1", 1)
    assert restored is not None
    assert restored.name == "First"
    assert restored.version == 3
    assert restored.status == "draft"
    versions = {v["version"] for v in storage.list_versions("sched1")}
    assert {1, 2}.issubset(versions)


def test_restore_unknown_version_returns_none():
    storage.save_schedule(make_tt())
    assert storage.restore_version("sched1", 99) is None
    assert storage.restore_version("missing", 1) is None


def test_delete_removes_schedule_and_versions():
    storage.save_schedule(make_tt(version=1))
    storage.save_schedule(make_tt(version=2))
    assert storage.delete_schedule("sched1") is True
    assert storage.get_schedule("sched1") is None
    assert storage.list_versions("sched1") == []
    assert storage.delete_schedule("sched1") is False


def test_publish_switches_previous_published_to_draft():
    storage.save_schedule(make_tt("a", version=1, status="published"))
    storage.save_schedule(make_tt("b", version=1))
    published_b = storage.publish_schedule("b")
    assert published_b is not None and published_b.status == "published"
    assert storage.get_schedule("a").status == "draft"
    assert storage.publish_schedule("missing") is None


def test_get_published_schedule_returns_only_published():
    storage.save_schedule(make_tt("draft", version=1, status="draft"))
    assert storage.get_published_schedule() is None
    storage.save_schedule(make_tt("published", version=1, status="published"))
    published = storage.get_published_schedule()
    assert published is not None
    assert published.id == "published"
    assert published.status == "published"


def test_save_schedules_saves_all_rows():
    a = make_tt("a", version=1, name="Alpha")
    b = make_tt("b", version=1, name="Beta")
    saved = storage.save_schedules([a, b])
    assert [t.id for t in saved] == ["a", "b"]
    assert {row["id"] for row in storage.list_schedules()} == {"a", "b"}
    assert storage.save_schedules([]) == []


def test_list_schedules_returns_summaries():
    storage.save_schedule(make_tt("a", version=1, name="Alpha"))
    storage.save_schedule(make_tt("b", version=2, name="Beta"))
    listed = storage.list_schedules()
    assert {row["id"] for row in listed} == {"a", "b"}
    beta = next(r for r in listed if r["id"] == "b")
    assert beta["version"] == 2
    assert beta["metrics"] is None
