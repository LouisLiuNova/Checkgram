"""Security response headers and CSRF/Origin protection helpers."""

from __future__ import annotations

import hmac
from collections.abc import Awaitable, Callable
from urllib.parse import urlparse

from fastapi import HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from .auth import CSRF_HEADER_NAME

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "worker-src 'self'; "
    "manifest-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'"
)
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
NO_CACHE_PATHS = frozenset({"/sw.js", "/manifest.webmanifest", "/registerSW.js"})


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach hardened security headers and PWA cache rules to HTTP responses."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        path = request.url.path
        if path in NO_CACHE_PATHS or path.startswith("/workbox-"):
            response.headers["Cache-Control"] = "no-cache"
        elif path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response


def _origin_tuple(url: str) -> tuple[str, str] | None:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return None
    return parsed.scheme.lower(), parsed.netloc.lower()


def verify_csrf_and_origin(
    request: Request,
    expected_csrf_token: str,
    *,
    public_url: str = "",
) -> None:
    """Enforce CSRF token and Origin checks on authenticated state-changing requests."""
    if request.method.upper() not in UNSAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin and public_url:
        req_origin = _origin_tuple(origin)
        allowed_origin = _origin_tuple(public_url)
        if req_origin is None or allowed_origin is None or req_origin != allowed_origin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="请求来源校验未通过",
            )
    provided = request.headers.get(CSRF_HEADER_NAME, "")
    if not provided or not hmac.compare_digest(expected_csrf_token, provided):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF 令牌无效或缺失",
        )
