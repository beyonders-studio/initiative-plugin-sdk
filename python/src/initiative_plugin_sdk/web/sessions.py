"""The plug-in's own sessions, for its pages and its other clients.

A page runs in Initiative's frame at the plug-in's own origin. Once it has
exchanged Initiative's one-minute handoff, the plug-in sends it a session of
its own: an EdDSA JWT signed with the plug-in's session key, holding what the
handoff said about the member and where the page was opened, and the
plug-in's own id for the community (``organization_id``).

How a session was made says how it may travel (``via``):

| ``via`` | Made from | Travels |
|---|---|---|
| ``frame`` | a handoff in Initiative's frame | the cookie |
| ``browser`` | Sign in with Initiative at the plug-in's own address | the cookie |
| ``device`` | a sign-in in the plug-in's phone app | ``Authorization: Bearer`` |
| ``mcp`` | an MCP client's sign-in | ``Authorization: Bearer`` |

:meth:`Sessions.from_request` takes each only the way it was made to travel:
with an ``Authorization`` header the cookie is not read, a Bearer session must
be a Bearer kind, a cookie's a cookie kind. An MCP client's session reaches
only the routes the plug-in names as its tools (``mcp_routes``, by
:func:`route_key`): a route is not a tool until it is named, and a plug-in
that names none takes no MCP client's session anywhere.

Served over https, the cookie is ``__Host-<app>_session``: sent only to the
origin that set it, which no other host can set or overwrite.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from cryptography.exceptions import InvalidSignature
from starlette.requests import HTTPConnection, cookie_parser
from starlette.responses import Response

from initiative_plugin_sdk._jws import b64url_decode, json_segment, text, whole_number
from initiative_plugin_sdk.keys import SigningKey, load_private_key, sign_jwt
from initiative_plugin_sdk.tokens import HandoffClaims

#: How long a session lasts. A page whose session ended asks Initiative for a
#: fresh handoff and exchanges it again.
SESSION_LIFETIME_SECONDS = 15 * 60
#: The clock skew between replicas a session's ``iat`` is allowed.
SESSION_LEEWAY_SECONDS = 30

Via = Literal["frame", "browser", "device", "mcp"]
#: The sessions that travel in the cookie.
COOKIE_VIAS: frozenset[str] = frozenset({"frame", "browser"})
#: The sessions that travel as a Bearer token, never in the cookie.
BEARER_VIAS: frozenset[str] = frozenset({"device", "mcp"})


class SessionRefused(Exception):
    """A session this plug-in did not sign, one that has ended, or one
    presented where it may not go."""


def cookies_of(headers: Iterable[str]) -> dict[str, str]:
    """The cookies every ``Cookie`` header carries, read as Starlette reads
    them, so a session and the CSRF check always see the same cookies."""
    joined = "; ".join(header for header in headers if header)
    return cookie_parser(joined) if joined else {}


def request_cookies(connection: HTTPConnection) -> dict[str, str]:
    return cookies_of(connection.headers.getlist("cookie"))


@dataclass(frozen=True, kw_only=True)
class SessionClaims:
    """A verified session."""

    #: The plug-in's own id for the community, traded for its reference when
    #: the session was made.
    organization_id: int
    community_ref: str
    #: The member (``sub``).
    member_ref: str
    #: The page the session was opened for.
    page: str
    initiative_id: int | None
    #: Whether the member administers the community.
    admin: bool
    initiative_moderator: bool
    permissions: tuple[str, ...]
    via: Via
    #: Seconds since the epoch.
    expires_at: int
    #: The plug-in's own claims, as it minted them (a theme, a locale, a role).
    extra: Mapping[str, Any] = field(default_factory=dict)


#: The claims the SDK owns; anything else a session carries is the plug-in's.
_OWN = frozenset(
    {
        "iss",
        "aud",
        "iat",
        "exp",
        "sub",
        "organization_id",
        "community_ref",
        "page",
        "initiative_id",
        "admin",
        "initiative_moderator",
        "permissions",
        "via",
    }
)


def route_key(endpoint: object) -> str:
    """How a route is named among an MCP client's tools: by the function
    that answers it, wherever the route is mounted. Pass the matched route's
    ``endpoint`` as :meth:`Sessions.from_request`'s ``route``."""
    return f"{getattr(endpoint, '__module__', '')}.{getattr(endpoint, '__qualname__', '')}"


