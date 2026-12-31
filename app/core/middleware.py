"""Correlate requests, record safe timings, and cap streamed HTTP request bodies."""

import logging
import re
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from app.core.errors import Problem

LOG = logging.getLogger("bayan.http")
SAFE_REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
MULTIPART_OVERHEAD = 64 * 1024
JSON_BODY_LIMIT = 4 * 1024 * 1024
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
}


class RequestMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = monotonic()
        headers = Headers(scope=scope)
        incoming = headers.get("x-request-id", "")
        request_id = incoming if SAFE_REQUEST_ID.fullmatch(incoming) else uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        status = 500

        async def send_with_id(message):
            nonlocal status
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                response_headers["X-Request-ID"] = request_id
                for name, value in SECURITY_HEADERS.items():
                    response_headers.setdefault(name, value)
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            route = scope.get("route")
            LOG.info(
                "http.request",
                extra={
                    "fields": {
                        "request_id": request_id,
                        "method": scope["method"],
                        "route": route.path if route else None,
                        "status": status,
                        "latency_ms": int((monotonic() - started) * 1000),
                    }
                },
            )


class BodyLimitMiddleware:
    def __init__(self, app, *, upload_max_mb: int):
        self.app = app
        self.upload_max_mb = upload_max_mb

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        multipart = headers.get("content-type", "").lower().startswith("multipart/form-data")
        limit = (
            self.upload_max_mb * 1024 * 1024 + MULTIPART_OVERHEAD if multipart else JSON_BODY_LIMIT
        )
        detail = {"max_mb": self.upload_max_mb} if multipart else None
        size = headers.get("content-length", "")
        if size.isascii() and size.isdecimal() and (len(size) > 12 or int(size) > limit):
            problem = Problem("FILE_TOO_LARGE", [detail] if detail else None)
            response = JSONResponse(
                problem.envelope(scope["state"]["request_id"]),
                status_code=problem.status,
            )
            await response(scope, receive, send)
            return
        seen = 0

        async def bounded_receive():
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > limit:
                raise HTTPException(status_code=413, detail=detail)
            return message

        await self.app(scope, bounded_receive, send)
