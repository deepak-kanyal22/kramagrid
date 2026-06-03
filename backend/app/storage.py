"""SQLite persistence for generated timetables, versions and publish state."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from .models import Timetable

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "schedules.db"


def _db_path() -> str:
    return os.environ.get("KRAMAGRID_DB", str(DEFAULT_DB_PATH))


def _connect() -> sqlite3.Connection:
    path = _db_path()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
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
            assignments_json TEXT NOT NULL
        )
        """
    )
    return conn


def _row_to_timetable(row: sqlite3.Row) -> Timetable:
    from .models import Assignment, ScheduleMetrics

    metrics = None
    if row["metrics_json"]:
        metrics = ScheduleMetrics.model_validate_json(row["metrics_json"])
    assignments = [Assignment.model_validate(a) for a in json.loads(row["assignments_json"])]
    return Timetable(
        id=row["id"],
        name=row["name"],
        profile=row["profile"],
        created_at=row["created_at"],
        assignments=assignments,
        metrics=metrics,
        status=row["status"],
        version=row["version"],
    )


def save_schedule(tt: Timetable) -> Timetable:
    """Insert or update a timetable (upsert by id)."""
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO schedules (id, name, profile, created_at, status, version, score,
                                   metrics_json, assignments_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                profile = excluded.profile,
                created_at = excluded.created_at,
                status = excluded.status,
                version = excluded.version,
                score = excluded.score,
                metrics_json = excluded.metrics_json,
                assignments_json = excluded.assignments_json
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
            ),
        )
    return tt


def get_schedule(schedule_id: str) -> Timetable | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM schedules WHERE id = ?", (schedule_id,)).fetchone()
    return _row_to_timetable(row) if row else None


def list_schedules() -> list[dict]:
    with _connect() as conn:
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
    with _connect() as conn:
        cur = conn.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
        return cur.rowcount > 0


def publish_schedule(schedule_id: str) -> Timetable | None:
    """Mark one timetable as published; any other published one returns to draft."""
    with _connect() as conn:
        cur = conn.execute(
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
    with _connect() as conn:
        conn.execute("DELETE FROM schedules")
