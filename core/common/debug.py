"""Centralised debug logging for the DHIS2 Audit Vision API.

Toggled by the ``DEBUG`` environment variable (``DEBUG=true``). When enabled,
every action emits an aligned, timestamped, colourised (console only) entry to
both stdout and ``logs/debug.log`` so operators can trace exactly what the API
did and when. When ``DEBUG`` is false every call is a cheap no-op, so these
helpers can be sprinkled freely across the codebase without adding noise in
production.

Typical usage::

    from core.common.debug import debug_log

    debug_log("AUDIT", "Running the audit process...")
    debug_log("HTTP RESPONSE", f"GET {url} -> 200 OK", elapsed="120ms", size="4.2KB")
    debug_log("AUDIT", f"Failed to save chunk {index}", level="ERROR", exc=error)

Output::

    2026-07-07 14:30:00.123 | INFO     | AUDIT              | Running the audit process...  (audit.py:23)
    2026-07-07 14:30:00.245 | INFO     | HTTP RESPONSE      | GET https://... -> 200 OK  [elapsed=120ms size=4.2KB]  (utils.py:21)

Every entry carries the timestamp (with milliseconds), severity, action tag,
the exact source location that emitted it, optional ``key=value`` context, and
- when ``exc`` is passed - the full traceback, indented under the entry.
"""

import logging
import os
import platform
import sys
import traceback
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from core.config import settings

LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)
DEBUG_LOG_FILE = LOG_DIR / "debug.log"

_TIMESTAMP_WIDTH = 23  # "2026-07-07 14:30:00.123"
_LEVEL_WIDTH = 8
_ACTION_WIDTH = 18

_RESET = "\x1b[0m"
_DIM = "\x1b[2m"
_CYAN = "\x1b[36m"
_LEVEL_COLORS = {
    "DEBUG": "\x1b[2;37m",
    "INFO": "\x1b[32m",
    "WARNING": "\x1b[33m",
    "ERROR": "\x1b[31m",
    "CRITICAL": "\x1b[1;31m",
}
# Colour the message body too for levels that must stand out when scanning.
_MESSAGE_COLORS = {
    "WARNING": "\x1b[33m",
    "ERROR": "\x1b[31m",
    "CRITICAL": "\x1b[1;31m",
}


def _enable_windows_ansi(stream) -> bool:
    """Turn on VT escape-code processing for the Windows console."""
    try:
        import ctypes
        import msvcrt

        handle = msvcrt.get_osfhandle(stream.fileno())
        kernel32 = ctypes.windll.kernel32
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        return bool(kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING))
    except Exception:
        return False


def _stream_supports_color(stream) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    if not hasattr(stream, "isatty") or not stream.isatty():
        return False
    if os.name == "nt":
        return _enable_windows_ansi(stream)
    return True


class _EntryFormatter(logging.Formatter):
    """Render one aligned, columnised entry, optionally with ANSI colours.

    The file handler uses a plain (colourless) instance so ``debug.log`` stays
    free of escape codes; the console handler gets a coloured one when the
    stream is an ANSI-capable TTY.
    """

    def __init__(self, colored: bool) -> None:
        super().__init__()
        self._colored = colored

    def _paint(self, text: str, color: str | None) -> str:
        if not self._colored or not color:
            return text
        return f"{color}{text}{_RESET}"

    def format(self, record: logging.LogRecord) -> str:
        if getattr(record, "raw", False):
            return self._paint(record.getMessage(), _CYAN)

        level = getattr(record, "level_label", "INFO")
        action = getattr(record, "action", "-")
        caller = getattr(record, "caller", "")
        context = getattr(record, "context", "")

        timestamp = (
            datetime.fromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S")
            + f".{int(record.msecs):03d}"
        )
        sep = self._paint(" | ", _DIM)
        prefix = (
            self._paint(timestamp, _DIM)
            + sep
            + self._paint(f"{level:<{_LEVEL_WIDTH}}", _LEVEL_COLORS.get(level))
            + sep
            + self._paint(f"{action:<{_ACTION_WIDTH}}", _CYAN)
            + sep
        )
        continuation = self._paint(
            f"{'':<{_TIMESTAMP_WIDTH}} | {'':<{_LEVEL_WIDTH}} | {'':<{_ACTION_WIDTH}} | ", _DIM
        )

        message_color = _MESSAGE_COLORS.get(level)
        lines = record.getMessage().splitlines() or [""]

        first = self._paint(lines[0], message_color)
        if context:
            first += "  " + self._paint(f"[{context}]", _DIM)
        if caller:
            first += "  " + self._paint(f"({caller})", _DIM)

        output = [prefix + first]
        output.extend(continuation + self._paint(line, message_color) for line in lines[1:])
        return "\n".join(output)


