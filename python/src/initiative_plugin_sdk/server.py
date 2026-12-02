"""The routes Initiative calls on the plug-in, as Starlette routes (extra ``server``).

| Route | Who calls it |
|---|---|
| ``POST /v1/endpoints`` | Initiative, with a context token, for one of the plug-in's endpoints |
| ``POST /v1/hooks/{name}`` | Initiative, with a lifecycle token minted for that hook |
| ``GET /.well-known/jwks.json`` | a deployment reading the plug-in's key by address, when given |

Each call is checked before its body is read: the token is verified
(:class:`~initiative_plugin_sdk.tokens.TokenVerifier`) and spent
(:class:`~initiative_plugin_sdk.tokens.SpentTokens`), since Initiative signs a
fresh token for every call and every retry. Only then is the body read, up to
:data:`MAX_BODY_BYTES`. A refusal answers ``{"error": code, "detail": sentence}``.

**Endpoints.** The body names the endpoint, which must be the one the token
was minted for, and carries its ``params``. A call another plug-in made
through Initiative is taken only for an endpoint in ``public``. The handler's
answer is sent as ``{"endpoint", "actor", "result"}``.

**Hooks.** A hook the plug-in has no handler for is answered 404, and
Initiative stops sending it. The ``entitlement`` hook's statement is verified
before its handler runs (422 when refused) and handed to it. A handler
answering ``None`` is answered 204, a mapping 200 with it, a ``Response`` as
it is.

The community comes only from the verified token: a handler reads
``call.claims.community_ref``, never anything in the body.

Mount the routes in any Starlette or FastAPI app::

    platform = Platform(verifier=..., spent=..., hooks={...}, endpoints={...})
    app.router.routes.extend(platform.routes())
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable, Collection, Mapping
from dataclasses import dataclass, field
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from initiative_plugin_sdk._jws import whole_number
from initiative_plugin_sdk.statements import EntitlementStatements, Statement, StatementRefused
from initiative_plugin_sdk.tokens import (
    ContextClaims,
    MemorySpentTokens,
    SpentTokens,
    TokenRefused,
    TokenVerifier,
    spent_until,
)

logger = logging.getLogger(__name__)

#: The most a request body may carry. A webhook Initiative forwards may hold up
#: to 1 MiB, re-encoded as JSON text, where escaping can triple it.
MAX_BODY_BYTES = 5 * 1024 * 1024


@dataclass(frozen=True)
class HookCall:
    """A call to one of the plug-in's hooks."""

    hook: str
    claims: ContextClaims
    body: Mapping[str, Any] = field(repr=False)
    #: On the ``entitlement`` hook: billing's statement, verified.
    statement: Statement | None = None

    @property
    def community_ref(self) -> str:
        return self.claims.community_ref


@dataclass(frozen=True)
class EndpointCall:
    """A call to one of the plug-in's endpoints."""

    endpoint: str
    claims: ContextClaims
    params: Mapping[str, Any] = field(repr=False)

    @property
    def community_ref(self) -> str:
        return self.claims.community_ref

    def whole(self, key: str) -> int | None:
        """``params[key]`` as a whole number, or ``None``."""
        return whole_number(self.params.get(key))


HookHandler = Callable[[HookCall], Awaitable[Mapping[str, Any] | Response | None]]
EndpointHandler = Callable[[EndpointCall], Awaitable[Mapping[str, Any]]]


class Refused(Exception):
    """A handler's refusal, answered with ``status`` and ``{"error": code, "detail": detail}``."""

    def __init__(self, status: int, code: str, detail: str | None = None) -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.status = status
        self.code = code
        self.detail = detail


class HookBodyInvalid(Refused):
    """A hook's body is not what the hook is sent: answered 400."""

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(400, "invalid-request", detail)


class _TooLarge(Exception):
    pass


def refusal(status: int, code: str, detail: str | None = None) -> JSONResponse:
    body: dict[str, Any] = {"error": code}
    if detail is not None:
        body["detail"] = detail
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


