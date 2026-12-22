"""SQLite persistence for generated timetables, versions and publish state.

Every update to an existing timetable first snapshots the previous state
into `schedule_versions`, so any edit can be inspected or rolled back.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import db_path as _db_path
from .models import Timetable

SCHEMA_VERSION = 2
_BUSY_TIMEOUT_MS = 5000
_initialized_paths: set[str] = set()
_init_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_columns(conn: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
    """Add columns introduced after a database was first created."""
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    for name, ddl in columns.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def _initialize(conn: sqlite3.Connection) -> None:
    """Create or migrate the schema once per database path."""
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schedules (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            profile TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft',
            version INTEGER NOT NULL DEFAULT 1,
            score REAL,
            metrics_json TEXT,
            assignments_json TEXT NOT NULL,
            dataset_json TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schedule_versions (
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
            dataset_json TEXT,
            saved_at TEXT NOT NULL,
            UNIQUE(schedule_id, version)
        )
        """
    )
    _ensure_columns(conn, "schedules", {"dataset_json": "TEXT"})
    _ensure_columns(conn, "schedule_versions", {"dataset_json": "TEXT"})
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _connect() -> sqlite3.Connection:
    db_file = Path(_db_path())
    db_file.parent.mkdir(parents=True, exist_ok=True)
    path = str(db_file.resolve())
    if not db_file.exists():
        with _init_lock:
            _initialized_paths.discard(path)
    conn = sqlite3.connect(path, timeout=_BUSY_TIMEOUT_MS / 1000.0)
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}")
    if path not in _initialized_paths:
        with _init_lock:
            if path not in _initialized_paths:
                _initialize(conn)
                _initialized_paths.add(path)
    return conn


@contextmanager
def _db():
    """Yield a connection wrapped in a transaction and always close it."""
    conn = _connect()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _row_to_timetable(row: sqlite3.Row) -> Timetable:
    from .models import Assignment, CollegeDataset, ScheduleMetrics

    metrics = None
    if row["metrics_json"]:
        metrics = ScheduleMetrics.model_validate_json(row["metrics_json"])
    assignments = [Assignment.model_validate(a) for a in json.loads(row["assignments_json"])]
    dataset = None
    if row["dataset_json"]:
        dataset = CollegeDataset.model_validate_json(row["dataset_json"])
    return Timetable(
        id=row["schedule_id"] if "schedule_id" in row.keys() else row["id"],
        name=row["name"],
        profile=row["profile"],
        created_at=row["created_at"],
        assignments=assignments,
        metrics=metrics,
        status=row["status"],
        version=row["version"],
        dataset=dataset,
    )


