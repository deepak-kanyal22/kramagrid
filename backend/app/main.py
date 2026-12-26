"""KramaGrid API entrypoint."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .api import router as api_router
from .config import cors_origins, docs_disabled
from .security import (
    BasicAuthMiddleware,
    BodySizeLimitMiddleware,
    SecurityHeadersMiddleware,
)


def _spa_fallback_allowed(path: str) -> bool:
    """Only extensionless client-side routes may fall back to index.html.

    API routes and static asset paths must return a real 404 instead of the
    SPA shell, otherwise broken requests silently look like successful HTML.
    """
    normalized = path.strip("/")
    if not normalized:
        return False
    if normalized == "api" or normalized.startswith("api/"):
        return False
    if normalized == "assets" or normalized.startswith("assets/"):
        return False
    if normalized in {"docs", "redoc", "openapi.json"}:
        return False
    return "." not in normalized.rsplit("/", 1)[-1]


class _SPAStaticFiles(StaticFiles):
    """Serve index.html for client-side routes (React Router)."""

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404 and _spa_fallback_allowed(path):
                return await super().get_response("index.html", scope)
            raise


def create_app() -> FastAPI:
    """Build the application with environment-specific guard configuration."""
    docs_off = docs_disabled()
    app = FastAPI(
        title="KramaGrid API",
        description=(
            "NEP 2020-aligned smart classroom & timetable scheduler. "
            "CP-SAT based conflict-free timetable generation for colleges."
        ),
        version=__version__,
        docs_url=None if docs_off else "/docs",
        redoc_url=None if docs_off else "/redoc",
        openapi_url=None if docs_off else "/openapi.json",
    )

    # Request path order (outer to inner): security headers -> Basic Auth ->
    # CORS -> body limit.
    app.add_middleware(BodySizeLimitMiddleware)
    origins = cors_origins()
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Content-Type", "X-API-Key"],
        )
    app.add_middleware(BasicAuthMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    @app.get("/api/health")
    def health() -> dict:
        """Liveness check used by the frontend and smoke tests."""
        return {"status": "ok", "service": "kramagrid", "version": __version__}

    app.include_router(api_router)

    @app.get("/api")
    def api_root() -> dict:
        root = {"name": "KramaGrid", "health": "/api/health"}
        if not docs_off:
            root["docs"] = "/docs"
        return root

    # Serve the built frontend when available (production build via `npm run build`)
    _FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    if _FRONTEND_DIST.exists():
        app.mount(
            "/",
            _SPAStaticFiles(directory=str(_FRONTEND_DIST), html=True),
            name="frontend",
        )

    return app


app = create_app()
