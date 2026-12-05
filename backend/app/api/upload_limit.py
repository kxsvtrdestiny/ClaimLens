import re

from fastapi import HTTPException
from starlette.datastructures import Headers
from starlette.responses import JSONResponse


class UploadBodyLimit:
    """Bound multipart spooling before FastAPI binds the uploaded file."""

    def __init__(self, app, max_file_bytes, path):
        self.app = app
        self.path = re.compile(path)
        self.body_limit = max_file_bytes + 64 * 1024
        self.message = f"Upload exceeds {max_file_bytes} file bytes plus multipart overhead"

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or self.path.fullmatch(scope["path"].rstrip("/")) is None
        ):
            await self.app(scope, receive, send)
            return

        length = Headers(scope=scope).get("content-length")
        if length and length.isascii() and length.isdecimal():
            if len(length) > 18 or int(length) > self.body_limit:
                await JSONResponse({"detail": self.message}, status_code=413)(scope, receive, send)
                return

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > self.body_limit:
                raise HTTPException(status_code=413, detail=self.message)
            return message

        await self.app(scope, limited_receive, send)
