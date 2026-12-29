"""What keeps one visitor from spoiling the API for the rest: who is asking, how often, and how much they may send.

Also Breaker, for the services we depend on ourselves. Counts are kept in memory, so they start again with the server. That is enough for one small server; a second one
would need a shared store.
"""
from __future__ import annotations

import ipaddress
import json
import os
import threading
import time
from collections.abc import Mapping

PER_MINUTE = int(os.getenv("RATE_PER_MIN", "300"))          # per visitor: games, accounts and everything else that is sent; 0 = no limits
READS = 5                                                   # times as many plain reads: they may come through the site's own cache, many visitors behind one address
MAX_BODY = 1_000_000                                        # bytes; a full save of every game is well under half of this
_lock = threading.Lock()


def visitor(headers: Mapping[str, str], peer: str | None) -> str:
    """The visitor's address. On Render every connection comes from its proxy, so without this all visitors would share
    one limit. Render's traffic enters through Cloudflare, which writes CF-Connecting-IP itself; the first address in
    X-Forwarded-For can be made up by the sender. Neither is believed outside Render, where anyone could send them.
    An IPv6 visitor owns a whole /64, so that is what counts."""
    at = (headers.get("cf-connecting-ip") if os.getenv("RENDER") else None) or peer or "?"
    try:
        ip = ipaddress.ip_address(at.strip())
    except ValueError:
        return at[:64]
    return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 and not ip.ipv4_mapped else str(ip)


def too_many(tries: dict[str, list[float]], key: str, most: int, seconds: int) -> bool:
    """Counts one more try for `key` in `tries` and says whether that is over `most` in the last `seconds`.
    Use one dict per window length: old keys are dropped by it."""
    now = time.time()
    with _lock:
        if len(tries) > 5000:
            for k in [k for k, v in tries.items() if now - v[-1] > seconds]:
                del tries[k]
        recent = [t for t in tries.get(key, []) if now - t < seconds]
        tries[key] = [*recent, now][-most - 1:]
    return len(recent) >= most


class Breaker:
    """Stops asking something that keeps failing, so visitors don't each wait for the same dead line.
    After `fails` failures in a row it stays open for `rest` seconds; then one caller may try, and the others follow
    once that has worked."""

    def __init__(self, fails: int = 3, rest: float = 60):
        self.fails, self.rest, self._row, self._until, self._guard = fails, rest, 0, 0.0, threading.Lock()

    def closed(self) -> bool:
        """Whether to ask now. A True has to be followed by worked() or failed()."""
        with self._guard:
            if self._row < self.fails:
                return True
            if time.time() < self._until:
                return False
            self._until = time.time() + self.rest           # this caller tries; the rest wait for how it goes
            return True

    def worked(self) -> None:
        with self._guard:
            self._row = 0

    def failed(self) -> None:
        with self._guard:
            self._row += 1
            self._until = time.time() + self.rest


class Guard:
    """Limits every request's rate and size, and adds the headers that tell browsers not to guess or keep answers."""

    def __init__(self, app):
        self.app, self.tries = app, {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}

        async def answer(message):
            if message["type"] == "http.response.start":
                extra = [(b"x-content-type-options", b"nosniff")]
                if "x-curler-token" in headers:                     # someone's account: no cache may keep it
                    extra.append((b"cache-control", b"no-store"))
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        async def refuse(status: int, text: str):
            body = json.dumps({"detail": text}).encode()
            await answer({"type": "http.response.start", "status": status,
                          "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
            await answer({"type": "http.response.body", "body": body})

        who = visitor(headers, scope["client"][0] if scope.get("client") else None)
        read = scope["method"] != "POST" and "x-curler-token" not in headers
        if PER_MINUTE and scope["path"] != "/health" and too_many(self.tries, f"{who} {read}", PER_MINUTE * (READS if read else 1), 60):
            return await refuse(429, "Too many requests. Try again in a minute.")
        if scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, answer)

        # read the body here, so one that is too long is dropped before it fills the memory
        length, parts, size, more = headers.get("content-length", ""), [], 0, True
        if length.isdigit() and int(length) > MAX_BODY:
            return await refuse(413, "That is too much to send at once.")
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            parts.append(message.get("body", b""))
            size, more = size + len(parts[-1]), message.get("more_body", False)
            if size > MAX_BODY:
                return await refuse(413, "That is too much to send at once.")
        waiting = [{"type": "http.request", "body": b"".join(parts), "more_body": False}]

        async def replay():
            return waiting.pop() if waiting else await receive()

        await self.app(scope, replay, answer)
