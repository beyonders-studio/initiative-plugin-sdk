"""The plug-in as an OAuth 2.1 authorization server for MCP clients.

An MCP client (an assistant on the person's own computer, or one served from
the web) reaches the plug-in's MCP server
(:mod:`~initiative_plugin_sdk.web.mcp`) with a session of its own, ``via``
``mcp``, as a Bearer token. It gets one the way the MCP authorization spec
lays out, and the person signs in with their Initiative account through the
plug-in's Sign in with Initiative (:class:`McpSignIns`). The sign-in reaches
their whole account: the session holds every place they may act in, and each
tool call names one.

1. The MCP server answers a call without a session 401, naming its protected
   resource metadata (RFC 9728), which names the plug-in as its authorization
   server. The plug-in's metadata (RFC 8414) names the routes below.
2. The client registers (RFC 7591). Nothing is kept: its ``client_id`` is its
   registration, sealed. Its redirect URIs are ``https`` addresses, matched
   exactly, or ``http`` ones on the loopback interface, matched but for the
   port the client picks when it starts (RFC 8252 §7.3).
3. Its authorize request (PKCE, ``S256`` only) starts the plug-in's sign-in,
   whose authorize request to Initiative carries the client's name and the
   host it returns to (:meth:`McpAuthorization.consent_params`), so
   Initiative's consent page names the client.
   Once the person is admitted at the plug-in's return path, the plug-in opens
   a renewal chain for the client and answers :meth:`McpAuthorization.signed_in`:
   the browser goes back to the client with a code, sealed, good for
   :data:`CODE_LIFETIME` seconds and spent at the first attempt.
4. The token request spends the code with the PKCE verifier. A code presented
   with another verifier, by another client or for another redirect URI is
   spent and ends its sign-in. The answer is a session minted here, ``via``
   ``mcp``, lasting no longer than Initiative's ID token, and the chain's
   renewal as the refresh token, which is spent once. Every renewal answers
   the places as Initiative states them then.
5. A revocation ends the sign-in a refresh token belongs to (RFC 7009).

Nothing a client sends here is read past :data:`MAX_BODY_BYTES`, and a
``resource`` parameter (RFC 8707) must name the plug-in's MCP server.
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import re
import secrets
import string
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable
from urllib.parse import parse_qs, urlencode, urlsplit

from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.routing import BaseRoute, Route
from starlette.types import ASGIApp, Receive, Scope, Send

from initiative_plugin_sdk._jws import json_segment, whole_number
from initiative_plugin_sdk.tokens import IdTokenClaims
from initiative_plugin_sdk.web._ended import RenewalUnavailable, SignInEnded
from initiative_plugin_sdk.web.sealing import Unsealable
from initiative_plugin_sdk.web.sessions import SessionPlace, SessionRefused, Sessions

__all__ = [
    "Admitted",
    "McpAuthorization",
    "McpSignIns",
    "RenewalUnavailable",
    "Seals",
    "SignInEnded",
]

#: Where the plug-in serves its MCP server: the protected resource.
MCP_PATH = "/api/v1/mcp"
#: Where the authorization server's routes are.
OAUTH_PATH = "/api/v1/auth/oauth"
AUTHORIZATION_SERVER_METADATA = "/.well-known/oauth-authorization-server"
PROTECTED_RESOURCE_METADATA = "/.well-known/oauth-protected-resource"
#: How long a client has to spend the code it is sent back with, in seconds.
CODE_LIFETIME = 120
#: The most a request here may send: a registration, a token request or a
#: revocation is a few kilobytes.
MAX_BODY_BYTES = 16 * 1024
#: The ``client`` a sign-in's renewal chain is opened for.
CLIENT = "mcp"
#: The longest user agent handed to the plug-in's renewals.
USER_AGENT_LIMIT = 512
#: Where the gate leaves the ``Authorization`` it checked, in the request's
#: state, for the MCP server to carry to the routes its tools call.
VERIFIED_AUTHORIZATION = "initiative_plugin_sdk_mcp_authorization"

_MOST_REDIRECT_URIS = 8
_LONGEST_REDIRECT_URI = 512
_LONGEST_CLIENT_NAME = 100
_LONGEST_CLIENT_ID = 4096
_LONGEST_HOST = 253
#: The characters of a redirect URI's host Initiative's consent page shows.
_HOST_CHARACTERS = frozenset(string.ascii_lowercase + string.digits + ".-:")
_LONGEST_QUERY = {
    "client_id": _LONGEST_CLIENT_ID,
    "redirect_uri": _LONGEST_REDIRECT_URI,
    "response_type": 32,
    "code_challenge": 128,
    "code_challenge_method": 16,
    "state": 512,
    "resource": 1024,
}
_CHALLENGE = re.compile(r"^[A-Za-z0-9_-]{43}$")
_VERIFIER = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")
_LOOPBACK_NAMES = frozenset({"localhost"})
_GRANT_TYPES = frozenset({"authorization_code", "refresh_token"})
_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}

#: What the sealer seals for each use here.
_CLIENT_ID = "mcp-client"
_CODE = "mcp-code"

#: Why the person could not sign in, as the client is told it.
OAuthRefusal = Literal["access_denied", "temporarily_unavailable", "server_error"]


@dataclass(frozen=True, kw_only=True)
class Admitted:
    """A renewal spent: where the sign-in may act now, as Initiative answered,
    and the renewal that replaces the one spent."""

    #: The ID token's ``sub``: the sign-in, not the person.
    sign_in: str
    #: Every place the person may act in, in the plug-in's communities.
    places: tuple[SessionPlace, ...]
    #: When Initiative's ID token ends, in seconds since the epoch: the
    #: session ends no later.
    expires_at: int
    #: The client's next refresh token.
    renewal: str
    #: The plug-in's own claims for the session (:meth:`Sessions.mint`'s ``extra``).
    extra: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def of(
        cls,
        claims: IdTokenClaims,
        *,
        organizations: Mapping[str, int],
        renewal: str,
        extra: Mapping[str, Any] | None = None,
    ) -> Admitted:
        """What an ID token Initiative answered with says, in the plug-in's
        own ids for the communities (``organizations``, by ``community_ref``).
        A community missing from ``organizations`` is left out."""
        return cls(
            sign_in=claims.sign_in,
            places=tuple(
                SessionPlace(
                    organization_id=organizations[community.community_ref],
                    community_ref=community.community_ref,
                    community_name=community.community_name,
                    member_ref=community.member,
                    page=community.page,
                    initiative_id=place.initiative_id,
                    initiative_name=place.initiative_name,
                    admin=community.community_admin,
                    initiative_moderator=place.initiative_moderator,
                    permissions=place.permissions,
                )
                for community in claims.communities
                if community.community_ref in organizations
                for place in community.places
            ),
            expires_at=claims.exp,
            renewal=renewal,
            extra=extra or {},
        )


@runtime_checkable
class Seals(Protocol):
    """What seals the registrations and codes handed out here: a
    :class:`~initiative_plugin_sdk.web.sealing.Sealer`, or the plug-in's own."""

    def seal(self, use: str, payload: Mapping[str, Any]) -> str:
        """``payload`` sealed for ``use``."""
        ...

    def unseal(self, use: str, sealed: str, *, max_age: float | None = None) -> dict[str, Any]:
        """The payload sealed for ``use``, or :class:`~initiative_plugin_sdk.web.sealing.Unsealable`;
        one sealed more than ``max_age`` seconds ago is refused."""
        ...