class Platform:
    """The plug-in platform's routes, for one plug-in.

    ``hooks`` maps a hook's name (``installed``, ``entitlement``, ``webhook``,
    ``schedule``…) to its handler; ``endpoints`` an endpoint's id, as tokens
    name it, to its handler; ``public`` the endpoints other plug-ins may call.
    ``spent`` records the tokens taken: give replicas one they share.
    ``statements`` verifies the ``entitlement`` hook's statements. ``jwks``,
    when given, is served at ``/.well-known/jwks.json``."""

    def __init__(
        self,
        *,
        verifier: TokenVerifier,
        spent: SpentTokens | None = None,
        hooks: Mapping[str, HookHandler] | None = None,
        endpoints: Mapping[str, EndpointHandler] | None = None,
        public: Collection[str] = (),
        statements: EntitlementStatements | None = None,
        jwks: Mapping[str, Any] | None = None,
        max_body_bytes: int = MAX_BODY_BYTES,
    ) -> None:
        self.verifier = verifier
        self.spent: SpentTokens = spent or MemorySpentTokens()
        self.hooks = dict(hooks or {})
        self.endpoints = dict(endpoints or {})
        self.public = frozenset(public)
        self.statements = statements
        self.jwks = jwks
        self.max_body_bytes = max_body_bytes

    def routes(self) -> list[Route]:
        routes = [
            Route("/v1/endpoints", self.endpoint, methods=["POST"]),
            Route("/v1/hooks/{name}", self.hook, methods=["POST"]),
        ]
        if self.jwks is not None:
            routes.append(Route("/.well-known/jwks.json", self._keys, methods=["GET"]))
        return routes

    async def _keys(self, request: Request) -> Response:
        return JSONResponse(self.jwks)

    async def endpoint(self, request: Request) -> Response:
        claims = await self._verified(request, lambda token: self.verifier.context(token))
        if isinstance(claims, Response):
            return claims
        try:
            raw = await self._json(request)
        except _TooLarge:
            return refusal(413, "too-large")
        if not isinstance(raw, dict):
            return refusal(400, "invalid-request", "expected a json object")
        endpoint = raw.get("endpoint")
        if not isinstance(endpoint, str) or not endpoint:
            return refusal(400, "invalid-request", "endpoint is required")
        handler = self.endpoints.get(endpoint)
        if handler is None:
            return refusal(400, "invalid-request", f"this plug-in does not offer '{endpoint}'")
        if claims.scope != "endpoint":
            return refusal(400, "invalid-request", "this token is not for calling an endpoint")
        if claims.endpoint_id != endpoint:
            return refusal(
                400,
                "invalid-request",
                f"this token is for '{claims.endpoint_id}', not '{endpoint}'",
            )
        params = raw.get("params", {})
        if not isinstance(params, dict):
            return refusal(400, "invalid-request", "params must be an object")
        if claims.caller is not None and endpoint not in self.public:
            return refusal(403, "endpoint-not-public")
        answer = await self._answered(
            lambda: handler(EndpointCall(endpoint=endpoint, claims=claims, params=params)), endpoint
        )
        if isinstance(answer, Response):
            return answer
        return JSONResponse(
            {
                "endpoint": endpoint,
                "actor": "member" if claims.actor == "member" else "installation",
                "result": dict(answer),
            },
            headers={"Cache-Control": "no-store"},
        )

    async def hook(self, request: Request) -> Response:
        name = request.path_params["name"]
        handler = self.hooks.get(name)
        if handler is None:
            return refusal(404, "not-found", "no such hook")
        claims = await self._verified(
            request, lambda token: self.verifier.lifecycle(token, hook=name)
        )
        if isinstance(claims, Response):
            return claims
        try:
            raw = await self._json(request)
        except _TooLarge:
            return refusal(413, "too-large")
        if not isinstance(raw, dict):
            return refusal(400, "invalid-request", "expected a json object")
        statement = None
        if name == "entitlement":
            # Billing's signed statement, checked against billing's key: a
            # plug-in that holds no key takes no statement.
            if self.statements is None:
                return refusal(422, "statement-refused", "no-key")
            try:
                statement = self.statements.verify(
                    raw.get("statement"), community_ref=claims.community_ref
                )
            except StatementRefused as refused:
                return refusal(422, "statement-refused", refused.reason)
        answer = await self._answered(
            lambda: handler(HookCall(hook=name, claims=claims, body=raw, statement=statement)), name
        )
        if isinstance(answer, Response):
            return answer
        if answer is None:
            return Response(status_code=204, headers={"Cache-Control": "no-store"})
        return JSONResponse(dict(answer), headers={"Cache-Control": "no-store"})

    async def _verified(
        self, request: Request, check: Callable[[str], Awaitable[ContextClaims]]
    ) -> ContextClaims | Response:
        header = request.headers.get("authorization", "")
        scheme, _, token = header.partition(" ")
        token = token.strip()
        if scheme.lower() != "bearer" or not token:
            return refusal(401, "unauthorized", "a bearer token is required")
        try:
            claims = await check(token)
        except TokenRefused as refused:
            return refusal(401, "unauthorized", str(refused))
        if not await self.spent.spend(
            claims.jti, spent_until(claims.exp), community_ref=claims.community_ref
        ):
            return refusal(401, "unauthorized", "this token was already used")
        return claims

    async def _json(self, request: Request) -> Any:
        declared = request.headers.get("content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.max_body_bytes:
            raise _TooLarge
        chunks: list[bytes] = []
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > self.max_body_bytes:
                raise _TooLarge
            chunks.append(chunk)
        try:
            return json.loads(b"".join(chunks))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return None

    async def _answered(self, run: Callable[[], Awaitable[Any]], what: str) -> Any:
        try:
            return await run()
        except Refused as refused:
            return refusal(refused.status, refused.code, refused.detail)
        except Exception:
            logger.exception("%s failed", what)
            return refusal(500, "internal")
