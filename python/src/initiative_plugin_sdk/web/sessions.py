"""The plug-in's own sessions, for its pages and its other clients.

A page runs in Initiative's frame at the plug-in's own origin. Once it has
exchanged Initiative's one-minute handoff, the plug-in sends it a session of
its own: an EdDSA JWT signed with the plug-in's session key, holding what the
handoff said about the member and where the page was opened, and the
plug-in's own id for the community (``organization_id``): one place
(:class:`SessionPlace`).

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

Every session is for one place but an MCP client's: its sign-in reaches the
person's whole account, so it holds every place they may act in, and each of
its requests names the one it acts in (:data:`PLACE_ORGANIZATION_HEADER` and,
inside an initiative, :data:`PLACE_INITIATIVE_HEADER`; the MCP server sets
them from each tool's arguments). :meth:`Sessions.from_request` answers that
one place, as it answers any other session's, and refuses a place the session
does not hold (:class:`PlaceRefused`). :meth:`Sessions.places_from_request`
answers every place and needs none named: for a route that lists where the
person may act, or that acts in no place. A plug-in's own pages switch place by
renewing their sign-in and minting a session for the place picked.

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
#: Where an MCP client's request names the place it acts in: the plug-in's
#: own id for the community.
PLACE_ORGANIZATION_HEADER = "place-organization-id"
#: The initiative it acts in; absent for the community as a whole.
PLACE_INITIATIVE_HEADER = "place-initiative-id"
#: The longest id a place header is read as.
_LONGEST_ID = 18


class SessionRefused(Exception):
    """A session this plug-in did not sign, one that has ended, or one
    presented where it may not go."""


class PlaceRefused(SessionRefused):
    """An MCP client's request names no place, or one its session does not
    hold: answer it 403."""


def cookies_of(headers: Iterable[str]) -> dict[str, str]:
    """The cookies every ``Cookie`` header carries, read as Starlette reads
    them, so a session and the CSRF check always see the same cookies."""
    joined = "; ".join(header for header in headers if header)
    return cookie_parser(joined) if joined else {}


def request_cookies(connection: HTTPConnection) -> dict[str, str]:
    return cookies_of(connection.headers.getlist("cookie"))


@dataclass(frozen=True, kw_only=True)
class SessionPlace:
    """A place a session may act in: a community as a whole, or an initiative
    in it."""

    #: The plug-in's own id for the community, traded for its reference when
    #: the session was made.
    organization_id: int
    community_ref: str
    #: Known when the session was made from a sign-in.
    community_name: str | None = None
    #: The member, by the community's reference for them.
    member_ref: str
    #: The page the session was opened for.
    page: str
    initiative_id: int | None
    #: Known when the session was made from a sign-in.
    initiative_name: str | None = None
    #: Whether the member administers the community.
    admin: bool
    initiative_moderator: bool = False
    permissions: tuple[str, ...] = ()


@dataclass(frozen=True, kw_only=True)
class SessionClaims(SessionPlace):
    """A verified session, for one place."""

    via: Via
    #: Seconds since the epoch.
    expires_at: int
    #: The plug-in's own claims, as it minted them (a theme, a locale, a role).
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class SessionPlaces:
    """A verified session, with every place it may act in: an MCP client's
    holds every place its sign-in reaches, any other session its one."""

    places: tuple[SessionPlace, ...]
    via: Via
    #: Seconds since the epoch.
    expires_at: int
    #: The plug-in's own claims, as it minted them.
    extra: Mapping[str, Any] = field(default_factory=dict)

    def at(self, place: SessionPlace) -> SessionClaims:
        """This session's claims for one of its places."""
        return SessionClaims(
            **vars(place), via=self.via, expires_at=self.expires_at, extra=self.extra
        )