class McpSignIns(Protocol):
    """What the plug-in's Sign in with Initiative does for an MCP client."""

    def start(self, request: Request, pending: Mapping[str, Any]) -> Response:
        """Send the person to Initiative to sign in, the authorize request
        carrying :meth:`McpAuthorization.consent_params`, keeping ``pending``
        until they come back to the plug-in's return path. There the plug-in
        admits them as it admits anyone who signs in, opens a renewal chain for
        the sign-in, client :data:`CLIENT` and ``pending["client_key"]``, and
        answers :meth:`McpAuthorization.signed_in`, or
        :meth:`McpAuthorization.refused` when they could not sign in."""
        ...

    async def renew(self, renewal: str, *, client_key: str, user_agent: str | None) -> Admitted:
        """Spend ``renewal`` through its chain as a client of the kind
        :data:`CLIENT` that ``client_key`` names, asking Initiative again, and
        answer every place the sign-in may act in now (:meth:`Admitted.of`).
        Raises :class:`SignInEnded` when the person must sign in again, among
        them one the plug-in admits to none of its communities, and
        :class:`RenewalUnavailable` when Initiative did not answer, leaving
        the renewal as it was."""
        ...

    async def end(self, renewal: str, *, misused: bool) -> None:
        """End the sign-in ``renewal`` belongs to: ``misused`` when its code
        was presented wrongly, otherwise because the client revoked it. A
        renewal the plug-in does not know ends nothing."""
        ...

    async def spend(self, key: str, *, until: int) -> bool:
        """Record ``key`` as spent until ``until`` (seconds since the epoch)
        when it is not already, answering whether it was not. Whether it was
        spent and the recording are one step."""
        ...


