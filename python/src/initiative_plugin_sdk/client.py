"""Initiative, as a plug-in reaches it.

A plug-in authenticates with its own key (``private_key_jwt``, RFC 7523) at
``POST {base_url}/plugin-platform/oauth/token`` and acts with one of two tokens:

* an **installation token** (``client_credentials`` with ``installation``),
  acting as the community that installed the plug-in, with the scopes it
  granted;
* a **member token** (the JWT-bearer grant, RFC 7523 §2.1), acting for one
  member, within what that member consented to.

Either can be narrowed to one initiative the plug-in is placed in (RFC 8707)
and to fewer scopes. :meth:`Initiative.as_installation` and
:meth:`Initiative.as_member` each give a :class:`Client` acting that way.

The assertion is addressed to Initiative's **public** token endpoint
(``public_base_url``): Initiative takes it only so, while the plug-in may
reach Initiative at a private address (``base_url``).

Tokens are opaque and never read. Each is cached until 30 seconds before it
expires, callers asking at once share one request, expired tokens are dropped,
and a call answered 401 is sent once more on a fresh token. A call needing a
scope the token does not hold fails before it is sent (:class:`MissingScope`).

Initiative refusing is told apart from Initiative not answering
(``conformance/token-endpoint.json``):

* :class:`InitiativeRefused` is the token endpoint saying no (``invalid_grant``
  for an uninstall, ``invalid_target`` for an initiative the plug-in was
  removed from, ``invalid_client``…): it stays no however often it is asked.
  :class:`ConsentRequired` is a member's consent;
* :class:`InitiativeApiError` is the API answering with an error status;
  :attr:`~InitiativeApiError.retryable` says whether it may pass;
* :class:`InitiativeUnavailable` is a request that failed, timed out or was
  redirected, or a token endpoint answering 408, 429 or 5xx: the same request
  may succeed later.

Every request gives up after :data:`REQUEST_TIMEOUT_SECONDS`. The HTTP client
keeps no cookies, so nothing an answer sets can ride into another
installation's call.
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import Callable, Container, Iterable, Mapping
from dataclasses import dataclass, field, replace
from http.cookiejar import CookieJar, DefaultCookiePolicy
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import quote, urlencode, urljoin, urlsplit

import httpx2

from initiative_plugin_sdk._inflight import share
from initiative_plugin_sdk._jws import text, whole_number
from initiative_plugin_sdk.keys import SigningKey, sign_jwt
from initiative_plugin_sdk.statements import EntitlementStatements, Statement

if TYPE_CHECKING:
    from initiative_plugin_sdk.api.models import InvalidField
    from initiative_plugin_sdk.api.operations import PluginApi
    from initiative_plugin_sdk.sign_in import SignIn

#: How long a request to Initiative may take, by default.
REQUEST_TIMEOUT_SECONDS = 10.0
#: The token endpoint's path under the API base.
TOKEN_PATH = "/plugin-platform/oauth/token"
#: How long an assertion is good for.
ASSERTION_LIFETIME_SECONDS = 60
#: A cached token is renewed this long before it expires.
TOKEN_EXPIRY_SKEW_SECONDS = 30

CLIENT_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
JWT_BEARER_GRANT = "urn:ietf:params:oauth:grant-type:jwt-bearer"
#: Community routes are ``/c/{community}/…``; with a plug-in's token the
#: community is the token's, so the client writes ``0``.
COMMUNITY_PREFIX = "/c/0"

InstallLevel = Literal["moderator", "community_admin"]


# --------------------------------------------------------------------------
# Errors


class InitiativeRefused(Exception):
    """The token endpoint refused (RFC 6749 §5.2): ``error`` is its code."""

    def __init__(self, error: str, description: str | None, status: int) -> None:
        super().__init__(f"{error}: {description}" if description else error)
        self.error = error
        self.description = description
        self.status = status


class ConsentRequired(InitiativeRefused):
    """The member has not consented to this purpose, or can no longer be acted for."""

    def __init__(self, description: str | None, status: int) -> None:
        super().__init__("consent_required", description, status)


class InitiativeApiError(Exception):
    """A call to Initiative answered with an error status: the ``code`` a
    program reads, the ``detail`` a person does and the ``params`` it was
    filled in with, and in ``errors`` each field at fault, where it carried
    them."""

    def __init__(
        self,
        status: int,
        code: str | None,
        detail: str | None = None,
        params: dict[str, str | int] | None = None,
        errors: list[InvalidField] | None = None,
    ) -> None:
        said = (f" {code}" if code else "") + (f": {detail}" if detail else "")
        super().__init__(f"Initiative answered {status}{said}")
        self.status = status
        self.code = code
        self.detail = detail
        self.params = params
        self.errors = errors

    @classmethod
    def of(cls, status: int, body: object) -> InitiativeApiError:
        """The refusal an error answer's ``body`` (RFC 9457) holds."""
        told = body if isinstance(body, dict) else {}
        code, detail = told.get("code"), told.get("detail")
        params, errors = told.get("params"), told.get("errors")
        return cls(
            status,
            code if isinstance(code, str) else None,
            detail if isinstance(detail, str) else None,
            params if isinstance(params, dict) else None,
            errors if isinstance(errors, list) else None,
        )

    @property
    def retryable(self) -> bool:
        """Whether the call may succeed later as it is: a timeout, a rate limit or a server error."""
        return _unavailable_status(self.status)


