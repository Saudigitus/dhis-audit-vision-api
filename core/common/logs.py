
import time

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from core.common.debug import debug_log


SENSITIVE_HEADERS = {"authorization", "cookie", "set-cookie", "x-api-key"}


def _sanitize_headers(headers: dict) -> dict:
    return {
        key: ("<redacted>" if key.lower() in SENSITIVE_HEADERS else value)
        for key, value in headers.items()
    }


class LogRequestMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        client = f"{request.client.host}:{request.client.port}" if request.client else "unknown"
        debug_log(
            "REQUEST",
            f"Incoming {request.method} {request.url.path}",
            client=client,
            query=request.url.query or None,
        )
        debug_log("REQUEST", f"Headers: {_sanitize_headers(dict(request.headers))}")

        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000

        status = response.status_code
        level = "ERROR" if status >= 500 else "WARNING" if status >= 400 else "INFO"
        debug_log(
            "REQUEST",
            f"Completed {request.method} {request.url.path} -> {status}",
            level=level,
            elapsed=f"{elapsed_ms:.0f}ms",
            client=client,
        )
        return response
