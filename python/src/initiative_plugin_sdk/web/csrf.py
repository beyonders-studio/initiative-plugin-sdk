"""Only the plug-in's own pages change things with its cookies.

A browser sends the plug-in's session cookie with a request another site's
page starts, wherever the cookie allows it, and a framed page's cookie is
``SameSite=None``, so it allows every site. An unsafe request (anything but
``GET``, ``HEAD`` and ``OPTIONS``) that carries one of the plug-in's cookies is
refused with 403 ``CROSS_SITE_REQUEST`` unless the browser says it came from
the plug-in's own origin:

* ``Sec-Fetch-Site: same-origin``; or
* an ``Origin`` among the plug-in's own; or
* where the browser sends no ``Sec-Fetch-Site``, an ``Origin`` on the address
  the request was made to.

A request without an ``Origin`` is refused. One that carries none of the
plug-in's cookies is left alone: Initiative's calls to the plug-in platform's
routes, and phone and MCP clients, authenticate with the tokens they carry.

Whether a request carries a cookie is read the way the session is read
(:func:`~initiative_plugin_sdk.web.sessions.request_cookies`), from every
``Cookie`` header, so the check never finds fewer cookies than the session does
(``conformance/cookies.json``).
"""

from __future__ import annotations

import json
from collections.abc import Collection

from starlette.types import ASGIApp, Receive, Scope, Send

from initiative_plugin_sdk.web.sessions import cookies_of

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

#: The error a cross-site request is refused with.
CROSS_SITE_REQUEST = "CROSS_SITE_REQUEST"


class SameOriginOnly:
    """ASGI middleware: refuses an unsafe request carrying one of
    ``cookie_names`` unless it came from one of ``origins``
    (``https://hoard.example.com``) or the address it was made to."""

    def __init__(
        self, app: ASGIApp, *, cookie_names: Collection[str], origins: Collection[str]
    ) -> None:
        self.app = app
        self.cookie_names = frozenset(cookie_names)
        self.origins = frozenset(origin.rstrip("/") for origin in origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in _SAFE_METHODS:
            await self.app(scope, receive, send)
            return
        headers: dict[str, str] = {}
        cookie_headers: list[str] = []
        for name, value in scope["headers"]:
            key = name.decode("latin-1").lower()
            if key == "cookie":
                cookie_headers.append(value.decode("latin-1"))
            else:
                headers.setdefault(key, value.decode("latin-1"))
        if not self.carries_cookie(cookie_headers) or self.same_origin(headers):
            await self.app(scope, receive, send)
            return
        body = json.dumps({"detail": CROSS_SITE_REQUEST}).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 403,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    def carries_cookie(self, cookie_headers: list[str]) -> bool:
        return not self.cookie_names.isdisjoint(cookies_of(cookie_headers))

    def same_origin(self, headers: dict[str, str]) -> bool:
        fetch_site = headers.get("sec-fetch-site")
        if fetch_site == "same-origin":
            return True
        origin = headers.get("origin", "").rstrip("/")
        if not origin or origin == "null":
            return False
        if origin in self.origins:
            return True
        host = headers.get("host")
        return fetch_site is None and host is not None and origin.split("://", 1)[-1] == host
