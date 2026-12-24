"""Prune old snapshots and compact the KramaGrid SQLite database.

Usage (from backend/):
    .venv/bin/python scripts/maintain_db.py
    .venv/bin/python scripts/maintain_db.py --keep 50
    .venv/bin/python scripts/maintain_db.py --no-vacuum
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import storage  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--keep",
        type=int,
        default=None,
        help="snapshots to keep per schedule (default: KRAMAGRID_VERSION_RETENTION or 20)",
    )
    parser.add_argument(
        "--no-vacuum",
        action="store_true",
        help="prune/checkpoint only; skip the VACUUM disk compaction",
    )
    args = parser.parse_args()
    report = storage.maintain_storage(keep=args.keep, vacuum=not args.no_vacuum)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
