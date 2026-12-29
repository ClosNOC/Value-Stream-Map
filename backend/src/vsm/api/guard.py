"""Who may talk to the program (docs/Security.md).

The program runs on one person's computer. Two kinds of stranger can still reach a program
that listens on "localhost":

- a web page open in the same browser, which can send requests to localhost, or point its own
  name at 127.0.0.1 and read the answers (DNS rebinding);
- another person signed in to the same computer, for example on a shared Windows server.

So every request must name this computer as its host, may not come from another site, and must
carry the access key of this run. The key is a header, not a cookie: a browser sends its cookies
for 127.0.0.1 to every port, so a neighbour's program on another port could collect them.
The start program opens the browser with a code that works once and for a short time, and the
page trades it for the key.
"""

from __future__ import annotations

import hmac
import json
import secrets
import threading
import time
from typing import Any
from urllib.parse import urlsplit

from fastapi import HTTPException

KEY_HEADER = "x-vsm-key"
CODE_SECONDS = 300
OPEN = {("GET", "/api/health"), ("POST", "/api/session")}
MAX_BODY = 20 * 1024 * 1024  # a company backup is far smaller
LOCAL_NAMES = {"localhost", "127.0.0.1", "::1"}
HEADERS = {
    "content-security-policy": "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                               "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
}


class Access:
    """The key of one run of the program, and the code that hands it to the browser once."""

    def __init__(self) -> None:
        self.key = secrets.token_urlsafe(32)
        self.code = secrets.token_urlsafe(32)
        self._until = time.monotonic() + CODE_SECONDS
        self._used = False
        self._lock = threading.Lock()

    def redeem(self, code: str) -> str | None:
        with self._lock:
            if self._used or time.monotonic() > self._until \
                    or not hmac.compare_digest(code.encode(), self.code.encode()):
                return None
            self._used = True
            return self.key

    def allows(self, offered: list[str]) -> bool:
        return len(offered) == 1 and hmac.compare_digest(offered[0].encode(), self.key.encode())


class _TooLarge(HTTPException):
    """Raised while a body is being read, so the framework passes it on as it is."""

    def __init__(self) -> None:
        super().__init__(413, {"problems": ["That file is too large."]})


def _local(host: str) -> bool:
    try:
        parts = urlsplit(f"//{host}")
        return parts.hostname in LOCAL_NAMES and parts.username is None and parts.path == ""
    except ValueError:
        return False


class Guard:
    def __init__(self, app: Any, access: Access | None = None) -> None:
        self.app = app
        self.access = access

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] != "http":  # no websockets
            return await send({"type": "websocket.close", "code": 1008})
        headers: dict[str, list[str]] = {}
        for name, value in scope["headers"]:
            headers.setdefault(name.decode("latin-1").lower(), []).append(value.decode("latin-1"))
        api = scope["path"].startswith("/api")
        started = False

        async def answer(message: Any) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                extra = {**HEADERS, **({"cache-control": "no-store"} if api else {})}
                message = {**message, "headers": [
                    *(h for h in message.get("headers", []) if h[0].decode("latin-1").lower() not in extra),
                    *((k.encode(), v.encode()) for k, v in extra.items())]}
            await send(message)

        async def refuse(status: int, says: str) -> None:
            body = json.dumps({"detail": {"problems": [says]}}).encode()
            await answer({"type": "http.response.start", "status": status, "headers": [
                (b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
            await answer({"type": "http.response.body", "body": body})

        host = headers.get("host", [])
        if len(host) != 1 or not _local(host[0]):
            return await refuse(421, "This program only answers on this computer.")
        # A browser says where a request comes from. Anything but our own page is refused.
        origin = headers.get("origin", [])
        site = headers.get("sec-fetch-site", ["none"])[0]
        if (origin and origin != [f"http://{host[0]}"]) or \
                (site not in ("same-origin", "none") and (api or scope["method"] != "GET")):
            return await refuse(403, "Requests from other websites are refused.")

        # The pages themselves hold nothing private; everything else needs the key.
        if self.access is not None and api and (scope["method"], scope["path"]) not in OPEN \
                and not self.access.allows(headers.get(KEY_HEADER, [])):
            return await refuse(401, "Open the program from its start file first.")

        try:
            if int(headers.get("content-length", ["0"])[0]) > MAX_BODY:
                raise _TooLarge
        except ValueError:
            return await refuse(400, "That request could not be read.")
        except _TooLarge:
            return await refuse(413, "That file is too large.")
        seen = 0

        async def limited() -> Any:
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > MAX_BODY:
                raise _TooLarge
            return message

        try:
            await self.app(scope, limited, answer)
        except _TooLarge:
            if not started:
                await refuse(413, "That file is too large.")
