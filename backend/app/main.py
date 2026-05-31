"""KramaGrid API entrypoint."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__

app = FastAPI(
    title="KramaGrid API",
    description=(
        "NEP 2020-aligned smart classroom & timetable scheduler. "
        "CP-SAT based conflict-free timetable generation for colleges."
    ),
    version=__version__,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    """Liveness check used by the frontend and smoke tests."""
    return {"status": "ok", "service": "kramagrid", "version": __version__}


@app.get("/")
def root() -> dict:
    return {"name": "KramaGrid", "docs": "/docs", "health": "/api/health"}
