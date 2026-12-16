"""Load and persist the active college dataset."""

from __future__ import annotations

import json
from pathlib import Path

from .models import CollegeDataset

BACKEND_DIR = Path(__file__).resolve().parent.parent
SEED_PATH = BACKEND_DIR / "data" / "seed_college.json"
DATASET_PATH = BACKEND_DIR / "data" / "dataset.json"


def load_json(path: Path) -> CollegeDataset:
    return CollegeDataset.model_validate(json.loads(path.read_text()))


def save_json(dataset: CollegeDataset, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(dataset.model_dump_json(indent=2) + "\n")
    tmp.replace(path)


def load_seed() -> CollegeDataset:
    return load_json(SEED_PATH)


def load_active() -> CollegeDataset:
    """Return the admin-edited dataset if present, otherwise the seed."""
    if DATASET_PATH.exists():
        return load_json(DATASET_PATH)
    return load_seed()


def save_active(dataset: CollegeDataset) -> None:
    save_json(dataset, DATASET_PATH)


def reset_active() -> CollegeDataset:
    if DATASET_PATH.exists():
        DATASET_PATH.unlink()
    return load_seed()
