"""Production hardening that does not belong to any one endpoint: request size limit, rate limit, log redaction,
structured logs and the production-mode checks. Everything here is pure or ASGI-level and tested offline."""
import contextvars
import json
import logging
import re
import threading
import time
import uuid
from collections import deque

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# ------------------------------------------------------------------ request id
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
_SAFE_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{8,64}")


class RequestIdMiddleware:
    """Give every request an id, expose it as X-Request-ID and make it available to log lines.
    An id sent by the caller is reused only if it is a short run of safe characters: anything else (newlines, JSON,
    ANSI codes) could forge log lines, so it is replaced by a fresh UUID."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        supplied = dict(scope["headers"]).get(b"x-request-id", b"").decode("latin-1")
        rid = supplied if _SAFE_REQUEST_ID.fullmatch(supplied) else str(uuid.uuid4())
        token = request_id_var.set(rid)

        async def send_with_id(msg: Message) -> None:
            if msg["type"] == "http.response.start":
                msg = {**msg, "headers": [*msg.get("headers", []), (b"x-request-id", rid.encode())]}
            await send(msg)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            request_id_var.reset(token)


# ------------------------------------------------------------------ request body limit
class BodyLimitMiddleware:
    """Reject a request whose body is larger than `max_bytes`, both when Content-Length says so and when a chunked or lying
    client sends more than it announced. Applied before any parsing, so a huge body never reaches Pydantic."""

    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        declared = dict(scope["headers"]).get(b"content-length")
        too_big = JSONResponse({"detail": f"the request body is larger than {self.max_bytes // 1024} KB"}, status_code=413)
        if declared is not None:
            try:
                if int(declared) > self.max_bytes:
                    return await too_big(scope, receive, send)
            except ValueError:
                return await JSONResponse({"detail": "bad Content-Length"}, status_code=400)(scope, receive, send)
        seen = 0
        sent_response = False

        async def limited_receive() -> Message:
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > self.max_bytes:
                    raise _TooBig()
            return msg

        async def guarded_send(msg: Message) -> None:
            nonlocal sent_response
            sent_response = True
            await send(msg)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except _TooBig:
            if not sent_response:
                await too_big(scope, receive, send)


class _TooBig(Exception):
    pass


# ------------------------------------------------------------------ rate limit
class RateLimiter:
    """Sliding-window limiter, per key, in process memory. Correct for one API process (our deployment); with several
    processes the effective limit is multiplied by their number - move it to Redis before scaling out."""

    def __init__(self, limit: int, window_s: float = 60.0, clock=time.monotonic, max_keys: int = 10_000):
        self.limit, self.window, self.clock, self.max_keys = limit, window_s, clock, max_keys
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        if self.limit <= 0:
            return True
        now = self.clock()
        with self._lock:
            if len(self._hits) >= self.max_keys and key not in self._hits:
                self._hits = {k: v for k, v in self._hits.items() if v and now - v[-1] < self.window}   # bound memory
                if len(self._hits) >= self.max_keys:
                    return False
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True


# ------------------------------------------------------------------ logging
_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),                       # Google API keys
    re.compile(r"gh[pousr]_[0-9A-Za-z]{20,}"), re.compile(r"github_pat_[0-9A-Za-z_]{20,}"),
    re.compile(r"(?i)bearer\s+[0-9A-Za-z._\-]{12,}"),
    re.compile(r"(?i)(x-api-key|api[_-]?key|authorization|password|secret|token)(\"?\s*[:=]\s*\"?)[^\s\",;]{6,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
]


def redact(text: str, secrets: tuple[str, ...] = ()) -> str:
    for s in secrets:
        if len(s) >= 6:
            text = text.replace(s, "[redacted]")
    for p in _PATTERNS:
        text = p.sub(lambda m: (m.group(1) + m.group(2) + "[redacted]") if m.lastindex and m.lastindex >= 2 else "[redacted]", text)
    return text


class RedactingFilter(logging.Filter):
    def __init__(self, secrets: tuple[str, ...] = ()):
        super().__init__()
        self.secrets = secrets

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage(), self.secrets)
        record.args = None
        if record.exc_info and record.exc_info[1] is not None:
            record.exc_text = redact(logging.Formatter().formatException(record.exc_info), self.secrets)
            record.exc_info = None
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        d = {"time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"), "level": record.levelname, "logger": record.name,
             "message": record.getMessage(), "request_id": request_id_var.get()}
        if record.exc_text:
            d["exception"] = record.exc_text
        return json.dumps(d, ensure_ascii=False)


def configure_logging(secrets: tuple[str, ...] = (), json_logs: bool = True, level: int = logging.INFO) -> None:
    root = logging.getLogger()
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter() if json_logs else logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    handler.addFilter(RedactingFilter(secrets))
    root.handlers[:] = [handler]
    root.setLevel(level)
    logging.getLogger("httpx").setLevel(logging.WARNING)           # request URLs of upstream calls stay out of the logs


# ------------------------------------------------------------------ production checks
def production_problems(environment: str, api_key: str, gemini_key: str, webhook_secret: str, allowed_repos: str,
                        auto_create_tables: bool) -> list[str]:
    """Reasons the service must refuse to start in production. Empty list = fine."""
    if environment != "production":
        return []
    out = []
    if not api_key:
        out.append("SERVICE_API_KEY must be set in production")
    if not gemini_key:
        out.append("GEMINI_API_KEY must be set in production")
    if allowed_repos and not webhook_secret:
        out.append("GITHUB_WEBHOOK_SECRET must be set when GITHUB_ALLOWED_REPOS is set")
    if auto_create_tables:
        out.append("AUTO_CREATE_TABLES must be false in production (run `alembic upgrade head`)")
    return out