class InitiativeUnavailable(Exception):
    """Initiative could not be asked: the request failed, timed out or was
    redirected, or the token endpoint answered 408, 429 or 5xx. ``status`` is
    ``None`` when there was no answer."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class MissingScope(Exception):
    """A call needs a scope the token does not hold. Nothing was sent."""

    def __init__(self, scope: str) -> None:
        super().__init__(f"this call needs {scope}, which the token does not hold")
        self.scope = scope


def grants(held: Container[str], scope: str) -> bool:
    """Whether ``held`` covers ``scope``. Writing implies reading."""
    if scope in held:
        return True
    return scope.endswith(":read") and f"{scope.removesuffix(':read')}:write" in held


def _unavailable_status(status: int) -> bool:
    return status in (408, 429) or status >= 500


# --------------------------------------------------------------------------
# Tokens


@dataclass(frozen=True)
class Grant:
    """What a token is asked for."""

    installation: str
    member: str | None = None
    purpose: str | None = None
    scopes: tuple[str, ...] = ()
    initiative: int | None = None
    level: InstallLevel | None = None


@dataclass(frozen=True)
class AccessToken:
    token: str
    scopes: tuple[str, ...]
    #: Seconds since the epoch.
    expires_at: float


@dataclass(frozen=True)
class Installation:
    """One community that has installed the plug-in."""

    installation: str
    #: False while it is switched off or its community is on hold.
    active: bool


@dataclass(frozen=True)
class ConnectionToken:
    """A vendor access token for one connection: send it to the vendor, never store it."""

    access_token: str
    #: Seconds since the epoch, or ``None`` when the vendor did not say.
    expires_at: float | None


def new_http_client(**options: Any) -> httpx2.AsyncClient:
    """An HTTP client as the SDK uses one: no cookies kept."""
    return httpx2.AsyncClient(
        cookies=CookieJar(policy=DefaultCookiePolicy(allowed_domains=[])), **options
    )


class Initiative:
    """Initiative, for one plug-in on one deployment.

    ``base_url`` is the API base as the plug-in reaches it, such as
    ``http://initiative:8173/api/v1``; ``public_base_url`` the same at the
    deployment's public address, when that is another. ``key`` is the
    plug-in's signing key. ``http`` is shared by every call; by default one
    that keeps no cookies is made, and :meth:`aclose` closes it."""

    def __init__(
        self,
        *,
        base_url: str,
        public_id: str,
        key: SigningKey,
        public_base_url: str | None = None,
        http: httpx2.AsyncClient | None = None,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
        clock: Callable[[], float] = time.time,
        entitlements: EntitlementStatements | None = None,
    ) -> None:
        if not public_id:
            raise ValueError("public_id is the plug-in's public id")
        self.base_url = base_url.rstrip("/")
        self.public_base_url = (public_base_url or base_url).rstrip("/")
        self.public_id = public_id
        self.key = key
        self.token_endpoint = f"{self.base_url}{TOKEN_PATH}"
        #: What an assertion's ``aud`` names: the token endpoint at the public address.
        self.audience = f"{self.public_base_url}{TOKEN_PATH}"
        self.timeout = timeout
        self.clock = clock
        self.entitlements = entitlements
        self._owns_http = http is None
        self.http = http or new_http_client()
        self._cache: dict[Grant | None, AccessToken] = {}
        self._inflight: dict[Grant | None, asyncio.Task[AccessToken]] = {}
        self._sign_in: SignIn | None = None

    async def aclose(self) -> None:
        if self._owns_http:
            await self.http.aclose()

    @property
    def sign_in(self) -> SignIn:
        """Sign in with Initiative, for the plug-in's own address."""
        if self._sign_in is None:
            from initiative_plugin_sdk.sign_in import SignIn

            self._sign_in = SignIn(self)
        return self._sign_in

    def as_installation(
        self,
        installation: str,
        *,
        initiative: int | None = None,
        scopes: Iterable[str] = (),
        level: InstallLevel | None = None,
    ) -> Client:
        """The plug-in acting as the community that installed it. ``level``
        asks for a standing beyond its own reach that the community granted:
        ``moderator`` in the one initiative the token is narrowed to, or
        ``community_admin`` across the community."""
        grant = _grant(installation, initiative, scopes)
        if level is not None and (level == "moderator") != (initiative is not None):
            raise ValueError(
                "a moderator token is narrowed to one initiative"
                if level == "moderator"
                else "a community_admin token is not narrowed to an initiative"
            )
        return Client(self, replace(grant, level=level))

    def as_member(
        self,
        installation: str,
        member: str,
        *,
        initiative: int | None = None,
        scopes: Iterable[str] = (),
        purpose: str | None = None,
    ) -> Client:
        """The plug-in acting for one member, within what they consented to."""
        if not member:
            raise ValueError("member is required")
        grant = _grant(installation, initiative, scopes)
        return Client(self, replace(grant, member=member, purpose=purpose))

    async def installations(self) -> list[Installation]:
        """Every community that has installed the plug-in, following
        Initiative's ``Link`` pages to the end, never off its origin."""
        found: list[Installation] = []
        url: str | None = f"{self.base_url}/plugin-platform/installations"
        while url is not None:
            response = await self.send(None, "GET", url)
            body = _json(response)
            if response.is_error:
                raise InitiativeApiError.of(response.status_code, body)
            items = body.get("items") if isinstance(body, dict) else None
            if not isinstance(items, list):
                raise InitiativeApiError(
                    response.status_code, None, "installations: expected a list"
                )
            for item in items:
                if isinstance(item, dict):
                    found.append(
                        Installation(
                            str(item.get("installation", "")), item.get("active") is not False
                        )
                    )
            next_link = response.links.get("next", {}).get("url")
            url = _same_origin(next_link, url) if next_link else None
        return found

    # -- tokens ------------------------------------------------------------

    async def token(self, grant: Grant | None) -> AccessToken:
        """A token for ``grant``, from the cache while it is fresh."""
        hit = self._cache.get(grant)
        if hit is not None and self.clock() < hit.expires_at - TOKEN_EXPIRY_SKEW_SECONDS:
            return hit
        return await share(self._inflight, grant, lambda: self._issue(grant))

    def forget(self, grant: Grant | None) -> None:
        """Drop the cached token for ``grant``."""
        self._cache.pop(grant, None)

    async def send(
        self,
        grant: Grant | None,
        method: str,
        url: str,
        *,
        json_body: object = None,
        headers: Mapping[str, str] | None = None,
        content: bytes | None = None,
        files: Any = None,
    ) -> httpx2.Response:
        """One request on the grant's token; a 401 drops the token and the
        request is sent once more on a fresh one."""
        target = url if url.startswith("http") else f"{self.base_url}{url}"
        for attempt in range(2):
            token = await self.token(grant)
            sent_headers = {"Accept": "application/json", **(headers or {})}
            sent_headers["Authorization"] = f"Bearer {token.token}"
            response = await self._request(
                method,
                target,
                headers=sent_headers,
                json_body=json_body,
                content=content,
                files=files,
            )
            if response.status_code != 401 or attempt > 0:
                return response
            self.forget(grant)
        raise AssertionError("unreachable")

    async def token_request(self, form: list[tuple[str, str]]) -> dict[str, Any]:
        """One request to the token endpoint, answered with its body: a token,
        or :class:`InitiativeRefused` / :class:`InitiativeUnavailable`."""
        response = await self._request(
            "POST",
            self.token_endpoint,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            content=urlencode(form).encode("ascii"),
        )
        body = _json(response)
        if _unavailable_status(response.status_code):
            raise InitiativeUnavailable(
                f"token endpoint answered {response.status_code}", response.status_code
            )
        if response.is_error:
            error = body.get("error") if isinstance(body, dict) else None
            description = body.get("error_description") if isinstance(body, dict) else None
            # A refusal is the protocol's (RFC 6749 §5.2): an answer that names
            # no error, such as a proxy's, has not refused anything.
            if not isinstance(error, str) or not error:
                raise InitiativeUnavailable(
                    f"token endpoint answered {response.status_code} without an error",
                    response.status_code,
                )
            if error == "consent_required":
                raise ConsentRequired(
                    description if isinstance(description, str) else None, response.status_code
                )
            raise InitiativeRefused(
                error, description if isinstance(description, str) else None, response.status_code
            )
        if not isinstance(body, dict) or text(body.get("access_token")) is None:
            # A success that carries no token, such as a proxy's page, has
            # issued nothing and refused nothing.
            raise InitiativeUnavailable(
                f"token endpoint answered {response.status_code} without a token",
                response.status_code,
            )
        token_type = body.get("token_type")
        if isinstance(token_type, str) and token_type.lower() != "bearer":
            raise InitiativeRefused(
                "invalid_response", f"unexpected token_type {token_type}", response.status_code
            )
        return body

    def client_authentication(self) -> list[tuple[str, str]]:
        """The form fields that authenticate the plug-in itself (RFC 7523 §2.2)."""
        return [
            ("client_assertion_type", CLIENT_ASSERTION_TYPE),
            ("client_assertion", self.assertion(self.public_id)),
        ]

    def assertion(self, subject: str, **extra: str) -> str:
        """A signed assertion addressed to the public token endpoint."""
        issued_at = int(self.clock())
        return sign_jwt(
            self.key,
            {
                "iss": self.public_id,
                "sub": subject,
                "aud": self.audience,
                "jti": str(uuid.uuid4()),
                "iat": issued_at,
                "exp": issued_at + ASSERTION_LIFETIME_SECONDS,
                **extra,
            },
        )

    async def _issue(self, grant: Grant | None) -> AccessToken:
        form: list[tuple[str, str]] = []
        if grant is not None and grant.member is not None:
            extra = {"installation": grant.installation}
            if grant.purpose is not None:
                extra["purpose"] = grant.purpose
            form += [
                ("grant_type", JWT_BEARER_GRANT),
                ("assertion", self.assertion(grant.member, **extra)),
            ]
        else:
            form += [("grant_type", "client_credentials"), *self.client_authentication()]
            if grant is not None:
                form.append(("installation", grant.installation))
        if grant is not None and grant.scopes:
            form.append(("scope", " ".join(grant.scopes)))
        if grant is not None and grant.initiative is not None:
            form.append(("resource", f"urn:initiative:initiative:{grant.initiative}"))
        if grant is not None and grant.level is not None:
            form.append(("level", grant.level))
        issued_at = self.clock()
        body = await self.token_request(form)
        expires_in = whole_number(body.get("expires_in"))
        scope = body.get("scope")
        now = self.clock()
        for held in [held for held, cached in self._cache.items() if cached.expires_at <= now]:
            del self._cache[held]
        token = self._cache[grant] = AccessToken(
            token=body["access_token"],
            scopes=tuple(scope.split())
            if isinstance(scope, str)
            else (grant.scopes if grant else ()),
            expires_at=issued_at + (expires_in if expires_in and expires_in > 0 else 0),
        )
        return token

    async def _request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str],
        json_body: object = None,
        content: bytes | None = None,
        files: Any = None,
    ) -> httpx2.Response:
        if content is None and json_body is not None:
            content = json.dumps(json_body).encode("utf-8")
        try:
            response = await self.http.request(
                method,
                url,
                headers=dict(headers),
                content=content,
                files=files,
                timeout=self.timeout,
                follow_redirects=False,
            )
        except httpx2.TimeoutException as exc:
            raise InitiativeUnavailable(
                f"request to {urlsplit(url).netloc} timed out after {self.timeout} s"
            ) from exc
        except httpx2.HTTPError as exc:
            raise InitiativeUnavailable(f"request to {urlsplit(url).netloc} failed: {exc}") from exc
        # A redirect is followed nowhere: what is sent to Initiative goes only
        # to the address it was sent to. One is a failure, so unavailable.
        if response.is_redirect and response.status_code != httpx2.codes.NOT_MODIFIED:
            raise InitiativeUnavailable(
                f"{urlsplit(url).netloc} answered {response.status_code}, a redirect",
                response.status_code,
            )
        return response


