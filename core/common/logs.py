import logging
import os
import sys
import time
from datetime import datetime
from logging.handlers import RotatingFileHandler

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from core.config import settings


LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_DIR = "logs"
LOG_FILE = os.path.join(LOG_DIR, "app.log")
SEPARATOR_WIDTH = 30


def setup_logging() -> None:
    """Configure logging based on the DEBUG setting.

    All logs are written to both the console and a rotating file
    (``logs/app.log``) so a run can be reviewed after the fact. uvicorn's own
    loggers (startup, errors and access) are routed through the same handlers
    so API server activity is persisted too. When ``DEBUG`` is true every log
    record (including DEBUG level and full error tracebacks) is emitted;
    otherwise only INFO and above are shown and noisy third-party loggers are
    quieted.
    """
    level = logging.DEBUG if settings.DEBUG else logging.INFO

    os.makedirs(LOG_DIR, exist_ok=True)

    formatter = logging.Formatter(LOG_FORMAT)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        LOG_FILE, maxBytes=5_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    handlers = [stream_handler, file_handler]

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers = list(handlers)

    # Route uvicorn's own loggers through the same handlers so server startup
    # and errors are persisted to the file as well. Per-request access logging
    # is handled by LogRequestMiddleware, so uvicorn.access is silenced to
    # avoid duplicate entries.
    for name in ("uvicorn", "uvicorn.error"):
        uv = logging.getLogger(name)
        uv.handlers = list(handlers)
        uv.propagate = False
        uv.setLevel(level)

    uv_access = logging.getLogger("uvicorn.access")
    uv_access.handlers = []
    uv_access.propagate = False

    if not settings.DEBUG:
        for noisy in ("urllib3", "requests"):
            logging.getLogger(noisy).setLevel(logging.WARNING)

    # Mark the start of a new session so runs are easy to tell apart.
    log_separator("SESSION START")


def get_logger(name: str) -> logging.Logger:
    """Return a module-level logger."""
    return logging.getLogger(name)


def log_separator(label: str = "") -> None:
    """Write a dated banner to every log handler to separate log sections.

    The banner is written straight to each handler's stream so it appears
    without the usual ``timestamp - name - level`` prefix, e.g.::

        ------------------------------ 2026-07-06 16:52:12 | AUDIT RUN ------------------------------
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    suffix = f" | {label}" if label else ""
    banner = f"\n{'-' * SEPARATOR_WIDTH} {timestamp}{suffix} {'-' * SEPARATOR_WIDTH}\n"

    handlers = logging.getLogger().handlers or [logging.StreamHandler(sys.stdout)]
    for handler in handlers:
        stream = getattr(handler, "stream", None)
        if stream is None:
            continue
        handler.acquire()
        try:
            stream.write(banner)
            handler.flush()
        finally:
            handler.release()


def log_exception(logger: logging.Logger, message: str) -> None:
    """Log an error, attaching the full traceback only when DEBUG is on."""
    logger.error(message, exc_info=settings.DEBUG)


class LogRequestMiddleware(BaseHTTPMiddleware):
    """Log every API request.

    An INFO access line (method, path, status, duration) is emitted for every
    request so all actions are recorded. Full headers and body are logged at
    DEBUG level only.
    """

    async def dispatch(self, request: Request, call_next):
        logger = logging.getLogger("request")

        # Verbose request details only in debug mode.
        if settings.DEBUG:
            body = await request.body()
            logger.debug("Incoming request: %s %s", request.method, request.url)
            logger.debug("Headers: %s", dict(request.headers))
            logger.debug("Body: %s", body.decode("utf-8", errors="replace"))
            # Recreate the request stream so downstream handlers can read it.
            request._receive = lambda: {"type": "http.request", "body": body, "more_body": False}

        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = (time.perf_counter() - start) * 1000
            log_exception(
                logger,
                f"{request.method} {request.url.path} failed after {duration_ms:.1f} ms",
            )
            raise

        duration_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "%s %s -> %s (%.1f ms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response
