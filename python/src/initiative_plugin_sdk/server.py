"""The routes Initiative calls on the plug-in, as Starlette routes (extra ``server``).

| Route | Who calls it |
|---|---|
| ``POST /v1/endpoints`` | Initiative, with a context token, for one of the plug-in's endpoints |
| ``POST /v1/hooks/{name}`` | Initiative, with a lifecycle token minted for that hook |
| ``GET /.well-known/jwks.json`` | a deployment reading the plug-in's key by address, when given |
| ``GET /.well-known/initiative-plugin.json`` | a deployment reading which release runs, when given |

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
before its handler runs (422 when refused) and handed to it. The ``setup``
hook's ``answers`` are handed to it as :attr:`HookCall.answers` (400 when they
are not each a key and a value), and its answer is checked with
:func:`setup_answer_problems`: one Initiative would not take is logged and
answered 500. The ``email`` hook's sender and message, decoded, are handed to
it as :attr:`HookCall.member` and :attr:`HookCall.message` (400 when the body
is not one), and its body may carry up to :data:`MAX_EMAIL_BODY_BYTES`. A
handler answering ``None`` is answered 204, a mapping 200 with it, a
``Response`` as it is.

The community comes only from the verified token: a handler reads
``call.claims.community_ref``, never anything in the body.

Mount the routes in any Starlette or FastAPI app::

    platform = Platform(verifier=..., spent=..., hooks={...}, endpoints={...})
    app.router.routes.extend(platform.routes())
"""

from __future__ import annotations

import base64
import json
import logging
from collections.abc import Awaitable, Callable, Collection, Mapping
from dataclasses import dataclass, field
from typing import Any, NotRequired, TypedDict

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

#: Where a plug-in serves its manifest document (:func:`plugin_document`).
MANIFEST_PATH = "/.well-known/initiative-plugin.json"
#: The wire protocol this SDK speaks.
PLUGIN_PROTOCOL_VERSION = 1

#: The most a request body may carry. A webhook Initiative forwards may hold up
#: to 1 MiB, re-encoded as JSON text, where escaping can triple it.
MAX_BODY_BYTES = 5 * 1024 * 1024
#: The most the ``email`` hook's body may carry: Initiative takes a message of
#: up to 25 MB, which base64 makes about 34 MB.
MAX_EMAIL_BODY_BYTES = 36 * 1024 * 1024

#: The manifest contract's caps on a ``setup`` answer: steps, questions in all,
#: options a question, and the characters in a step's text.
SETUP_STEPS = 8
SETUP_QUESTIONS = 64
SETUP_OPTIONS = 50
SETUP_TEXT_LENGTH = 1000
#: The contract's caps on a localized title or label, and on a key or value.
TEXT_LENGTH = 120
OPTION_VALUE_LENGTH = 64


@dataclass(frozen=True)
class HookCall:
    """A call to one of the plug-in's hooks."""

    hook: str
    claims: ContextClaims
    body: Mapping[str, Any] = field(repr=False)
    #: On the ``entitlement`` hook: billing's statement, verified.
    statement: Statement | None = None
    #: On the ``setup`` hook: each question's key and the value of the option
    #: chosen, or ``None`` when Initiative asks what to set up.
    answers: Mapping[str, str] | None = None
    #: On the ``email`` hook: the member who sent it, by this installation's
    #: reference for them.
    member: str | None = None
    #: On the ``email`` hook: the email exactly as received, RFC 5322 bytes.
    message: bytes | None = field(default=None, repr=False)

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


class SetupOption(TypedDict):
    """One option a setup question offers."""

    value: str
    label: dict[str, str]


class SetupQuestion(TypedDict):
    """One question a setup asks, as a choice among its options. ``key`` is
    what its answer is sent under, unique across the setup; ``value`` is the
    suggested option's, one of ``options``."""

    key: str
    label: dict[str, str]
    options: list[SetupOption]
    value: NotRequired[str]


class SetupStep(TypedDict):
    """One step of a setup's wizard."""

    title: dict[str, str]
    text: NotRequired[dict[str, str]]
    questions: NotRequired[list[SetupQuestion]]


class SetupSteps(TypedDict):
    """What ``setup`` answers when asked what to set up: the steps, and what
    the last step's button says; ``{"steps": []}`` when there is nothing."""

    steps: list[SetupStep]
    submit: NotRequired[dict[str, str]]