def _error(error: str, status_code: int = 400) -> JSONResponse:
    """An OAuth error answer (RFC 6749 §5.2)."""
    return JSONResponse({"error": error}, status_code=status_code, headers=_NO_STORE)


def _not_found() -> JSONResponse:
    return JSONResponse({"detail": "Not Found"}, status_code=404)


def _redirect_kind(redirect_uri: str) -> Literal["https", "loopback"] | None:
    """Whether ``redirect_uri`` may be registered, with no fragment, no
    user and a host Initiative's consent page can show: an ``https`` address,
    or an ``http`` one on the loopback interface (RFC 8252 §7.3)."""
    if len(redirect_uri) > _LONGEST_REDIRECT_URI:
        return None
    try:
        parts = urlsplit(redirect_uri)
        _ = parts.port  # a malformed port raises
    except ValueError:
        return None
    host = parts.hostname
    if host is None or parts.fragment or parts.username or parts.password:
        return None
    if not host or len(host) > _LONGEST_HOST or not _HOST_CHARACTERS.issuperset(host):
        return None
    if parts.scheme == "https":
        return "https"
    if parts.scheme != "http":
        return None
    if host in _LOOPBACK_NAMES:
        return "loopback"
    try:
        return "loopback" if ipaddress.ip_address(host).is_loopback else None
    except ValueError:
        return None


def _matches(registered: str, presented: str) -> bool:
    """Whether ``presented`` is ``registered``: exactly, or, on the loopback
    interface, but for the port the client picks when it starts (RFC 8252 §7.3)."""
    if presented == registered:
        return True
    if _redirect_kind(registered) != "loopback" or _redirect_kind(presented) != "loopback":
        return False
    a, b = urlsplit(registered), urlsplit(presented)
    return (a.scheme, a.hostname, a.path or "/", a.query) == (
        b.scheme,
        b.hostname,
        b.path or "/",
        b.query,
    )


def client_key(client_id: str) -> str:
    """What a sign-in's renewal chain keeps of the client it was made for."""
    return "mcp-" + hashlib.sha256(client_id.encode()).hexdigest()[:32]


def _same(presented: str, expected: str) -> bool:
    """Whether two values are equal, compared in constant time as UTF-8."""
    return secrets.compare_digest(presented.encode(), expected.encode())


def _s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


async def _bounded_body(request: Request) -> bytes | None:
    """The request's body, or ``None`` when it is longer than
    :data:`MAX_BODY_BYTES`: refused by its declared length before reading,
    and counted as it streams otherwise."""
    declared = request.headers.get("content-length")
    if declared is not None and (not declared.isdigit() or int(declared) > MAX_BODY_BYTES):
        return None
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_BODY_BYTES:
            return None
    return bytes(body)


async def _form(request: Request) -> dict[str, str] | None:
    """A form-encoded body (RFC 6749 §3.2), the first value of each name, or
    ``None`` when it is too long to read."""
    raw = await _bounded_body(request)
    if raw is None:
        return None
    return {key: values[0] for key, values in parse_qs(raw.decode("utf-8", "replace")).items()}