def _grant(installation: str, initiative: int | None, scopes: Iterable[str]) -> Grant:
    if not installation:
        raise ValueError("installation is required")
    if initiative is not None and (isinstance(initiative, bool) or initiative <= 0):
        raise ValueError(f"an initiative id is a positive whole number, not {initiative}")
    return Grant(
        installation=installation, scopes=tuple(sorted(set(scopes))), initiative=initiative
    )


# --------------------------------------------------------------------------
# A client acting as one actor


@dataclass
class Client:
    """Initiative, acting as one actor in one installation.

    Content calls (:meth:`request`, :meth:`call_plugin`) go on the actor's own
    token. The installation's own configuration, connections, status, values
    and events go on the installation's token, narrowed to the same initiative."""

    initiative_client: Initiative = field(repr=False)
    grant: Grant

    @property
    def installation(self) -> str:
        return self.grant.installation

    @property
    def member(self) -> str | None:
        return self.grant.member

    @property
    def initiative(self) -> int | None:
        return self.grant.initiative

    async def scopes(self) -> tuple[str, ...]:
        """The scopes the actor's token holds."""
        return (await self.initiative_client.token(self.grant)).scopes

    @property
    def api(self) -> PluginApi:
        """Every route Initiative's plug-in API describes, as a typed method on
        the actor's token, its scope checked before it is sent and its answer
        checked on arrival (extra ``api``):
        ``await client.api.update_task(task_id=7, body={...})``."""
        from initiative_plugin_sdk.api.operations import PluginApi

        return PluginApi(self)

    async def send(
        self,
        method: str,
        path: str,
        *,
        query: Mapping[str, Any] | None = None,
        json_body: object = None,
    ) -> httpx2.Response:
        """One request to a community route on the actor's token, answered
        whatever its status. No scope is checked: :meth:`request` and
        :attr:`api` check theirs."""
        route = path if path.startswith("/") else f"/{path}"
        headers = {"Content-Type": "application/json"} if json_body is not None else {}
        return await self.initiative_client.send(
            self.grant,
            method,
            f"{COMMUNITY_PREFIX}{route}{_query(query)}",
            json_body=json_body,
            headers=headers,
        )

    async def request(
        self,
        method: str,
        path: str,
        *,
        scope: str,
        json_body: object = None,
        query: Mapping[str, Any] | None = None,
    ) -> Any:
        """One call to a community route, the path after ``/c/{community}``,
        on the actor's token. It is not sent unless the token holds ``scope``.
        Answers the parsed JSON body (bytes when the answer is not JSON), or
        raises :class:`InitiativeApiError`."""
        route = path if path.startswith("/") else f"/{path}"
        return await self._call(
            method, f"{COMMUNITY_PREFIX}{route}{_query(query)}", scope, json_body
        )

    async def call_plugin(
        self, public_id: str, endpoint_id: str, params: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        """Call another plug-in's public endpoint through Initiative, as this
        actor: ``{endpoint, actor, result}``. Needs ``plugins:<public_id>``."""
        path = (
            f"/plugin-platform/plugins/{path_segment('public_id', public_id)}"
            f"/endpoints/{path_segment('endpoint_id', endpoint_id)}"
        )
        body = await self._call(
            "POST", path, f"plugins:{public_id}", {"params": dict(params or {})}
        )
        if not isinstance(body, dict) or not isinstance(body.get("result"), dict):
            raise InitiativeApiError(200, None, "call: the plug-in answered without a result")
        return body

    async def plugin_automations(
        self, etag: str | None = None
    ) -> tuple[list[dict[str, Any]], str | None] | None:
        """What the community's plug-ins bring to automations, and the answer's
        ``ETag``: one item for each plug-in this token may call
        (``plugins:<public_id>``) that is switched on where the token works,
        ``{public_id, name, logo, version, automations, endpoints}``. Given the
        last answer's ``etag``, ``None`` when nothing has changed since."""
        response = await self.initiative_client.send(
            self.grant,
            "GET",
            "/plugin-platform/automations",
            headers={"If-None-Match": etag} if etag else None,
        )
        if response.status_code == 304:
            return None
        body = _json(response)
        if response.is_error:
            raise InitiativeApiError.of(response.status_code, body)
        if not isinstance(body, dict) or not isinstance(body.get("items"), list):
            raise InitiativeApiError(response.status_code, None, "automations: expected a list")
        return body["items"], response.headers.get("etag")

    # -- the installation's own -------------------------------------------

    async def config(self) -> dict[str, Any]:
        """The installation's configuration: each community-wide connection's
        values (``connections``), their handles (``connection_refs``) and each
        member's connection (``member_connections``). Hold it in memory only."""
        return await self._installation_call("GET", "/config")

    async def connections(self) -> list[dict[str, Any]]:
        """The installation's member connections, with their state and no values."""
        body = await self._installation_call("GET", "/connections")
        items = body.get("items")
        return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []

    async def connection_token(self, connection_ref: str) -> ConnectionToken:
        """A usable vendor access token for one connection, by its handle.
        Initiative refreshes it, or mints it. Ask each time."""
        body = await self._installation_call(
            "POST", f"/connections/{path_segment('connection_ref', connection_ref)}/token"
        )
        access_token = text(body.get("access_token"))
        if access_token is None:
            raise InitiativeApiError(200, None, "connection token: no access_token")
        expires_at = body.get("expires_at")
        return ConnectionToken(
            access_token,
            float(expires_at)
            if isinstance(expires_at, int | float) and not isinstance(expires_at, bool)
            else None,
        )

    async def report_config_status(
        self, state: Literal["ok", "invalid"], detail: str | None = None
    ) -> dict[str, Any]:
        """Tell Initiative whether the configuration the plug-in was handed works."""
        payload: dict[str, Any] = {"state": state}
        if detail is not None:
            payload["detail"] = detail
        return await self._installation_call("POST", "/config-status", payload)

    async def emit_event(
        self,
        event_type: str,
        payload: Mapping[str, Any] | None = None,
        *,
        initiative_id: int | None = None,
    ) -> None:
        """Emit one of the plug-in's declared events, for Initiative to keep and deliver."""
        body: dict[str, Any] = {"event_type": event_type, "payload": dict(payload or {})}
        if initiative_id is not None:
            body["initiative_id"] = initiative_id
        await self._installation_call("POST", "/events", body)

    async def entitlement(self) -> Statement | None:
        """The community's current entitlement statement, verified as the
        ``entitlement`` hook's is, for this client's installation, or ``None``
        when billing has made none."""
        statements = self.initiative_client.entitlements
        if statements is None:
            raise ValueError("reading an entitlement needs `entitlements` on Initiative")
        try:
            body = await self._installation_call("GET", "/entitlement")
        except InitiativeApiError as exc:
            if exc.status == 404:
                return None
            raise
        return statements.verify(body.get("statement"), community_ref=self.grant.installation)

    async def request_consent(
        self,
        *,
        member: str,
        label: str,
        access: Literal["read", "read_write"],
        purpose: str | None = None,
        initiative_id: int | None = None,
    ) -> dict[str, Any]:
        """Ask a member to let the plug-in act for them, on Initiative's own consent screen."""
        payload: dict[str, Any] = {"member": member, "label": label, "access": access}
        if purpose is not None:
            payload["purpose"] = purpose
        if initiative_id is not None:
            payload["initiative_id"] = initiative_id
        body = await self._send(
            self._installation_grant(), "POST", "/plugin-platform/consent-requests", payload
        )
        return body if isinstance(body, dict) else {}

    async def properties(self, item_kind: str, ids: Iterable[int]) -> dict[int, dict[str, Any]]:
        """The plug-in's values on items, by id. An item holding none is left out."""
        wanted = list(ids)
        if not wanted:
            return {}
        body = await self._installation_call(
            "GET", f"/properties{_query({'entity_type': item_kind, 'entity_ids': wanted})}"
        )
        items = body.get("items")
        found: dict[int, dict[str, Any]] = {}
        for item in items if isinstance(items, list) else []:
            entity_id = whole_number(item.get("entity_id")) if isinstance(item, dict) else None
            if entity_id is not None:
                values = item.get("values")
                found[entity_id] = values if isinstance(values, dict) else {}
        return found

    async def set_properties(
        self, item_kind: str, item_id: int, values: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Write some of one item's values; ``None`` removes a key. Answers the
        item's values as they now stand."""
        body = await self._installation_call(
            "PUT",
            "/properties",
            {"entity_type": item_kind, "entity_id": item_id, "values": dict(values)},
        )
        values_now = body.get("values")
        return values_now if isinstance(values_now, dict) else {}

    async def find_properties(self, key: str, value: str) -> list[tuple[str, int]]:
        """The items holding ``value`` under ``key``, as ``(kind, id)``."""
        body = await self._installation_call(
            "GET", f"/properties/lookup{_query({'key': key, 'value': value})}"
        )
        items = body.get("items")
        found: list[tuple[str, int]] = []
        for item in items if isinstance(items, list) else []:
            entity_id = whole_number(item.get("entity_id")) if isinstance(item, dict) else None
            if entity_id is not None:
                found.append((str(item.get("entity_type")), entity_id))
        return found

    # -- plumbing ------------------------------------------------------------

    def _installation_grant(self) -> Grant:
        return Grant(
            installation=self.grant.installation,
            initiative=self.grant.initiative,
            level=self.grant.level,
        )

    async def _installation_call(
        self, method: str, path: str, payload: object = None
    ) -> dict[str, Any]:
        body = await self._send(
            self._installation_grant(), method, f"/plugin-platform/installation{path}", payload
        )
        return body if isinstance(body, dict) else {}

    async def _call(self, method: str, path: str, scope: str, payload: object) -> Any:
        token = await self.initiative_client.token(self.grant)
        if not grants(token.scopes, scope):
            raise MissingScope(scope)
        return await self._send(self.grant, method, path, payload)

    async def _send(self, grant: Grant, method: str, path: str, payload: object) -> Any:
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        response = await self.initiative_client.send(
            grant, method, path, json_body=payload, headers=headers
        )
        content_type = response.headers.get("content-type", "")
        if response.is_success and content_type and "json" not in content_type.lower():
            return response.content
        body = _json(response)
        if response.is_error:
            raise InitiativeApiError.of(response.status_code, body)
        return body


def path_segment(name: str, value: object) -> str:
    """``value`` as one segment of an address. ``.``, ``..`` and nothing at all
    are refused: the call would reach another route."""
    segment = str(value)
    if segment in ("", ".", ".."):
        raise ValueError(f"{name} can't be {segment!r}")
    return quote(segment, safe="")


def _query(query: Mapping[str, Any] | None) -> str:
    pairs: list[tuple[str, str]] = []
    for key, value in (query or {}).items():
        if value is None:
            continue
        if isinstance(value, list | tuple):
            pairs += [(key, str(item)) for item in value]
        elif isinstance(value, bool):
            pairs.append((key, "true" if value else "false"))
        else:
            pairs.append((key, str(value)))
    return f"?{urlencode(pairs)}" if pairs else ""


def _same_origin(link: str, came_from: str) -> str:
    """``link`` resolved against ``came_from``, which it must not leave: the token goes only to Initiative."""
    resolved = urljoin(came_from, link)
    if urlsplit(resolved)[:2] != urlsplit(came_from)[:2]:
        raise InitiativeApiError(
            200, None, f"the next page is at another origin ({urlsplit(resolved).netloc})"
        )
    return resolved


def _json(response: httpx2.Response) -> Any:
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        return None