def setup_answer_problems(answer: object, *, answered: bool) -> list[str]:
    """What keeps a ``setup`` answer from being one Initiative takes; empty
    when it is one.

    Without answers: :class:`SetupSteps` within the contract's caps, each
    question's key unique across the steps, its options' values unique, its
    suggestion one of them, and ``submit`` when there are steps. With answers:
    ``{}``, or ``{"refuse": True, "message": ...}``."""
    if not isinstance(answer, Mapping):
        return ["the answer is not an object"]
    if answered:
        if not answer:
            return []
        if answer.get("refuse") is True and set(answer) <= {"refuse", "message"}:
            message = answer.get("message")
            return [] if message is None else _text_problems(message, "message", SETUP_TEXT_LENGTH)
        return ["with answers, setup answers {} or a refusal"]
    steps = answer.get("steps")
    if not isinstance(steps, list):
        return ["steps is not a list"]
    problems: list[str] = []
    if len(steps) > SETUP_STEPS:
        problems.append(f"steps: {len(steps)}, more than {SETUP_STEPS}")
    if steps:
        problems += _text_problems(answer.get("submit"), "submit", TEXT_LENGTH)
    keys: set[str] = set()
    asked = 0
    for s, step in enumerate(steps):
        at = f"steps/{s}"
        if not isinstance(step, Mapping):
            problems.append(f"{at} is not an object")
            continue
        problems += _text_problems(step.get("title"), f"{at}/title", TEXT_LENGTH)
        if "text" in step:
            problems += _text_problems(step["text"], f"{at}/text", SETUP_TEXT_LENGTH)
        questions = step.get("questions", [])
        if not isinstance(questions, list):
            problems.append(f"{at}/questions is not a list")
            continue
        for q, question in enumerate(questions):
            asked += 1
            where = f"{at}/questions/{q}"
            if not isinstance(question, Mapping):
                problems.append(f"{where} is not an object")
                continue
            key = question.get("key")
            if not _short_text(key, OPTION_VALUE_LENGTH):
                problems.append(
                    f"{where}/key is not a string of 1 to {OPTION_VALUE_LENGTH} characters"
                )
            elif key in keys:
                problems.append(f"{where}/key '{key}' is asked twice")
            else:
                keys.add(key)
            problems += _text_problems(question.get("label"), f"{where}/label", TEXT_LENGTH)
            options = question.get("options")
            options = options if isinstance(options, list) else []
            if not 1 <= len(options) <= SETUP_OPTIONS:
                problems.append(f"{where}/options is not a list of 1 to {SETUP_OPTIONS} options")
            values: set[str] = set()
            for o, option in enumerate(options):
                if not isinstance(option, Mapping):
                    problems.append(f"{where}/options/{o} is not an object")
                    continue
                value = option.get("value")
                if not _short_text(value, OPTION_VALUE_LENGTH):
                    problems.append(
                        f"{where}/options/{o}/value is not a string of 1 to "
                        f"{OPTION_VALUE_LENGTH} characters"
                    )
                elif value in values:
                    problems.append(f"{where}/options/{o}/value '{value}' is offered twice")
                else:
                    values.add(value)
                problems += _text_problems(
                    option.get("label"), f"{where}/options/{o}/label", TEXT_LENGTH
                )
            if "value" in question and question["value"] not in values:
                problems.append(
                    f"{where}/value {json.dumps(question['value'])} is not one of its options"
                )
    if asked > SETUP_QUESTIONS:
        problems.append(f"questions: {asked}, more than {SETUP_QUESTIONS}")
    return problems


def _short_text(value: object, cap: int) -> bool:
    """A string of 1 to ``cap`` characters."""
    return isinstance(value, str) and 0 < len(value) <= cap


def _text_problems(value: object, where: str, cap: int) -> list[str]:
    """What keeps a value from being localized text: one or more language
    tags, each a string of at most ``cap`` characters."""
    if not isinstance(value, Mapping) or not value:
        return [f"{where} is not localized text"]
    return [
        f"{where}/{tag} is not a string of at most {cap} characters"
        for tag, text in value.items()
        if not isinstance(text, str) or len(text) > cap
    ]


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