def _texts(value: Any) -> list[str] | None:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        return None
    return value


class McpAuthorization:
    """The plug-in's authorization server for MCP clients, at ``origin``.

    ``sessions`` mints and checks the clients' sessions, ``sealer`` seals their
    registrations and codes, and ``sign_ins`` is the plug-in's Sign in with
    Initiative. ``sessions`` and ``sealer`` may each be given as a function
    answering one, read every time it is used, for a plug-in whose keys are
    loaded after its routes are built. While ``enabled`` answers false, every
    route here and the MCP server answer 404."""

    def __init__(
        self,
        *,
        origin: str,
        sessions: Sessions | Callable[[], Sessions],
        sealer: Seals | Callable[[], Seals],
        sign_ins: McpSignIns,
        mcp_path: str = MCP_PATH,
        oauth_path: str = OAUTH_PATH,
        enabled: Callable[[], bool] = lambda: True,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.origin = origin.rstrip("/")
        self._sessions = sessions
        self._sealer = sealer
        self.sign_ins = sign_ins
        self.mcp_path = mcp_path.rstrip("/")
        self.oauth_path = oauth_path.rstrip("/")
        self.enabled = enabled
        self._clock = clock

    @property
    def sessions(self) -> Sessions:
        """The sessions the clients' are minted and checked by."""
        sessions = self._sessions
        return sessions if isinstance(sessions, Sessions) else sessions()

    @property
    def sealer(self) -> Seals:
        """What seals the registrations and codes handed out here."""
        sealer = self._sealer
        return sealer if isinstance(sealer, Seals) else sealer()

    # --- where things are -------------------------------------------------------

    @property
    def resource(self) -> str:
        """The MCP server's address, which is the protected resource."""
        return f"{self.origin}{self.mcp_path}"

    @property
    def resource_metadata_url(self) -> str:
        """Where the MCP server's protected resource metadata is (RFC 9728 §3.1)."""
        return f"{self.origin}{PROTECTED_RESOURCE_METADATA}{self.mcp_path}"

    @property
    def routes(self) -> list[BaseRoute]:
        """The metadata and the authorization server's routes, none of them
        in an OpenAPI document."""
        return [
            Route(AUTHORIZATION_SERVER_METADATA, self._authorization_server_metadata),
            Route(PROTECTED_RESOURCE_METADATA, self._protected_resource_metadata),
            Route(PROTECTED_RESOURCE_METADATA + "/{path:path}", self._protected_resource_metadata),
            Route(f"{self.oauth_path}/register", self._register, methods=["POST"]),
            Route(f"{self.oauth_path}/authorize", self._authorize, methods=["GET"]),
            Route(f"{self.oauth_path}/token", self._token, methods=["POST"]),
            Route(f"{self.oauth_path}/revoke", self._revoke, methods=["POST"]),
        ]

    def gate(self, app: ASGIApp) -> ASGIApp:
        """``app`` (the MCP server) behind :class:`McpGate`."""
        return McpGate(app, authorization=self)

    def _names_this_resource(self, presented: str | None) -> bool:
        """Whether an RFC 8707 ``resource``, when a client sends one, names
        this MCP server: a token for another resource is not this one's to issue."""
        return presented is None or presented.rstrip("/") == self.resource

    # --- metadata -----------------------------------------------------------------

    async def _authorization_server_metadata(self, request: Request) -> Response:
        """The plug-in as an authorization server (RFC 8414)."""
        if not self.enabled():
            return _not_found()
        base = f"{self.origin}{self.oauth_path}"
        return JSONResponse(
            {
                "issuer": self.origin,
                "authorization_endpoint": f"{base}/authorize",
                "token_endpoint": f"{base}/token",
                "registration_endpoint": f"{base}/register",
                "revocation_endpoint": f"{base}/revoke",
                "response_types_supported": ["code"],
                "grant_types_supported": sorted(_GRANT_TYPES),
                "code_challenge_methods_supported": ["S256"],
                "token_endpoint_auth_methods_supported": ["none"],
                "revocation_endpoint_auth_methods_supported": ["none"],
                "scopes_supported": [],
                "authorization_response_iss_parameter_supported": True,
            }
        )

    async def _protected_resource_metadata(self, request: Request) -> Response:
        """The MCP server as a protected resource (RFC 9728), at the
        well-known address with or without the server's path inserted."""
        if not self.enabled():
            return _not_found()
        return JSONResponse(
            {
                "resource": self.resource,
                "authorization_servers": [self.origin],
                "bearer_methods_supported": ["header"],
                "scopes_supported": [],
            }
        )

    # --- clients ------------------------------------------------------------------

    def _registered(self, client_id: str) -> tuple[list[str], str | None] | None:
        """The redirect URIs and name ``client_id`` was registered with, when
        it is a registration this server sealed."""
        if not client_id or len(client_id) > _LONGEST_CLIENT_ID:
            return None
        try:
            client = self.sealer.unseal(_CLIENT_ID, client_id)
        except Unsealable:
            return None
        redirect_uris, name = _texts(client.get("r")), client.get("n")
        if redirect_uris is None:
            return None
        return redirect_uris, (name.strip() or None) if isinstance(name, str) else None

    async def _register(self, request: Request) -> Response:
        """Register an MCP client: answer its ``client_id``, its registration
        sealed, keeping nothing."""
        if not self.enabled():
            return _not_found()
        raw = await _bounded_body(request)
        try:
            body = json.loads(raw) if raw else None
        except (ValueError, RecursionError):
            # Anything that is not a JSON document of reasonable depth.
            body = None
        if not isinstance(body, dict):
            return _error("invalid_client_metadata")
        redirect_uris = _texts(body.get("redirect_uris"))
        name = body.get("client_name")
        method = body.get("token_endpoint_auth_method")
        grant_types = body.get("grant_types") or []
        response_types = body.get("response_types") or []
        if (
            not redirect_uris
            or len(redirect_uris) > _MOST_REDIRECT_URIS
            or (
                name is not None and (not isinstance(name, str) or len(name) > _LONGEST_CLIENT_NAME)
            )
            or method not in (None, "none")
            or _texts(grant_types) is None
            or not _GRANT_TYPES.issuperset(grant_types)
            or _texts(response_types) is None
            or not {"code"}.issuperset(response_types)
        ):
            return _error("invalid_client_metadata")
        if not all(_redirect_kind(uri) for uri in redirect_uris):
            return _error("invalid_redirect_uri")
        client_id = self.sealer.seal(_CLIENT_ID, {"r": redirect_uris, "n": name})
        if len(client_id) > _LONGEST_CLIENT_ID:
            return _error("invalid_client_metadata")
        registered: dict[str, Any] = {
            "client_id": client_id,
            "client_id_issued_at": int(self._clock()),
            "redirect_uris": redirect_uris,
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        }
        if name is not None:
            registered["client_name"] = name
        return JSONResponse(registered, status_code=201, headers=_NO_STORE)

    # --- signing in ---------------------------------------------------------------

    async def _authorize(self, request: Request) -> Response:
        """Start an MCP client's sign-in: send the person to Initiative, and
        back to the client's ``redirect_uri`` with a code its
        ``code_challenge`` binds.

        A request naming no client this server registered, or a redirect URI
        the client did not register, is refused here and goes back nowhere."""
        if not self.enabled():
            return _not_found()
        query = request.query_params
        if any(len(query.get(name, "")) > most for name, most in _LONGEST_QUERY.items()):
            return _error("invalid_request")
        client_id = query.get("client_id", "")
        registered = self._registered(client_id)
        if registered is None:
            return _error("invalid_client")
        redirect_uris, name = registered
        redirect_uri = query.get("redirect_uri", "")
        if not any(_matches(uri, redirect_uri) for uri in redirect_uris):
            return _error("invalid_request")
        pending: dict[str, Any] = {
            "client": CLIENT,
            "redirect_uri": redirect_uri,
            "client_state": query.get("state"),
        }
        if query.get("response_type") != "code":
            return self._back_to_client(pending, {"error": "unsupported_response_type"})
        challenge = query.get("code_challenge", "")
        if query.get("code_challenge_method") != "S256" or not _CHALLENGE.fullmatch(challenge):
            return self._back_to_client(pending, {"error": "invalid_request"})
        if not self._names_this_resource(query.get("resource")):
            return self._back_to_client(pending, {"error": "invalid_target"})
        host = urlsplit(redirect_uri).hostname or ""
        pending |= {
            "challenge": challenge,
            "client_key": client_key(client_id),
            "mcp_client_name": name or host,
            "mcp_client_host": host,
        }
        return self.sign_ins.start(request, pending)

    @staticmethod
    def is_for_mcp_client(pending: Mapping[str, Any]) -> bool:
        """Whether a pending sign-in was started by an MCP client's authorize request."""
        return pending.get("client") == CLIENT and isinstance(pending.get("redirect_uri"), str)

    @classmethod
    def consent_params(cls, pending: Mapping[str, Any]) -> dict[str, str]:
        """What the plug-in adds to its authorize request to Initiative for
        ``pending``: an MCP client's name and the host it returns to, which
        Initiative's consent page shows; nothing for any other sign-in."""
        if not cls.is_for_mcp_client(pending):
            return {}
        return {key: str(pending[key]) for key in ("mcp_client_name", "mcp_client_host")}

    def signed_in(self, pending: Mapping[str, Any], *, renewal: str) -> RedirectResponse:
        """Send the browser back to the MCP client with a code for the
        sign-in ``renewal`` starts. The plug-in clears its pending sign-in on
        the answer."""
        code = self.sealer.seal(
            _CODE,
            {
                "jti": secrets.token_urlsafe(16),
                "renewal": renewal,
                "challenge": str(pending["challenge"]),
                "redirect_uri": str(pending["redirect_uri"]),
                "client_key": str(pending["client_key"]),
            },
        )
        return self._back_to_client(pending, {"code": code})

    def refused(
        self,
        pending: Mapping[str, Any],
        error: OAuthRefusal = "access_denied",
        description: str | None = None,
    ) -> RedirectResponse:
        """Send the browser back to the MCP client saying the person could
        not sign in. The plug-in clears its pending sign-in on the answer."""
        params = {"error": error}
        if description is not None:
            params["error_description"] = description
        return self._back_to_client(pending, params)

    def _back_to_client(
        self, pending: Mapping[str, Any], params: Mapping[str, str]
    ) -> RedirectResponse:
        """Send the browser to the MCP client's redirect URI with ``params``,
        its own ``state`` and this server as the answer's issuer (RFC 9207)."""
        redirect_uri = str(pending["redirect_uri"])
        query = dict(params) | {"iss": self.origin}
        if pending.get("client_state") is not None:
            query["state"] = str(pending["client_state"])
        separator = "&" if "?" in redirect_uri else "?"
        return RedirectResponse(
            f"{redirect_uri}{separator}{urlencode(query)}", status_code=303, headers=_NO_STORE
        )

    # --- tokens -------------------------------------------------------------------

    async def _token(self, request: Request) -> Response:
        """Spend a code or a refresh token, and answer an access token and the
        refresh token that follows it."""
        if not self.enabled():
            return _not_found()
        form = await _form(request)
        if form is None:
            return _error("invalid_request")
        client_id = form.get("client_id", "")
        if self._registered(client_id) is None:
            return _error("invalid_client", 401)
        if not self._names_this_resource(form.get("resource")):
            return _error("invalid_target")
        key = client_key(client_id)
        user_agent = (request.headers.get("user-agent") or "")[:USER_AGENT_LIMIT] or None
        grant_type = form.get("grant_type")
        if grant_type == "refresh_token":
            refresh_token = form.get("refresh_token", "")
            if not refresh_token:
                return _error("invalid_request")
            return await self._renewed(refresh_token, key, user_agent)
        if grant_type != "authorization_code":
            return _error("unsupported_grant_type")
        verifier = form.get("code_verifier", "")
        if not _VERIFIER.fullmatch(verifier):
            return _error("invalid_request")
        try:
            sealed = self.sealer.unseal(_CODE, form.get("code", ""), max_age=CODE_LIFETIME)
            jti, renewal = str(sealed["jti"]), str(sealed["renewal"])
            challenge, made_for = str(sealed["challenge"]), str(sealed["client_key"])
            redirect_uri = str(sealed["redirect_uri"])
        except (Unsealable, KeyError, TypeError, ValueError):
            return _error("invalid_grant")
        until = int(self._clock()) + CODE_LIFETIME
        if not await self.sign_ins.spend(f"mcp-code:{jti}", until=until):
            return _error("invalid_grant")
        if not (
            _same(_s256(verifier), challenge)
            and _same(key, made_for)
            and _same(form.get("redirect_uri", ""), redirect_uri)
        ):
            await self.sign_ins.end(renewal, misused=True)
            return _error("invalid_grant")
        return await self._renewed(renewal, key, user_agent)

    async def _renewed(self, renewal: str, key: str, user_agent: str | None) -> Response:
        try:
            admitted = await self.sign_ins.renew(renewal, client_key=key, user_agent=user_agent)
        except SignInEnded:
            return _error("invalid_grant")
        except RenewalUnavailable:
            return _error("temporarily_unavailable", 503)
        if not admitted.places:
            return _error("invalid_grant")
        access_token = self.sessions.mint(
            *admitted.places, via="mcp", not_after=admitted.expires_at, extra=admitted.extra
        )
        expires = whole_number(json_segment(access_token.split(".")[1]).get("exp")) or 0
        return JSONResponse(
            {
                "access_token": access_token,
                "token_type": "Bearer",
                "expires_in": max(0, expires - int(self._clock())),
                "refresh_token": admitted.renewal,
            },
            headers=_NO_STORE,
        )

    async def _revoke(self, request: Request) -> Response:
        """End the sign-in a refresh token belongs to (RFC 7009). An access
        token, or a token this server does not know, is answered the same way
        and ends nothing: an access token lasts only minutes."""
        if not self.enabled():
            return _not_found()
        token = (await _form(request) or {}).get("token")
        if token:
            await self.sign_ins.end(token, misused=False)
        return Response(status_code=200, headers=_NO_STORE)


class McpGate:
    """Admits a request to the MCP server only with an MCP client's session
    as a Bearer token, and answers any other 401 naming where the client
    learns how to sign in (RFC 9728 §5.1). Answers 404 while the authorization
    server is not enabled."""

    def __init__(self, app: ASGIApp, *, authorization: McpAuthorization) -> None:
        self.app = app
        self.authorization = authorization

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "websocket":
            # The MCP server answers over HTTP only.
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if not self.authorization.enabled():
            await _answer(send, 404, b'{"detail":"Not Found"}', [])
            return
        presented = [
            value.decode("latin-1") for key, value in scope["headers"] if key == b"authorization"
        ]
        if not presented:
            await self._refuse(send, presented=False)
            return
        if len(presented) > 1:
            await self._refuse(send, presented=True)
            return
        authorization = presented[0]
        scheme, _, token = authorization.partition(" ")
        try:
            session = (
                self.authorization.sessions.verify_places(token.strip())
                if scheme.lower() == "bearer"
                else None
            )
        except SessionRefused:
            session = None
        if session is None or session.via != CLIENT:
            await self._refuse(send, presented=True)
            return
        # The one Authorization checked here is the one a tool's call carries.
        state = {**scope.get("state", {}), VERIFIED_AUTHORIZATION: authorization}
        await self.app({**scope, "state": state}, receive, send)

    async def _refuse(self, send: Send, *, presented: bool) -> None:
        challenge = f'Bearer resource_metadata="{self.authorization.resource_metadata_url}"'
        if presented:
            challenge += ', error="invalid_token"'
        await _answer(
            send,
            401,
            b'{"detail":"NOT_AUTHENTICATED"}',
            [(b"www-authenticate", challenge.encode())],
        )


async def _answer(
    send: Send, status: int, body: bytes, headers: Iterable[tuple[bytes, bytes]]
) -> None:
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"cache-control", b"no-store"),
                *headers,
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