#: The claims the SDK owns; anything else a session carries is the plug-in's.
_OWN = frozenset({"iss", "aud", "iat", "exp", "via", "communities"})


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
        *places: SessionPlace,
        via: Via = "frame",
        not_after: int | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> str:
        """A session for one place, lasting the plug-in's lifetime, or until
        ``not_after`` (seconds since the epoch), whichever comes first: a
        session made from a sign-in never outlives the ID token it was made
        from. An MCP client's (``via`` ``mcp``) holds every place its sign-in
        may act in."""
        if not places or (via != "mcp" and len(places) > 1):
            raise ValueError("a session is for one place, an MCP client's for one or more")
        clashing = _OWN.intersection(extra or {})
        if clashing:
            raise ValueError(f"the SDK's own claims cannot be set as extra: {sorted(clashing)}")
        # Each community once, with its places, so a session stays small.
        communities: dict[tuple[Any, ...], dict[str, Any]] = {}
        for place in places:
            community = {
                "organization_id": place.organization_id,
                "community_ref": place.community_ref,
                "community_name": place.community_name,
                "sub": place.member_ref,
                "page": place.page,
                "admin": place.admin,
            }
            communities.setdefault(tuple(community.values()), {**community, "places": []})[
                "places"
            ].append(
                {
                    "initiative_id": place.initiative_id,
                    "initiative_name": place.initiative_name,
                    "initiative_moderator": place.initiative_moderator,
                    "permissions": list(place.permissions),
                }
            )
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
                "via": via,
                "communities": list(communities.values()),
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
        """A session for the place a handoff opens."""
        place = SessionPlace(
            organization_id=organization_id,
            community_ref=handoff.community_ref,
            member_ref=handoff.member,
            page=handoff.page,
            initiative_id=handoff.initiative_id,
            admin=handoff.community_admin,
            initiative_moderator=handoff.initiative_moderator,
            permissions=handoff.permissions,
        )
        return self.mint(place, via=via, not_after=not_after, extra=extra)

    def verify(self, token: str) -> SessionClaims:
        """A one-place session's claims, or :class:`SessionRefused`. An MCP
        client's session names its place on each request (:meth:`from_request`)."""
        session = self.verify_places(token)
        if session.via == "mcp":
            raise SessionRefused("an MCP client's session names its place on each request")
        return session.at(session.places[0])

    def verify_places(self, token: str) -> SessionPlaces:
        """A session's claims with every place it may act in, or
        :class:`SessionRefused`."""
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
        via = payload.get("via")
        places = _places(payload.get("communities"))
        if via not in COOKIE_VIAS | BEARER_VIAS or not places or (via != "mcp" and len(places) > 1):
            raise SessionRefused("the session is not well formed")
        return SessionPlaces(
            places=places,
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
        """The request's session, for one place, taken only the way it was
        made to travel.

        An MCP client's session is taken only on a route ``mcp_routes`` names
        (``route``, the matched route's :func:`route_key`); without
        ``mcp_routes`` it is taken nowhere. Its request names the place it
        acts in (:data:`PLACE_ORGANIZATION_HEADER`, and
        :data:`PLACE_INITIATIVE_HEADER` inside an initiative): one the session
        does not hold, or none, is refused with :class:`PlaceRefused`. A
        request carrying more than one ``Authorization`` header is refused."""
        session = self.places_from_request(connection, route=route, mcp_routes=mcp_routes)
        if session.via != "mcp":
            return session.at(session.places[0])
        organizations = connection.headers.getlist(PLACE_ORGANIZATION_HEADER)
        initiatives = connection.headers.getlist(PLACE_INITIATIVE_HEADER)
        if len(organizations) != 1 or len(initiatives) > 1:
            raise PlaceRefused("the request names no one place")
        named = (_named_id(organizations[0]), _named_id(initiatives[0]) if initiatives else None)
        for place in session.places:
            if (place.organization_id, place.initiative_id) == named:
                return session.at(place)
        raise PlaceRefused("the session may not act there")

    def places_from_request(
        self,
        connection: HTTPConnection,
        *,
        route: str | None = None,
        mcp_routes: Collection[str] | None = None,
    ) -> SessionPlaces:
        """The request's session with every place it may act in, taken as
        :meth:`from_request` takes it but needing no place named: for a route
        that lists where the person may act, or that acts in no place."""
        authorizations = connection.headers.getlist("authorization")
        if len(authorizations) > 1:
            raise SessionRefused("more than one Authorization header")
        if authorizations:
            scheme, _, token = authorizations[0].partition(" ")
            if scheme.lower() != "bearer" or not token.strip():
                raise SessionRefused("not a Bearer session")
            session = self.verify_places(token.strip())
            if session.via not in BEARER_VIAS:
                raise SessionRefused("this session travels in the cookie")
            if session.via == "mcp" and (mcp_routes is None or route not in mcp_routes):
                raise SessionRefused("an MCP client's session reaches only the plug-in's tools")
            return session
        token = request_cookies(connection).get(self.cookie_name)
        if not token:
            raise SessionRefused("no session")
        session = self.verify_places(token)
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


def _named_id(value: str) -> int:
    """An id a place header names."""
    if not (value.isascii() and value.isdigit() and len(value) <= _LONGEST_ID):
        raise PlaceRefused("the request names no place")
    return int(value)


def _places(communities: object) -> tuple[SessionPlace, ...]:
    """The places a session's ``communities`` hold."""
    if not isinstance(communities, list):
        return ()
    places: list[SessionPlace] = []
    for community in communities:
        inner = community.get("places") if isinstance(community, dict) else None
        if not isinstance(community, dict) or not isinstance(inner, list):
            raise SessionRefused("the session is not well formed")
        organization_id = whole_number(community.get("organization_id"))
        community_ref = text(community.get("community_ref"))
        member_ref = text(community.get("sub"))
        page = text(community.get("page"))
        if organization_id is None or community_ref is None or member_ref is None or page is None:
            raise SessionRefused("the session is not well formed")
        for place in inner:
            if not isinstance(place, dict):
                raise SessionRefused("the session is not well formed")
            permissions = place.get("permissions")
            places.append(
                SessionPlace(
                    organization_id=organization_id,
                    community_ref=community_ref,
                    community_name=text(community.get("community_name")),
                    member_ref=member_ref,
                    page=page,
                    initiative_id=whole_number(place.get("initiative_id")),
                    initiative_name=text(place.get("initiative_name")),
                    admin=community.get("admin") is True,
                    initiative_moderator=place.get("initiative_moderator") is True,
                    permissions=tuple(p for p in permissions if isinstance(p, str))
                    if isinstance(permissions, list)
                    else (),
                )
            )
    return tuple(places)