def _build_logger() -> logging.Logger:
    """Create the dedicated debug logger with file + console handlers."""
    logger = logging.getLogger("dhis_audit_vision.debug")
    if not logger.handlers:
        file_handler = RotatingFileHandler(
            DEBUG_LOG_FILE,
            maxBytes=settings.LOG_ROTATION_MAX_BYTES,
            backupCount=settings.LOG_ROTATION_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setFormatter(_EntryFormatter(colored=False))

        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(
            _EntryFormatter(colored=_stream_supports_color(stream_handler.stream))
        )

        logger.addHandler(file_handler)
        logger.addHandler(stream_handler)
        logger.setLevel(logging.DEBUG)
        logger.propagate = False
    return logger


_logger = _build_logger()
_banner_emitted = False


def is_debug_enabled() -> bool:
    """Return True when verbose debug logging is switched on."""
    return bool(settings.DEBUG)


def _emit_banner() -> None:
    """Log a one-time session header so runs are easy to tell apart."""
    global _banner_emitted
    if _banner_emitted:
        return
    _banner_emitted = True

    rule = "=" * 100
    rotation_mb = settings.LOG_ROTATION_MAX_BYTES / 1_048_576
    lines = [
        rule,
        " DHIS2 AUDIT VISION API - debug logging enabled",
        f"   started     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"   environment : {settings.ENVIRONMENT}",
        f"   python      : {platform.python_version()} on {platform.system()} (pid {os.getpid()})",
        f"   log file    : {DEBUG_LOG_FILE} (rotates at {rotation_mb:.1f} MB, "
        f"keeps {settings.LOG_ROTATION_BACKUP_COUNT} backup(s))",
        rule,
    ]
    _logger.debug("\n".join(lines), extra={"raw": True})


def _caller_info() -> str:
    """Return ``file.py:line`` for the code that called ``debug_log``."""
    try:
        frame = sys._getframe(2)
        return f"{Path(frame.f_code.co_filename).name}:{frame.f_lineno}"
    except Exception:
        return ""


def debug_log(
    action: str,
    message: str = "",
    *,
    level: str = "INFO",
    exc: BaseException | None = None,
    **context,
) -> None:
    """Emit one aligned, timestamped log entry for a single action.

    No-op unless ``DEBUG`` is enabled. Each entry is a single scannable line
    (multi-line messages and tracebacks stay aligned under it)::

        2026-07-07 14:30:00.123 | INFO     | AUDIT              | Running the audit process...  (audit.py:23)

    Args:
        action: Short label for the action taking place (e.g. ``"AUDIT"``).
        message: Human readable detail about what happened.
        level: Severity label shown next to the message (INFO/WARNING/ERROR).
        exc: Optional exception whose full traceback is appended, aligned
            under the entry - pass it on ``level="ERROR"`` logs.
        **context: Extra ``key=value`` details appended to the entry, e.g.
            ``debug_log("HTTP RESPONSE", "...", elapsed="120ms", size="4.2KB")``.
    """
    if not is_debug_enabled():
        return

    _emit_banner()

    text = str(message)
    if exc is not None:
        trace = "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)
        ).rstrip()
        text = f"{text}\n{trace}" if text else trace

    context_text = " ".join(f"{key}={value}" for key, value in context.items() if value is not None)

    _logger.debug(
        text,
        extra={
            "action": action,
            "level_label": level.upper(),
            "caller": _caller_info(),
            "context": context_text,
        },
    )