def _snapshot_current(conn: sqlite3.Connection, schedule_id: str) -> None:
    """Copy the current schedule row into schedule_versions if it exists."""
    row = conn.execute("SELECT * FROM schedules WHERE id = ?", (schedule_id,)).fetchone()
    if row is None:
        return
    exists = conn.execute(
        "SELECT 1 FROM schedule_versions WHERE schedule_id = ? AND version = ?",
        (schedule_id, row["version"]),
    ).fetchone()
    if exists:
        return
    conn.execute(
        """
        INSERT INTO schedule_versions
            (schedule_id, version, name, profile, created_at, status, score,
             metrics_json, assignments_json, dataset_json, saved_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["id"],
            row["version"],
            row["name"],
            row["profile"],
            row["created_at"],
            row["status"],
            row["score"],
            row["metrics_json"],
            row["assignments_json"],
            row["dataset_json"],
            _now(),
        ),
    )


def _save_schedule_row(conn: sqlite3.Connection, tt: Timetable) -> None:
    _snapshot_current(conn, tt.id)
    conn.execute(
        """
        INSERT INTO schedules (id, name, profile, created_at, status, version, score,
                               metrics_json, assignments_json, dataset_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            name = excluded.name,
            profile = excluded.profile,
            created_at = excluded.created_at,
            status = excluded.status,
            version = excluded.version,
            score = excluded.score,
            metrics_json = excluded.metrics_json,
            assignments_json = excluded.assignments_json,
            dataset_json = excluded.dataset_json
        """,
        (
            tt.id,
            tt.name,
            tt.profile,
            tt.created_at,
            tt.status,
            tt.version,
            tt.metrics.score if tt.metrics else None,
            tt.metrics.model_dump_json() if tt.metrics else None,
            json.dumps([a.model_dump() for a in tt.assignments]),
            tt.dataset.model_dump_json() if tt.dataset else None,
        ),
    )


def save_schedule(tt: Timetable) -> Timetable:
    """Insert or update a timetable (upsert by id), snapshotting the old version."""
    with _db() as conn:
        _save_schedule_row(conn, tt)
    return tt


def save_schedules(timetables: list[Timetable]) -> list[Timetable]:
    """Save several timetables in one transaction: all succeed or none do."""
    if not timetables:
        return []
    with _db() as conn:
        for tt in timetables:
            _save_schedule_row(conn, tt)
    return timetables


def get_schedule(schedule_id: str) -> Timetable | None:
    with _db() as conn:
        row = conn.execute("SELECT * FROM schedules WHERE id = ?", (schedule_id,)).fetchone()
    return _row_to_timetable(row) if row else None


def get_published_schedule() -> Timetable | None:
    """Return the currently published timetable, if any."""
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM schedules WHERE status = 'published' "
            "ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    return _row_to_timetable(row) if row else None


def list_schedules() -> list[dict]:
    with _db() as conn:
        rows = conn.execute(
            "SELECT id, name, profile, created_at, status, version, score, metrics_json "
            "FROM schedules ORDER BY created_at DESC"
        ).fetchall()
    out = []
    for row in rows:
        metrics = json.loads(row["metrics_json"]) if row["metrics_json"] else None
        out.append(
            {
                "id": row["id"],
                "name": row["name"],
                "profile": row["profile"],
                "created_at": row["created_at"],
                "status": row["status"],
                "version": row["version"],
                "score": row["score"],
                "metrics": metrics,
            }
        )
    return out


def delete_schedule(schedule_id: str) -> bool:
    with _db() as conn:
        conn.execute("DELETE FROM schedule_versions WHERE schedule_id = ?", (schedule_id,))
        cur = conn.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
        return cur.rowcount > 0


def publish_schedule(schedule_id: str) -> Timetable | None:
    """Mark one timetable as published; any other published one returns to draft."""
    with _db() as conn:
        conn.execute(
            "UPDATE schedules SET status = 'draft' WHERE status = 'published' AND id != ?",
            (schedule_id,),
        )
        cur = conn.execute(
            "UPDATE schedules SET status = 'published' WHERE id = ?", (schedule_id,)
        )
        if cur.rowcount == 0:
            return None
    return get_schedule(schedule_id)


def clear_all() -> None:
    with _db() as conn:
        conn.execute("DELETE FROM schedules")
        conn.execute("DELETE FROM schedule_versions")


# ---------------------------------------------------------------------------
# version history
# ---------------------------------------------------------------------------


def list_versions(schedule_id: str) -> list[dict]:
    """Snapshots of a schedule, newest first (does not include the live row)."""
    with _db() as conn:
        rows = conn.execute(
            "SELECT schedule_id, version, name, profile, created_at, status, score, saved_at "
            "FROM schedule_versions WHERE schedule_id = ? ORDER BY version DESC",
            (schedule_id,),
        ).fetchall()
    return [
        {
            "schedule_id": r["schedule_id"],
            "version": r["version"],
            "name": r["name"],
            "profile": r["profile"],
            "created_at": r["created_at"],
            "status": r["status"],
            "score": r["score"],
            "saved_at": r["saved_at"],
        }
        for r in rows
    ]


def get_version(schedule_id: str, version: int) -> Timetable | None:
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM schedule_versions WHERE schedule_id = ? AND version = ?",
            (schedule_id, version),
        ).fetchone()
    return _row_to_timetable(row) if row else None


def restore_version(schedule_id: str, version: int) -> Timetable | None:
    """Roll a schedule back to an earlier snapshot as a new draft version."""
    with _db() as conn:
        old = conn.execute(
            "SELECT * FROM schedule_versions WHERE schedule_id = ? AND version = ?",
            (schedule_id, version),
        ).fetchone()
        if old is None:
            return None
        current = conn.execute(
            "SELECT * FROM schedules WHERE id = ?", (schedule_id,)
        ).fetchone()
        if current is None:
            return None
        _snapshot_current(conn, schedule_id)
        new_version = current["version"] + 1
        conn.execute(
            """
            UPDATE schedules SET
                name = ?, profile = ?, created_at = ?, status = 'draft', version = ?,
                score = ?, metrics_json = ?, assignments_json = ?, dataset_json = ?
            WHERE id = ?
            """,
            (
                old["name"],
                old["profile"],
                _now(),
                new_version,
                old["score"],
                old["metrics_json"],
                old["assignments_json"],
                old["dataset_json"],
                schedule_id,
            ),
        )
    return get_schedule(schedule_id)
