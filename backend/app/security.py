"""Security middleware and guards for the KramaGrid API."""

from __future__ import annotations

import base64
import binascii
import math
import secrets
import threading
import time
from contextlib import contextmanager

from fastapi import Header, HTTPException, Request
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from .config import (
    api_token,
    basic_auth_credentials,
    hsts_enabled,
    max_body_bytes,
    rate_limit_generate_per_minute,
    rate_limit_move_per_minute,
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


# ---------------------------------------------------------------------------
# App-level HTTP Basic Auth (optional, enabled by env config)
# ---------------------------------------------------------------------------


def _valid_basic_auth(header: str | None, user: str, password: str) -> bool:
    if not header:
        return False
    scheme, _, encoded = header.partition(" ")
    if scheme.lower() != "basic" or not encoded:
        return False
    try:
        decoded = base64.b64decode(encoded.strip(), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return False
    supplied_user, sep, supplied_password = decoded.partition(":")
    if not sep:
        return False
    return secrets.compare_digest(supplied_user, user) and secrets.compare_digest(
        supplied_password, password
    )


class BasicAuthMiddleware:
    """Gate the whole app behind HTTP Basic Auth when configured.

    The health endpoint stays public so platform liveness checks work.
    """

    PUBLIC_PATHS = {"/api/health"}

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        creds = basic_auth_credentials()
        path = scope.get("path", "")
        if creds is None or path in self.PUBLIC_PATHS or scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        if _valid_basic_auth(headers.get("authorization"), creds[0], creds[1]):
            await self.app(scope, receive, send)
            return
        response = JSONResponse(
            {"detail": "Authentication required"},
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="KramaGrid", charset="UTF-8"'},
        )
        await response(scope, receive, send)


# ---------------------------------------------------------------------------
# In-memory per-client rate limiting for expensive routes
# ---------------------------------------------------------------------------

_RATE_WINDOW_SECONDS = 60.0
_rate_lock = threading.Lock()
_rate_hits: dict[tuple[str, str], list[float]] = {}


def reset_rate_limits() -> None:
    """Clear in-memory rate-limit state (used by tests and manual resets)."""
    with _rate_lock:
        _rate_hits.clear()


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _enforce_rate_limit(request: Request, bucket: str, limit: int) -> None:
    key = (_client_key(request), bucket)
    now = time.monotonic()
    cutoff = now - _RATE_WINDOW_SECONDS
    with _rate_lock:
        hits = [t for t in _rate_hits.get(key, []) if t > cutoff]
        if len(hits) >= limit:
            retry_after = max(1, int(math.ceil(_RATE_WINDOW_SECONDS - (now - hits[0]))))
            _rate_hits[key] = hits
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded; retry shortly",
                headers={"Retry-After": str(retry_after)},
            )
        hits.append(now)
        _rate_hits[key] = hits
        # Opportunistically prune stale keys so the dict does not grow unbounded.
        if len(_rate_hits) > 1024:
            for stale_key, stamps in list(_rate_hits.items()):
                if not stamps or stamps[-1] <= cutoff:
                    _rate_hits.pop(stale_key, None)


def rate_limit_generate(request: Request) -> None:
    _enforce_rate_limit(request, "generate", rate_limit_generate_per_minute())


def rate_limit_move(request: Request) -> None:
    _enforce_rate_limit(request, "move", rate_limit_move_per_minute())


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