def plugin_document(
    manifest: Mapping[str, Any],
    *,
    version: str,
    uid: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    """The document to serve at :data:`MANIFEST_PATH`: the manifest with the
    plug-in's id, uid, name and release, the Node edition's ``pluginDocument``.

    ``version`` is the release this build is, its listing's version. A
    deployment applies that version's manifest from its catalog, never a newer
    one, and runs a plug-in that names none, or one it does not hold, not at
    all. Serve the same bytes every time."""
    if not version.strip():
        raise ValueError("a plug-in's document names the release it is")
    service = manifest.get("service") or {}
    return {
        "protocol_version": service.get("protocol", PLUGIN_PROTOCOL_VERSION),
        "public_id": service.get("public_id", ""),
        "kind": "plugin",
        **({"uid": uid} if uid else {}),
        **({"name": name} if name else {}),
        "version": version,
        "definition": dict(manifest),
    }


class Platform:
    """The plug-in platform's routes, for one plug-in.

    ``hooks`` maps a hook's name (``installed``, ``entitlement``, ``webhook``,
    ``email``, ``schedule``…) to its handler; ``endpoints`` an endpoint's id,
    as tokens name it, to its handler; ``public`` the endpoints other plug-ins
    may call. ``spent`` records the tokens taken: give replicas one they share.
    ``statements`` verifies the ``entitlement`` hook's statements. ``jwks``,
    when given, is served at ``/.well-known/jwks.json``, and ``document``
    (:func:`plugin_document`) at :data:`MANIFEST_PATH`. ``max_body_bytes``
    caps every body but the ``email`` hook's, which ``max_email_body_bytes``
    caps."""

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
        document: Mapping[str, Any] | None = None,
        max_body_bytes: int = MAX_BODY_BYTES,
        max_email_body_bytes: int = MAX_EMAIL_BODY_BYTES,
    ) -> None:
        self.verifier = verifier
        self.spent: SpentTokens = spent or MemorySpentTokens()
        self.hooks = dict(hooks or {})
        self.endpoints = dict(endpoints or {})
        self.public = frozenset(public)
        self.statements = statements
        self.jwks = jwks
        self.document = document
        self.max_body_bytes = max_body_bytes
        self.max_email_body_bytes = max_email_body_bytes

    def routes(self) -> list[Route]:
        routes = [
            Route("/v1/endpoints", self.endpoint, methods=["POST"]),
            Route("/v1/hooks/{name}", self.hook, methods=["POST"]),
        ]
        if self.jwks is not None:
            routes.append(Route("/.well-known/jwks.json", self._keys, methods=["GET"]))
        if self.document is not None:
            routes.append(Route(MANIFEST_PATH, self._document, methods=["GET"]))
        return routes

    async def _keys(self, request: Request) -> Response:
        return JSONResponse(self.jwks)

    async def _document(self, request: Request) -> Response:
        return JSONResponse(self.document)

    async def endpoint(self, request: Request) -> Response:
        claims = await self._verified(request, lambda token: self.verifier.context(token))
        if isinstance(claims, Response):
            return claims
        try:
            raw = await self._json(request, self.max_body_bytes)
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
        cap = self.max_email_body_bytes if name == "email" else self.max_body_bytes
        try:
            raw = await self._json(request, cap)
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
        answers = None
        if name == "setup":
            given = raw.get("answers")
            connection = raw.get("connection")
            if (
                not isinstance(connection, str)
                or not connection
                or not (
                    given is None
                    or (isinstance(given, dict) and all(isinstance(v, str) for v in given.values()))
                )
            ):
                return refusal(400, "invalid-request", "not a setup call")
            answers = given
        member = message = None
        if name == "email":
            member = raw.get("member")
            try:
                message = base64.b64decode(raw.get("message"), validate=True)
            except (TypeError, ValueError):
                message = None
            if not isinstance(member, str) or not member or message is None:
                return refusal(400, "invalid-request", "not an email call")
        answer = await self._answered(
            lambda: handler(
                HookCall(
                    hook=name,
                    claims=claims,
                    body=raw,
                    statement=statement,
                    answers=answers,
                    member=member,
                    message=message,
                )
            ),
            name,
        )
        if isinstance(answer, Response):
            return answer
        if name == "setup":
            problems = setup_answer_problems(answer, answered=answers is not None)
            if problems:
                logger.error(
                    "setup for %s answered what Initiative does not take: %s",
                    raw["connection"],
                    "; ".join(problems),
                )
                return refusal(500, "internal")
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

    async def _json(self, request: Request, cap: int) -> Any:
        declared = request.headers.get("content-length")
        if declared is not None and declared.isdigit() and int(declared) > cap:
            raise _TooLarge
        chunks: list[bytes] = []
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > cap:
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
