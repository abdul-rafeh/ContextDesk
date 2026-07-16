from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from app.core.config import Settings
from app.core.metrics import metrics_registry
from app.core.request_context import prepare_request_id, reset_request_id, set_request_id


async def request_context_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    settings: Settings = request.app.state.settings
    request_id = prepare_request_id(
        request.headers.get(settings.request_id_header),
        max_length=settings.max_request_id_length,
    )
    token = set_request_id(request_id)
    request.state.request_id = request_id
    started = time.perf_counter()
    try:
        response = await call_next(request)
    finally:
        reset_request_id(token)
    duration_ms = int((time.perf_counter() - started) * 1000)
    response.headers[settings.request_id_header] = request_id
    response.headers["X-Response-Time-Ms"] = str(duration_ms)
    metrics_registry.increment(
        "http_requests",
        method=request.method,
        status_class=f"{response.status_code // 100}xx",
    )
    return response


async def security_headers_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("X-Frame-Options", "DENY")
    if request.app.state.settings.app_env.lower() == "production":
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response
