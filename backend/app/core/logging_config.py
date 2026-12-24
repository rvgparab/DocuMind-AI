"""Structured application logging, request correlation, and sensitive-data redaction."""

from contextvars import ContextVar
import logging
import re
import time
import uuid

from starlette.datastructures import MutableHeaders

_REQUEST_ID_CTX: ContextVar[str] = ContextVar("documind_request_id", default="-")
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

_COOKIE_PAIR_RE = re.compile(
    r"\b(documind_session|documind_csrf|session_token|csrf_token)\s*=\s*([^\s;,&\"']+)",
    re.IGNORECASE,
)
_HEADER_SECRET_RE = re.compile(
    r"\b(authorization|x-csrf-token|cookie|set-cookie)\s*[:=]\s*(?:bearer\s+)?([^\r\n,;\"']+)",
    re.IGNORECASE,
)
_JSON_SENSITIVE_RE = re.compile(
    r'("(?:password|plain_password|password_hash|session_token|csrf_token|question|quoted_text|chunk_text|extracted_text|content)"\s*:\s*")([^"]*)(")',
    re.IGNORECASE,
)
_KV_SENSITIVE_RE = re.compile(
    r"\b(password|plain_password|password_hash|session_token|csrf_token|question|quoted_text|chunk_text)\s*=\s*([^\s,;]+)",
    re.IGNORECASE,
)


def get_current_request_id() -> str:
    """Return the active request correlation ID for the current context."""
    return _REQUEST_ID_CTX.get()


def redact_sensitive_text(message: str) -> str:
    """Mask passwords, cookies, CSRF/auth tokens, and private prompt/document fields."""
    if not message:
        return message
    sanitized = _COOKIE_PAIR_RE.sub(r"\1=[REDACTED]", message)
    sanitized = _HEADER_SECRET_RE.sub(r"\1=[REDACTED]", sanitized)
    sanitized = _JSON_SENSITIVE_RE.sub(r"\1[REDACTED]\3", sanitized)
    sanitized = _KV_SENSITIVE_RE.sub(r"\1=[REDACTED]", sanitized)
    return sanitized


class SensitiveDataFilter(logging.Filter):
    """Logging filter that injects request_id and scrubs secrets/PII from formatted messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_current_request_id()
        rendered = record.getMessage()
        scrubbed = redact_sensitive_text(rendered)
        if scrubbed != rendered:
            record.msg = scrubbed
            record.args = ()
        return True


def configure_logging(level_name: str = "INFO") -> None:
    """Configure structured, redacted backend logging cleanly without duplicate handlers."""
    numeric_level = getattr(logging, (level_name or "INFO").strip().upper(), logging.INFO)
    formatter = logging.Formatter(
        fmt="%(asctime)s level=%(levelname)s logger=%(name)s req=%(request_id)s msg=%(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )
    redaction_filter = SensitiveDataFilter()

    app_logger = logging.getLogger("app")
    app_logger.setLevel(numeric_level)
    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(formatter)
        app_logger.addHandler(handler)
    for handler in app_logger.handlers:
        handler.setFormatter(formatter)
        if not any(isinstance(flt, SensitiveDataFilter) for flt in handler.filters):
            handler.addFilter(redaction_filter)
    app_logger.propagate = False


class RequestLoggingMiddleware:
    """Pure ASGI middleware logging HTTP method, path, status, duration, and X-Request-ID."""

    def __init__(self, app) -> None:
        self.app = app
        self._logger = logging.getLogger("app.http")

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        raw_headers = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in scope.get("headers", [])
        }
        incoming_id = raw_headers.get("x-request-id", "").strip()
        request_id = (
            incoming_id
            if _SAFE_REQUEST_ID_RE.match(incoming_id)
            else uuid.uuid4().hex
        )

        token = _REQUEST_ID_CTX.set(request_id)
        start_time = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 500))
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            duration_ms = (time.perf_counter() - start_time) * 1000.0
            method = scope.get("method", "UNKNOWN")
            # Log path only — never log query parameters, headers, or request bodies.
            path = scope.get("path", "")
            log_level = logging.WARNING if status_code >= 400 else logging.INFO
            uvicorn_level = logging.getLogger("uvicorn.error").level
            if not (uvicorn_level and log_level < uvicorn_level):
                self._logger.log(
                    log_level,
                    "method=%s path=%s status=%d duration_ms=%.2f",
                    method,
                    path,
                    status_code,
                    duration_ms,
                )
            _REQUEST_ID_CTX.reset(token)
