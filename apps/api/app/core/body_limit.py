"""Bound selected POST bodies before FastAPI parses them."""

from fastapi import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, *, limits: dict[str, tuple[int, str]]) -> None:
        self.app = app
        self.limits = limits

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        limit = (
            self.limits.get(scope["path"].rstrip("/"))
            if scope["type"] == "http" and scope["method"] == "POST"
            else None
        )
        if limit is None:
            await self.app(scope, receive, send)
            return

        max_bytes, error_message = limit
        received = 0

        async def bounded_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > max_bytes:
                    raise HTTPException(status_code=413, detail=error_message)
            return message

        await self.app(scope, bounded_receive, send)
