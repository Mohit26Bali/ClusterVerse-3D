"""Anonymous sessions and request guards. This isolates browsers; it is not authentication."""

import hashlib
import re
import secrets
from collections.abc import Iterable

from fastapi import HTTPException
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response

SESSION_COOKIE = "cv_session"
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
UPLOAD_PATH = "/api/datasets/upload"
JSON_BODY_LIMIT = 1_048_576
# Multipart boundaries and the options field travel alongside the file.
UPLOAD_OVERHEAD = 65_536


def new_token() -> str:
    return secrets.token_urlsafe(32)


def session_id(token: str | None) -> str | None:
    if not token or not TOKEN.fullmatch(token):
        return None
    return hashlib.sha256(token.encode()).hexdigest()


class GuardMiddleware:
    """Rejects cross-origin writes and oversized bodies before anything reads them."""

    def __init__(self, app: ASGIApp, allowed_origins: Iterable[str], max_upload_bytes: int) -> None:
        self.app = app
        self.origins = frozenset(allowed_origins)
        self.max_upload = max_upload_bytes + UPLOAD_OVERHEAD

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        origin = request.headers.get("origin")
        if scope["method"] not in SAFE_METHODS and origin and origin not in self.origins:
            response = error_response(
                request, 403, "ORIGIN_NOT_ALLOWED", "Requests from that origin are not allowed."
            )
            await response(scope, receive, send)
            return

        limit = self.max_upload if scope["path"] == UPLOAD_PATH else JSON_BODY_LIMIT
        declared = request.headers.get("content-length", "")
        too_large = f"The request body exceeds {limit:,} bytes."
        if declared.isdigit() and int(declared) > limit:
            response = error_response(request, 413, "PAYLOAD_TOO_LARGE", too_large)
            await response(scope, receive, send)
            return

        received = 0

        async def counted() -> Message:
            # Also covers chunked requests, which declare no length.
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise HTTPException(413, too_large)
            return message

        async def no_store(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), (b"cache-control", b"no-store")]
            await send(message)

        await self.app(scope, counted, no_store)
