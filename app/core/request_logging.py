import json
import logging
import re
from contextlib import contextmanager
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from time import perf_counter
from urllib.parse import parse_qsl, urlencode
from uuid import uuid4

from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

PREVIEW_LIMIT = 4096
REQUEST_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
HIDDEN = "[скрыто]"


@contextmanager
def open_http_log(folder: str):
    directory = Path(folder)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y-%m-%d_%H-%M-%S")
    run_id = uuid4().hex[:8]
    handler = RotatingFileHandler(
        directory / f"http-{stamp}-{run_id}.jsonl",
        maxBytes=2 * 1024 * 1024,
        backupCount=4,
        encoding="utf-8",
    )
    logger = logging.Logger("py-todo.http", level=logging.INFO)
    logger.addHandler(handler)
    try:
        yield logger
    finally:
        logger.removeHandler(handler)
        handler.close()


def sensitive(key: str) -> bool:
    normalized = key.casefold().replace("-", "").replace("_", "")
    return any(
        name in normalized
        for name in (
            "password",
            "passwd",
            "secret",
            "token",
            "authorization",
            "cookie",
            "apikey",
            "archivekey",
            "credential",
        )
    )


def redact(data):
    if isinstance(data, dict):
        return {
            key: HIDDEN if sensitive(key) else redact(value)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [redact(item) for item in data]
    return data


def request_url(scope: Scope) -> str:
    path = scope["path"]
    raw = scope.get("query_string", b"")
    if not raw:
        return path
    if len(raw) > PREVIEW_LIMIT:
        return f"{path}?{HIDDEN}"
    try:
        pairs = parse_qsl(
            raw.decode(), keep_blank_values=True, max_num_fields=50
        )
    except (UnicodeError, ValueError):
        return f"{path}?{HIDDEN}"
    safe_pairs = [
        (key, HIDDEN if sensitive(key) else val) for key, val in pairs
    ]
    return f"{path}?{urlencode(safe_pairs)}"


class BodyPreview:
    def __init__(self, content_type: str = ""):
        self.content_type = content_type
        self.bytes = 0
        self.complete = False
        self.buffer = bytearray()

    def capture(self, body: bytes, more: bool, hide: bool):
        self.bytes += len(body)
        self.complete = not more
        if not hide and self.is_json:
            room = PREVIEW_LIMIT - len(self.buffer)
            self.buffer.extend(body[:room])

    @property
    def is_json(self) -> bool:
        mime = self.content_type.split(";", 1)[0].strip().lower()
        return mime == "application/json" or mime.endswith("+json")

    def as_record(self, hide: bool) -> dict:
        if hide:
            body = HIDDEN
        elif not self.bytes:
            body = None
        elif not self.is_json:
            body = "[пропущен тип содержимого]"
        elif not self.complete or self.bytes > PREVIEW_LIMIT:
            body = "[превышен лимит или тело прочитано частично]"
        else:
            try:
                body = redact(json.loads(self.buffer))
            except (UnicodeError, ValueError, RecursionError):
                body = "[некорректный JSON]"
        return {
            "content_type": self.content_type or None,
            "body_bytes": self.bytes,
            "body": body,
        }


class RequestLoggingMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = perf_counter()
        headers = Headers(scope=scope)
        provided = headers.get("x-request-id", "")
        request_id = (
            provided if REQUEST_ID.fullmatch(provided) else str(uuid4())
        )
        scope.setdefault("state", {})["request_id"] = request_id
        hide_body = scope["path"].startswith("/api/v1/auth/")
        incoming = BodyPreview(headers.get("content-type", ""))
        outgoing = BodyPreview()
        status = None
        finished = None
        error_type = None

        async def receive_logged() -> Message:
            message = await receive()
            if message["type"] == "http.request":
                incoming.capture(
                    message.get("body", b""),
                    message.get("more_body", False),
                    hide_body,
                )
            return message

        async def send_logged(message: Message):
            nonlocal status, finished
            kind = message["type"]
            if kind == "http.response.start":
                status = message["status"]
                response_headers = MutableHeaders(scope=message)
                response_headers["X-Request-ID"] = request_id
                outgoing.content_type = response_headers.get(
                    "content-type", ""
                )
            elif kind == "http.response.body":
                outgoing.capture(
                    message.get("body", b""),
                    message.get("more_body", False),
                    hide_body,
                )
            elif kind == "http.response.pathsend":
                outgoing.complete = True
            await send(message)
            if outgoing.complete:
                finished = perf_counter()

        try:
            await self.app(scope, receive_logged, send_logged)
        except Exception as error:
            error_type = type(error).__name__
            if status is not None:
                raise
            response = JSONResponse(
                {"detail": "Внутренняя ошибка сервера"}, status_code=500
            )
            await response(scope, receive_logged, send_logged)
        finally:
            record = {
                "timestamp": datetime.now(UTC).isoformat(),
                "request_id": request_id,
                "method": scope["method"],
                "url": request_url(scope),
                "status_code": status,
                "latency_ms": round(
                    ((finished or perf_counter()) - start) * 1000, 3
                ),
                "request": incoming.as_record(hide_body),
                "response": outgoing.as_record(hide_body),
            }
            if error_type is not None:
                record["error_type"] = error_type
            logger = scope["app"].state.http_log
            logger.info(json.dumps(record, ensure_ascii=False))
