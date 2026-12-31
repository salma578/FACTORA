"""Small local security and resource-protection middleware helpers."""

from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from flask import g, request

from backend.errors import APIError


EXPENSIVE_PREFIXES = (
    "/api/verify",
    "/api/predict",
    "/api/predict/compare",
    "/api/explain",
    "/api/analyze",
    "/api/reports",
    "/api/news/search",
)


class InMemoryRateLimiter:
    def __init__(self, general_limit=120, expensive_limit=20, window_seconds=60):
        self.general_limit = general_limit
        self.expensive_limit = expensive_limit
        self.window_seconds = window_seconds
        self._events = defaultdict(deque)
        self._lock = Lock()

    def check(self) -> None:
        if request.endpoint and request.endpoint.endswith(("health", "liveness")):
            return
        key = (request.remote_addr or "local", request.path)
        now = monotonic()
        with self._lock:
            events = self._events[key]
            while events and now - events[0] >= self.window_seconds:
                events.popleft()
            auth_limits = {
                "/api/auth/login": 8,
                "/api/auth/register": 10,
                "/api/auth/forgot-password": 5,
                "/api/auth/reset-password": 5,
            }
            limit = auth_limits.get(
                request.path,
                self.expensive_limit
                if request.path.startswith(EXPENSIVE_PREFIXES)
                else self.general_limit,
            )
            if len(events) >= limit:
                raise APIError(
                    429,
                    "rate_limit_exceeded",
                    "Too many requests. Please wait before trying again.",
                    {"retry_after_seconds": self.window_seconds},
                )
            events.append(now)
            if len(self._events) > 500:
                oldest = next(iter(self._events))
                self._events.pop(oldest, None)


def register_security_middleware(app, limiter=None) -> None:
    limiter = limiter or InMemoryRateLimiter()
    app.extensions["factora_rate_limiter"] = limiter

    @app.before_request
    def apply_resource_limits():
        g.request_started_monotonic = monotonic()
        limiter.check()

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        connect_sources = " ".join(
            ["'self'", *app.config.get("CORS_ORIGINS", [])]
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; "
            f"frame-src 'self' blob:; connect-src {connect_sources}",
        )
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        app.logger.info(
            "request method=%s endpoint=%s status=%s",
            request.method,
            request.endpoint or "unknown",
            response.status_code,
        )
        return response
