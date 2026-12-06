"""Verifying the tokens Initiative signs when it reaches the plug-in.

Every kind is an EdDSA JWT (RFC 8037) signed with the deployment's Ed25519 key
and published in its JWKS at ``/api/v1/plugin-platform/jwks.json``:

* the **context token**, on every call to the plug-in. Scope ``endpoint`` is a
  call to one endpoint (``endpoint_id``); scope ``lifecycle`` a call to one hook
  (``hook``). A call another plug-in made through Initiative also names that
  plug-in (``act.sub``), whose behalf it is on (``actor``, with ``member`` for
  a member) and the initiative it is narrowed to. A call one of the plug-in's
  actions made names the reader (``viewer``) and the item (``subject``);
* the **handoff token**, when a member opens one of the plug-in's pages: the
  member, the page, the initiative it was opened in, for one use;
* the **ID token** from Sign in with Initiative, from the deployment's own
  address, for the plug-in's ``client_id``: the sign-in, and every community
  where the person may open the plug-in, each with the places in it (the
  community as a whole, an initiative) and a handoff's claims for each.

Each is checked the same way, in this order, and refused at the first check
that fails with a :data:`TokenRefusal` code: the header's ``typ`` and ``alg``,
the key, the signature, the audience, the issuer, ``exp`` and ``iat`` against
the clock with :data:`TOKEN_LEEWAY_SECONDS`, then the claims. A deployment
configured without a key id publishes its key without a ``kid`` and signs
without one: such a token is checked against every published key. Every
edition of the SDK gives the same code for the same token
(``conformance/tokens.json``).

Each token is for one use. :class:`SpentTokens` records a token's ``jti`` until
:func:`spent_until`; the server spends every token it takes.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol
from urllib.parse import urljoin

import httpx2
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from initiative_plugin_sdk._jws import b64url_decode, json_segment, text, whole_number

logger = logging.getLogger(__name__)

#: Where the deployment publishes its verification keys.
JWKS_PATH = "/api/v1/plugin-platform/jwks.json"
#: How long a fetched key set is reused before a refetch is considered.
JWKS_CACHE_SECONDS = 300
#: The least time between two fetches of a key set that a miss, a signature
#: that did not verify, or a failed fetch may start.
JWKS_REFETCH_SECONDS = 30
#: How long one fetch of a key set may take.
JWKS_TIMEOUT_SECONDS = 10.0
#: The clock skew a token's ``exp`` and ``iat`` are allowed.
TOKEN_LEEWAY_SECONDS = 30
#: How long past its ``exp`` a spent token's ``jti`` is kept: longer than the
#: leeway it is still accepted for, with room for clocks that disagree.
SPENT_TOKEN_MARGIN_SECONDS = 300

#: The ``iss`` every token from Initiative carries.
INITIATIVE_ISSUER = "initiative"
#: ``typ`` on a call to an endpoint or a hook (RFC 8725 §3.11).
CONTEXT_TOKEN_TYPE = "initiative-context+jwt"
#: ``typ`` on a page handoff.
HANDOFF_TOKEN_TYPE = "initiative-handoff+jwt"
#: ``typ`` on an ID token from Sign in with Initiative.
ID_TOKEN_TYPE = "JWT"

#: Where a community stands. Anything but ``active`` means it is paused.
COMMUNITY_STATUSES = frozenset({"active", "read_only", "suspended", "on_hold", "deleted"})
#: Whose behalf another plug-in's call is on.
ACTOR_KINDS = frozenset({"installation", "member"})
#: The kinds of item an action runs on.
ITEM_KINDS = frozenset({"task", "calendar_event", "post"})

TokenRefusal = Literal[
    "malformed",
    "type",
    "algorithm",
    "keys_unavailable",
    "key",
    "signature",
    "audience",
    "issuer",
    "expired",
    "not_yet_valid",
    "claims",
    "replayed",
]


class TokenRefused(Exception):
    """A token was refused. ``code`` names the first check that failed:

    ``malformed`` (not a JWS of JSON), ``type`` (another kind's ``typ``),
    ``algorithm`` (not ``EdDSA``), ``keys_unavailable`` (the key set could not
    be fetched and none is held), ``key`` (no published key has its ``kid``),
    ``signature``, ``audience``, ``issuer``, ``expired``, ``not_yet_valid``,
    ``claims`` (a claim missing, unknown or in a shape Initiative never
    sends), ``replayed`` (its ``jti`` was already spent)."""

    def __init__(self, message: str, code: TokenRefusal = "claims") -> None:
        super().__init__(message)
        self.code: TokenRefusal = code


def audience_for(public_id: str) -> str:
    """The audience a token for ``public_id`` names."""
    return f"initiative-plugin:{public_id}"


def spent_until(exp: int) -> int:
    """Until when, in seconds since the epoch, a token's ``jti`` is kept once spent."""
    return exp + TOKEN_LEEWAY_SECONDS + SPENT_TOKEN_MARGIN_SECONDS


# --------------------------------------------------------------------------
# Claims


@dataclass(frozen=True, kw_only=True)
class TokenClaims:
    """What every token from Initiative carries."""

    jti: str
    exp: int
    iat: int | None
    #: The community, by the reference the plug-in knows it by: stable across
    #: uninstall and reinstall until the community erases the plug-in's data,
    #: so it is what the plug-in's own rows key on.
    community_ref: str
    #: The installation; a reinstall changes it, so never key anything on it.
    plugin_install_id: int | None
    #: Where the community stands now.
    community_status: str
    #: The verified claims, whole.
    raw: Mapping[str, Any] = field(repr=False)


@dataclass(frozen=True)
class ItemRef:
    """An item on Initiative: its kind and id."""

    type: str
    id: int


@dataclass(frozen=True, kw_only=True)
class ContextClaims(TokenClaims):
    """A context or lifecycle token's claims."""

    scope: Literal["endpoint", "lifecycle"]
    #: The endpoint a context token was minted for.
    endpoint_id: str | None
    #: The hook a lifecycle token was minted for.
    hook: str | None
    #: Connection id → the handle to ask Initiative for its access token with.
    connection_refs: Mapping[str, str]
    #: The plug-in that made the call through Initiative (``act.sub``).
    caller: str | None
    #: Whose behalf another plug-in's call is on: ``installation`` or ``member``.
    actor: str | None
    #: On a ``member`` call: the member.
    member: str | None
    #: The initiative the caller's token is narrowed to.
    initiative_id: int | None
    #: On an action's call: the reader who ran it.
    viewer: str | None
    #: On an action's call: the item it was run on.
    subject: ItemRef | None


@dataclass(frozen=True, kw_only=True)
class HandoffClaims(TokenClaims):
    """A page handoff's claims."""

    #: The member who opened the page (``sub``).
    member: str
    #: The page (``surface_id``).
    page: str
    #: The initiative it was opened in; ``None`` for the whole community.
    initiative_id: int | None
    community_admin: bool
    initiative_moderator: bool
    #: The plug-in's permissions the member holds where the page was opened.
    permissions: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class SignInPlace:
    """A place in a community where the person may open the plug-in: the
    community as a whole, or one initiative in it."""

    #: The initiative; ``None`` for the whole community.
    initiative_id: int | None
    initiative_name: str | None
    initiative_moderator: bool
    #: The plug-in's permissions the member holds there.
    permissions: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class SignInCommunity:
    """A community where the person may open the plug-in. With one of its
    places, it says what a handoff for that place says."""

    #: The person, by the community's own reference for them (a handoff's ``sub``).
    member: str
    community_ref: str
    community_name: str
    community_status: str
    #: The installation; a reinstall changes it, so never key anything on it.
    plugin_install_id: int | None
    #: The page they land in (``surface_id``).
    page: str
    community_admin: bool
    #: Never empty.
    places: tuple[SignInPlace, ...]


@dataclass(frozen=True, kw_only=True)
class IdTokenClaims:
    """An ID token's claims: the sign-in, and every community where the
    person may open the plug-in. Nothing names the person across communities."""

    jti: str
    exp: int
    iat: int | None
    #: The sign-in (``sub``): fresh for each sign-in, the same on each of its renewals.
    sign_in: str
    #: The ``nonce`` the sign-in was started with; absent on a renewal.
    nonce: str | None
    #: When the member signed in to Initiative.
    auth_time: int | None
    #: Never empty.
    communities: tuple[SignInCommunity, ...]
    #: The verified claims, whole.
    raw: Mapping[str, Any] = field(repr=False)


# --------------------------------------------------------------------------
# Spent tokens


class SpentTokens(Protocol):
    """Where the plug-in records the tokens it has taken, so none is taken twice.

    A plug-in run as more than one replica gives every replica the same
    store, such as a table with a unique ``jti``
    (``INSERT … ON CONFLICT DO NOTHING``). ``community_ref`` is the community
    the token is for, so a store may keep each community's apart."""

    async def spend(self, jti: str, until: int, *, community_ref: str) -> bool:
        """Record ``jti`` as spent until ``until`` (seconds since the epoch)
        when it is not already, answering whether it was not. Whether it was
        spent and the recording are one step."""
        ...


class MemorySpentTokens:
    """A :class:`SpentTokens` held in this process: enough for one replica."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._spent: dict[str, int] = {}

    async def spend(self, jti: str, until: int, *, community_ref: str = "") -> bool:
        now = int(self._clock())
        for held in [held for held, expires in self._spent.items() if expires < now]:
            del self._spent[held]
        if jti in self._spent:
            return False
        self._spent[jti] = until
        return True


# --------------------------------------------------------------------------
# Keys


@dataclass
class _PublishedKey:
    kid: str | None
    key: Ed25519PublicKey


@dataclass
class _Entry:
    keys: list[_PublishedKey] | None = None
    fetched_at: float = 0.0
    attempted_at: float = 0.0
    inflight: asyncio.Future[list[_PublishedKey] | None] | None = None


class JwksCache:
    """Fetches and caches a deployment's published verification keys.

    A set is reused for :data:`JWKS_CACHE_SECONDS`. A ``kid`` it lacks, or a
    signature none of its keys verifies, fetches it again, but never sooner
    than :data:`JWKS_REFETCH_SECONDS` after the last fetch, so a stream of
    tokens naming keys that do not exist can neither keep it busy nor keep
    the real key out. A fetch that fails keeps the set already held and is
    not tried again inside that window either. Callers asking at once share
    one fetch."""

    def __init__(
        self,
        http: httpx2.AsyncClient | None = None,
        *,
        clock: Callable[[], float] = time.time,
        cache_seconds: float = JWKS_CACHE_SECONDS,
        path: str = JWKS_PATH,
        timeout: float = JWKS_TIMEOUT_SECONDS,
    ) -> None:
        self._http = http
        self._clock = clock
        self._cache_seconds = cache_seconds
        self._path = path
        self._timeout = timeout
        self._entries: dict[str, _Entry] = {}

    def _document(self, base_url: str) -> str:
        return urljoin(base_url, self._path)

    async def keys_for(self, base_url: str, kid: str | None) -> list[Ed25519PublicKey]:
        """The keys a token naming ``kid`` may be signed with: the one published
        under it, or, for a token naming none, every key. Never empty."""
        document = self._document(base_url)
        entry = self._entries.get(document)
        if (
            entry
            and entry.keys is not None
            and self._clock() - entry.fetched_at < self._cache_seconds
        ):
            held = _select(entry.keys, kid)
            if held:
                return held
        keys = await self._fetch_soon(document)
        found = _select(keys or [], kid)
        if found:
            return found
        if keys is None:
            raise TokenRefused(f"{document} could not be fetched", "keys_unavailable")
        if not keys:
            raise TokenRefused(f"{document} published no keys", "key")
        raise TokenRefused(f"no verification key published for kid {kid or '(none)'}", "key")

    async def refresh(self, base_url: str) -> bool:
        """Fetch the set again when the last fetch was at least
        :data:`JWKS_REFETCH_SECONDS` ago, answering whether a newer set is held."""
        document = self._document(base_url)
        before = self._entries.get(document)
        fetched_before = before.fetched_at if before else None
        await self._fetch_soon(document)
        after = self._entries.get(document)
        return after is not None and after.fetched_at != fetched_before

    async def _fetch_soon(self, document: str) -> list[_PublishedKey] | None:
        entry = self._entries.get(document)
        if entry is not None and entry.inflight is not None:
            return await asyncio.shield(entry.inflight)
        now = self._clock()
        if entry is not None and now - entry.attempted_at < JWKS_REFETCH_SECONDS:
            return entry.keys
        if entry is None:
            entry = self._entries[document] = _Entry()
        entry.attempted_at = now
        future: asyncio.Future[list[_PublishedKey] | None] = (
            asyncio.get_running_loop().create_future()
        )
        entry.inflight = future
        try:
            entry.keys = await self._load(document)
            entry.fetched_at = now
        except Exception as exc:  # noqa: BLE001 - any failure keeps what is held
            # The deployment's key rarely changes, and refusing every call while
            # its key set is briefly unreachable helps nobody.
            logger.warning("could not fetch Initiative's keys from %s: %s", document, exc)
        finally:
            entry.inflight = None
            future.set_result(entry.keys)
        return entry.keys

    async def _load(self, document: str) -> list[_PublishedKey]:
        if self._http is None:
            async with httpx2.AsyncClient(timeout=self._timeout) as http:
                response = await http.get(document)
        else:
            response = await self._http.get(document, timeout=self._timeout)
        if response.status_code == 404:
            return []
        if response.is_error:
            raise TokenRefused(f"jwks fetch failed with {response.status_code}", "keys_unavailable")
        document_body = response.json()
        keys: list[_PublishedKey] = []
        for jwk in document_body.get("keys", []) if isinstance(document_body, dict) else []:
            if not isinstance(jwk, dict) or jwk.get("kty") != "OKP" or jwk.get("crv") != "Ed25519":
                continue
            x = text(jwk.get("x"))
            if x is None:
                continue
            try:
                key = Ed25519PublicKey.from_public_bytes(b64url_decode(x))
            except ValueError:
                continue
            keys.append(_PublishedKey(text(jwk.get("kid")), key))
        return keys


def _select(keys: list[_PublishedKey], kid: str | None) -> list[Ed25519PublicKey]:
    return [published.key for published in keys if kid is None or published.kid == kid]


# --------------------------------------------------------------------------
# Verifying


class TokenVerifier:
    """Verifies Initiative's tokens for one plug-in on one deployment.

    ``base_url`` is the deployment as the plug-in reaches it (its origin or
    its API base): where its keys are read."""

    def __init__(
        self,
        *,
        public_id: str,
        base_url: str,
        jwks: JwksCache | None = None,
        clock: Callable[[], float] = time.time,
        leeway: int = TOKEN_LEEWAY_SECONDS,
    ) -> None:
        if not public_id:
            raise ValueError("public_id is the plug-in's public id")
        self.public_id = public_id
        self.base_url = base_url
        self.jwks = jwks or JwksCache(clock=clock)
        self._clock = clock
        self._leeway = leeway

    async def context(self, token: str) -> ContextClaims:
        """A context or lifecycle token's claims."""
        payload, base = await self._verify(token, CONTEXT_TOKEN_TYPE, audience_for(self.public_id))
        return _context_claims(payload, base)

    async def lifecycle(self, token: str, *, hook: str) -> ContextClaims:
        """A lifecycle token's claims, minted for ``hook``: a token for one hook
        is not taken for another, and a hook is Initiative's own call."""
        claims = await self.context(token)
        if claims.scope != "lifecycle":
            raise TokenRefused(f"not a lifecycle token (scope {claims.scope})")
        if claims.hook != hook:
            raise TokenRefused(f"token is for hook {claims.hook}, not {hook}")
        if "act" in claims.raw or "viewer" in claims.raw:
            raise TokenRefused(
                "a hook is Initiative's own call, not another plug-in's or an action's"
            )
        return claims

    async def handoff(self, token: str) -> HandoffClaims:
        """A page handoff's claims. Spend its ``jti`` before taking it."""
        payload, base = await self._verify(token, HANDOFF_TOKEN_TYPE, audience_for(self.public_id))
        return HandoffClaims(
            **base, **_member_and_page(payload, "handoff token"), **_place(payload)
        )

    async def id_token(self, token: str, *, issuer: str, nonce: str | None = None) -> IdTokenClaims:
        """An ID token from Sign in with Initiative. ``issuer`` is the
        deployment's public address, and the audience is the plug-in's public
        id, its ``client_id`` (OpenID Connect Core §2): a handoff is not an ID
        token, nor an ID token a handoff. With ``nonce``, the token must carry it.

        Each community, with each of its places, is checked as a handoff for
        that place is (``conformance/id-token.json``)."""
        payload, envelope = await self._envelope(
            token, ID_TOKEN_TYPE, self.public_id, issuer=issuer
        )
        sign_in = text(payload.get("sub"))
        if sign_in is None:
            raise TokenRefused("ID token names no sign-in")
        communities = payload.get("communities")
        if not isinstance(communities, list) or not communities:
            raise TokenRefused("ID token names no community")
        if nonce is not None and payload.get("nonce") != nonce:
            raise TokenRefused("ID token does not carry this sign-in's nonce")
        return IdTokenClaims(
            **envelope,
            sign_in=sign_in,
            nonce=text(payload.get("nonce")),
            auth_time=whole_number(payload.get("auth_time")),
            communities=tuple(_sign_in_community(community) for community in communities),
        )

    async def _verify(
        self, token: str, typ: str, audience: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """A context token's or a handoff's payload, and the claims every one
        of them carries: the envelope and the community it is for."""
        payload, envelope = await self._envelope(token, typ, audience, issuer=INITIATIVE_ISSUER)
        return payload, {**envelope, **_community(payload)}

    async def _envelope(
        self, token: str, typ: str, audience: str, *, issuer: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        parts = token.split(".") if isinstance(token, str) else []
        if len(parts) != 3:
            raise TokenRefused("not a JWT", "malformed")
        raw_header, raw_payload, raw_signature = parts
        try:
            header = json_segment(raw_header)
            payload = json_segment(raw_payload)
        except ValueError:
            raise TokenRefused("not a JWT", "malformed") from None
        if not isinstance(header, dict) or not isinstance(payload, dict):
            raise TokenRefused("not a JWT", "malformed")
        if header.get("typ") != typ:
            raise TokenRefused(f"token is typed {header.get('typ')}, not {typ}", "type")
        if header.get("alg") != "EdDSA":
            raise TokenRefused(f"unexpected algorithm {header.get('alg')}", "algorithm")
        kid = header.get("kid")
        if kid is not None and text(kid) is None:
            raise TokenRefused("token names no key", "malformed")

        try:
            signature = b64url_decode(raw_signature)
        except ValueError:
            signature = b""
        signing_input = f"{raw_header}.{raw_payload}".encode("ascii", errors="replace")

        def verifies(keys: list[Ed25519PublicKey]) -> bool:
            for key in keys:
                try:
                    key.verify(signature, signing_input)
                    return True
                except InvalidSignature:
                    continue
            return False

        if not verifies(await self.jwks.keys_for(self.base_url, kid)):
            # A deployment that rotated its key without a key id signs with a
            # key the held set lacks: look once more, no sooner than allowed.
            fetched = await self.jwks.refresh(self.base_url)
            if not fetched or not verifies(await self.jwks.keys_for(self.base_url, kid)):
                raise TokenRefused("signature did not verify", "signature")

        if payload.get("aud") != audience:
            raise TokenRefused(f"token is for {payload.get('aud')}, not {audience}", "audience")
        if payload.get("iss") != issuer:
            raise TokenRefused(f"token is from {payload.get('iss')}, not {issuer}", "issuer")

        now = int(self._clock())
        exp = whole_number(payload.get("exp"))
        if exp is None:
            raise TokenRefused("token carries no exp")
        if exp + self._leeway < now:
            raise TokenRefused("token has expired", "expired")
        iat = None
        if "iat" in payload:
            iat = whole_number(payload["iat"])
            if iat is None:
                raise TokenRefused("iat is not a time")
            if iat - self._leeway > now:
                raise TokenRefused("token is not valid yet", "not_yet_valid")
        jti = text(payload.get("jti"))
        if jti is None:
            raise TokenRefused("token carries no jti")
        return payload, {"jti": jti, "exp": exp, "iat": iat, "raw": payload}


def _community(claims: Mapping[str, Any]) -> dict[str, Any]:
    """The community a token, or an ID token's entry, names, and where it stands."""
    community_ref = text(claims.get("community_ref"))
    if community_ref is None:
        raise TokenRefused("token names no community")
    if "plugin_install_id" in claims and whole_number(claims["plugin_install_id"]) is None:
        raise TokenRefused("plugin_install_id is not an install")
    status = claims.get("community_status")
    if status not in COMMUNITY_STATUSES:
        raise TokenRefused(f"unknown community status {status}")
    return {
        "community_ref": community_ref,
        "plugin_install_id": whole_number(claims.get("plugin_install_id")),
        "community_status": status,
    }


def _context_claims(payload: dict[str, Any], base: dict[str, Any]) -> ContextClaims:
    scope = payload.get("scope")
    if scope not in ("endpoint", "lifecycle"):
        raise TokenRefused(f"not a context token (scope {scope})")
    act = payload.get("act")
    caller = None
    if "act" in payload:
        caller = text(act.get("sub")) if isinstance(act, dict) else None
        if caller is None:
            raise TokenRefused("act names no calling plug-in")
    actor = payload.get("actor")
    member = payload.get("member")
    if caller is None and ("actor" in payload or "member" in payload):
        raise TokenRefused("an actor without a calling plug-in")
    if caller is not None and "actor" not in payload:
        raise TokenRefused("a call from another plug-in names no actor")
    if "actor" in payload and actor not in ACTOR_KINDS:
        raise TokenRefused(f"unknown actor {actor}")
    if actor == "member" and text(member) is None:
        raise TokenRefused("a member call names no member")
    initiative_id = None
    if "initiative_id" in payload:
        initiative_id = whole_number(payload["initiative_id"])
        if initiative_id is None or initiative_id <= 0:
            raise TokenRefused("initiative_id is not an initiative")
    if ("viewer" in payload) != ("subject" in payload):
        raise TokenRefused("an action call names both its viewer and its item")
    if caller is not None and "viewer" in payload:
        raise TokenRefused("an action call is Initiative's own, not another plug-in's")
    viewer = None
    subject = None
    if "viewer" in payload:
        viewer = text(payload["viewer"])
        if viewer is None:
            raise TokenRefused("viewer names no member")
        raw_subject = payload["subject"]
        subject_id = whole_number(raw_subject.get("id")) if isinstance(raw_subject, dict) else None
        if (
            not isinstance(raw_subject, dict)
            or raw_subject.get("type") not in ITEM_KINDS
            or subject_id is None
            or subject_id <= 0
        ):
            raise TokenRefused("subject is not an item")
        subject = ItemRef(raw_subject["type"], subject_id)
    refs = payload.get("connection_refs")
    connection_refs = (
        {key: value for key, value in refs.items() if isinstance(value, str)}
        if isinstance(refs, dict)
        else {}
    )
    return ContextClaims(
        **base,
        scope=scope,
        endpoint_id=text(payload.get("endpoint_id")),
        hook=text(payload.get("hook")),
        connection_refs=connection_refs,
        caller=caller,
        actor=actor if caller is not None else None,
        member=text(member) if actor == "member" else None,
        initiative_id=initiative_id,
        viewer=viewer,
        subject=subject,
    )


def _member_and_page(claims: Mapping[str, Any], kind: str) -> dict[str, Any]:
    """Who opens the page, which page, and whether they administer the community."""
    member = text(claims.get("sub"))
    if member is None:
        raise TokenRefused(f"{kind} names no member")
    page = text(claims.get("surface_id"))
    if page is None:
        raise TokenRefused(f"{kind} names no page")
    return {
        "member": member,
        "page": page,
        "community_admin": claims.get("community_admin") is True,
    }


def _place(claims: Mapping[str, Any]) -> dict[str, Any]:
    """Where the page opens: the initiative, or the whole community, and what
    the member may do there."""
    initiative_id = None
    if "initiative_id" in claims:
        initiative_id = whole_number(claims["initiative_id"])
        if initiative_id is None or initiative_id <= 0:
            raise TokenRefused("initiative_id is not an initiative")
    permissions = claims.get("permissions")
    return {
        "initiative_id": initiative_id,
        "initiative_moderator": claims.get("initiative_moderator") is True,
        "permissions": tuple(p for p in permissions if isinstance(p, str))
        if isinstance(permissions, list)
        else (),
    }


def _sign_in_community(community: object) -> SignInCommunity:
    if not isinstance(community, dict):
        raise TokenRefused("a community in the ID token is not one")
    name = text(community.get("community_name"))
    if name is None:
        raise TokenRefused("a community in the ID token has no name")
    places = community.get("places")
    if not isinstance(places, list) or not places:
        raise TokenRefused("a community in the ID token names no place")
    return SignInCommunity(
        **_community(community),
        **_member_and_page(community, "ID token"),
        community_name=name,
        places=tuple(_sign_in_place(place) for place in places),
    )


def _sign_in_place(place: object) -> SignInPlace:
    if not isinstance(place, dict):
        raise TokenRefused("a place in the ID token is not one")
    if "initiative_moderator" in place and "initiative_id" not in place:
        raise TokenRefused("a place for the whole community names an initiative's moderator")
    return SignInPlace(**_place(place), initiative_name=text(place.get("initiative_name")))
