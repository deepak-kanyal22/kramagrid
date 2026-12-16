"""Security middleware and guards for the KramaGrid API."""

from __future__ import annotations

import secrets
import threading
from contextlib import contextmanager

from fastapi import Header, HTTPException
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from .config import (
    api_token,
    hsts_enabled,
    max_body_bytes,
    solver_concurrency,
)

CSP_POLICY = (
    "default-src 'self'; "
    "img-src 'self' data:; "
    "style-src 'self' 'unsafe-inline'; "
    "script-src 'self'; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)

# FastAPI's built-in Swagger UI / ReDoc pages load assets from jsDelivr.
DOCS_PATHS = {"/docs", "/redoc"}
DOCS_CSP_POLICY = (
    "default-src 'self' https://cdn.jsdelivr.net; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "img-src 'self' data: https://cdn.jsdelivr.net; "
    "font-src 'self' https://cdn.jsdelivr.net; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


def require_admin_token(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    """Require an operator token on mutating routes when KRAMAGRID_API_TOKEN is set."""
    expected = api_token()
    if expected is None:
        return
    supplied = x_api_key or ""
    if not supplied or not secrets.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API token",
            headers={"WWW-Authenticate": "ApiKey"},
        )


class SecurityHeadersMiddleware:
    """Attach baseline browser security headers to every HTTP response."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")
                headers.setdefault("Referrer-Policy", "no-referrer")
                headers.setdefault(
                    "Permissions-Policy",
                    "camera=(), microphone=(), geolocation=()",
                )
                path = scope.get("path", "")
                headers.setdefault(
                    "Content-Security-Policy",
                    DOCS_CSP_POLICY if path in DOCS_PATHS else CSP_POLICY,
                )
                if hsts_enabled():
                    headers.setdefault(
                        "Strict-Transport-Security",
                        "max-age=31536000; includeSubDomains",
                    )
            await send(message)

        await self.app(scope, receive, send_wrapper)


class BodySizeLimitMiddleware:
    """Reject oversized request bodies before JSON parsing or solver work."""

    _BODY_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    def __init__(self, app):
        self.app = app

    async def _reject(self, scope, receive, send, limit: int) -> None:
        response = JSONResponse(
            {"detail": f"Request body exceeds the {limit} byte limit"},
            status_code=413,
        )
        await response(scope, receive, send)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = max_body_bytes()
        headers = Headers(scope=scope)
        content_length = headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > limit:
                    await self._reject(scope, receive, send, limit)
                    return
            except ValueError:
                pass

        method = scope.get("method", "GET")
        if method not in self._BODY_METHODS:
            await self.app(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            chunk = message.get("body", b"")
            body.extend(chunk)
            if len(body) > limit:
                await self._reject(scope, receive, send, limit)
                return
            if not message.get("more_body", False):
                break

        delivered = False

        async def replay_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send)


class SolverBusyError(Exception):
    """Raised when no solver concurrency slot is available."""


_solver_semaphores: dict[int, threading.Semaphore] = {}


@contextmanager
def solver_slot():
    """Bound concurrent CP-SAT runs to avoid saturating the service."""
    limit = solver_concurrency()
    semaphore = _solver_semaphores.setdefault(limit, threading.Semaphore(limit))
    if not semaphore.acquire(blocking=False):
        raise SolverBusyError("All solver slots are busy")
    try:
        yield
    finally:
        semaphore.release()