class Sessions:
    """Signs and checks one plug-in's sessions, under its own name: ``iss``
    is ``app``, ``aud`` is ``<app>:session``, the cookie ``__Host-<app>_session``
    over https and ``<app>_session`` otherwise.

    ``key`` signs and checks. ``cookie_secure`` is whether the plug-in is
    served over https."""

    def __init__(
        self,
        *,
        app: str,
        key: SigningKey | None = None,
        cookie_secure: bool,
        lifetime: int = SESSION_LIFETIME_SECONDS,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not app:
            raise ValueError("app is the plug-in's own name")
        if key is None:
            raise ValueError("a session key is required")
        self.app = app
        #: ``__Host-`` binds the cookie to this origin, and needs ``Secure``.
        self.cookie_name = f"__Host-{app}_session" if cookie_secure else f"{app}_session"
        self.cookie_secure = cookie_secure
        self._key = key
        self._audience = f"{app}:session"
        self._lifetime = lifetime
        self._clock = clock

    @classmethod
    def from_pem(
        cls, *, app: str, private_key_pem: str, cookie_secure: bool, **options: Any
    ) -> Sessions:
        return cls(
            app=app, key=load_private_key(private_key_pem), cookie_secure=cookie_secure, **options
        )

    def mint(
        self,
        *,
        organization_id: int,
        community_ref: str,
        member_ref: str,
        page: str,
        initiative_id: int | None,
        admin: bool,
        initiative_moderator: bool = False,
        permissions: Iterable[str] = (),
        via: Via = "frame",
        not_after: int | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> str:
        """A session lasting the plug-in's lifetime, or until ``not_after``
        (seconds since the epoch), whichever comes first: a session made from
        a sign-in never outlives the ID token it was made from."""
        clashing = _OWN.intersection(extra or {})
        if clashing:
            raise ValueError(f"the SDK's own claims cannot be set as extra: {sorted(clashing)}")
        now = int(self._clock())
        expires = now + self._lifetime
        if not_after is not None:
            expires = min(expires, not_after)
        return sign_jwt(
            self._key,
            {
                **(extra or {}),
                "iss": self.app,
                "aud": self._audience,
                "iat": now,
                "exp": expires,
                "sub": member_ref,
                "organization_id": organization_id,
                "community_ref": community_ref,
                "page": page,
                "initiative_id": initiative_id,
                "admin": admin,
                "initiative_moderator": initiative_moderator,
                "permissions": list(permissions),
                "via": via,
            },
        )

    def mint_for(
        self,
        handoff: HandoffClaims,
        *,
        organization_id: int,
        via: Via = "frame",
        not_after: int | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> str:
        """A session for what a handoff or an ID token says."""
        return self.mint(
            organization_id=organization_id,
            community_ref=handoff.community_ref,
            member_ref=handoff.member,
            page=handoff.page,
            initiative_id=handoff.initiative_id,
            admin=handoff.community_admin,
            initiative_moderator=handoff.initiative_moderator,
            permissions=handoff.permissions,
            via=via,
            not_after=not_after,
            extra=extra,
        )

    def verify(self, token: str) -> SessionClaims:
        """A session's claims, or :class:`SessionRefused`."""
        parts = token.split(".") if isinstance(token, str) else []
        if len(parts) != 3:
            raise SessionRefused("not a session")
        try:
            header = json_segment(parts[0])
            payload = json_segment(parts[1])
            signature = b64url_decode(parts[2])
        except ValueError:
            raise SessionRefused("not a session") from None
        if (
            not isinstance(header, dict)
            or not isinstance(payload, dict)
            or header.get("alg") != "EdDSA"
        ):
            raise SessionRefused("not a session")
        try:
            self._key.public_key.verify(signature, f"{parts[0]}.{parts[1]}".encode("ascii"))
        except (InvalidSignature, UnicodeEncodeError):
            raise SessionRefused("not this plug-in's session") from None
        if payload.get("iss") != self.app or payload.get("aud") != self._audience:
            raise SessionRefused("not this plug-in's session")
        now = int(self._clock())
        expires = whole_number(payload.get("exp"))
        issued = whole_number(payload.get("iat"))
        if expires is None or expires <= now:
            raise SessionRefused("the session has ended")
        if issued is None or issued - SESSION_LEEWAY_SECONDS > now:
            raise SessionRefused("the session is not valid yet")
        organization_id = whole_number(payload.get("organization_id"))
        community_ref = text(payload.get("community_ref"))
        member_ref = text(payload.get("sub"))
        page = text(payload.get("page"))
        via = payload.get("via", "frame")
        if (
            organization_id is None
            or community_ref is None
            or member_ref is None
            or page is None
            or via not in COOKIE_VIAS | BEARER_VIAS
        ):
            raise SessionRefused("the session is not well formed")
        permissions = payload.get("permissions")
        return SessionClaims(
            organization_id=organization_id,
            community_ref=community_ref,
            member_ref=member_ref,
            page=page,
            initiative_id=whole_number(payload.get("initiative_id")),
            admin=payload.get("admin") is True,
            initiative_moderator=payload.get("initiative_moderator") is True,
            permissions=tuple(p for p in permissions if isinstance(p, str))
            if isinstance(permissions, list)
            else (),
            via=via,
            expires_at=expires,
            extra={key: value for key, value in payload.items() if key not in _OWN},
        )

    def from_request(
        self,
        connection: HTTPConnection,
        *,
        route: str | None = None,
        mcp_routes: Collection[str] | None = None,
    ) -> SessionClaims:
        """The request's session, taken only the way it was made to travel.

        An MCP client's session is taken only on a route ``mcp_routes`` names
        (``route``, the matched route's :func:`route_key`); without
        ``mcp_routes`` it is taken nowhere. A request carrying more than one
        ``Authorization`` header is refused."""
        authorizations = connection.headers.getlist("authorization")
        if len(authorizations) > 1:
            raise SessionRefused("more than one Authorization header")
        if authorizations:
            scheme, _, token = authorizations[0].partition(" ")
            if scheme.lower() != "bearer" or not token.strip():
                raise SessionRefused("not a Bearer session")
            session = self.verify(token.strip())
            if session.via not in BEARER_VIAS:
                raise SessionRefused("this session travels in the cookie")
            if session.via == "mcp" and (mcp_routes is None or route not in mcp_routes):
                raise SessionRefused("an MCP client's session reaches only the plug-in's tools")
            return session
        token = request_cookies(connection).get(self.cookie_name)
        if not token:
            raise SessionRefused("no session")
        session = self.verify(token)
        if session.via not in COOKIE_VIAS:
            raise SessionRefused("this session travels as a Bearer token")
        return session

    def set_cookie(self, response: Response, token: str, *, framed: bool) -> None:
        """Send a cookie session, kept as long as it lasts. A page Initiative
        frames is on another site, where only a secure cookie marked ``None``
        is sent; a page opened at the plug-in's own address is the top-level
        site, and its cookie is ``Lax``."""
        expires = whole_number(json_segment(token.split(".")[1]).get("exp")) or 0
        response.set_cookie(
            self.cookie_name,
            token,
            max_age=max(0, expires - int(self._clock())),
            httponly=True,
            secure=self.cookie_secure,
            samesite="none" if framed and self.cookie_secure else "lax",
            path="/",
        )

    def clear_cookie(self, response: Response, *, framed: bool) -> None:
        """End a cookie session, with the attributes :meth:`set_cookie` gave
        it: a browser keeps a cross-site cookie that a deletion without
        ``SameSite=None`` names."""
        response.delete_cookie(
            self.cookie_name,
            httponly=True,
            secure=self.cookie_secure,
            samesite="none" if framed and self.cookie_secure else "lax",
            path="/",
        )
