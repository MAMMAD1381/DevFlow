from fastapi import status
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class LimitBodySizeMiddleware:
    """Enforce max request body size for both Content-Length and chunked bodies."""

    def __init__(self, app: ASGIApp, max_size: int):
        self.app = app
        self.max_size = max_size

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        content_length_raw = headers.get(b"content-length")
        parsed_length: int | None = None
        if content_length_raw is not None:
            try:
                parsed_length = int(content_length_raw.decode("latin-1"))
            except ValueError:
                response = JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={"detail": "invalid content-length header"},
                )
                await response(scope, receive, send)
                return

            if parsed_length < 0:
                response = JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={"detail": "invalid content-length header"},
                )
                await response(scope, receive, send)
                return

            if parsed_length > self.max_size:
                response = JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content={"detail": "request body too large"},
                )
                await response(scope, receive, send)
                return

        has_transfer_encoding = b"transfer-encoding" in headers
        method = scope.get("method", "GET")
        if not has_transfer_encoding and (
            parsed_length == 0
            or (
                parsed_length is None and method in {"GET", "HEAD", "OPTIONS", "DELETE"}
            )
        ):
            await self.app(scope, receive, send)
            return

        buffered_messages: list[Message] = []
        total_bytes = 0
        while True:
            message = await receive()
            if message["type"] == "http.request":
                body = message.get("body", b"")
                total_bytes += len(body)
                if total_bytes > self.max_size:
                    response = JSONResponse(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        content={"detail": "request body too large"},
                    )
                    await response(scope, receive, send)
                    return
                buffered_messages.append(message)
                if not message.get("more_body", False):
                    break
            else:
                buffered_messages.append(message)
                break

        index = 0

        async def _replay_receive() -> Message:
            nonlocal index
            if index < len(buffered_messages):
                msg = buffered_messages[index]
                index += 1
                return msg
            return await receive()

        await self.app(scope, _replay_receive, send)
