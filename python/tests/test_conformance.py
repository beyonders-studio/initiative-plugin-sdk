"""The conformance vectors in ``conformance/``, answered by this edition. Every
edition of the SDK runs the same files and must give the same answers."""

from __future__ import annotations

import base64
import json
from dataclasses import asdict
from typing import Any
from urllib.parse import parse_qs

import httpx2
import pytest
from conftest import vectors

from initiative_plugin_sdk._jws import b64url_decode
from initiative_plugin_sdk.client import (
    ConsentRequired,
    Initiative,
    InitiativeRefused,
    InitiativeUnavailable,
    new_http_client,
)
from initiative_plugin_sdk.deliveries import (
    Delivery,
    DeliveryRefused,
    PluginEvent,
    read_delivery,
)
from initiative_plugin_sdk.keys import generate_key
from initiative_plugin_sdk.sign_in import PendingSignIn, SignInError
from initiative_plugin_sdk.statements import EntitlementStatements, StatementRefused
from initiative_plugin_sdk.tokens import (
    JwksCache,
    MemorySpentTokens,
    TokenRefused,
    TokenVerifier,
    spent_until,
)

BASE = "https://initiative.example.com/api/v1"

TOKENS = vectors("tokens.json")


def _verifier(jwks: str, clock: Any) -> TokenVerifier:
    document = TOKENS["jwks"][jwks]
    http = httpx2.AsyncClient(
        transport=httpx2.MockTransport(lambda request: httpx2.Response(200, json=document))
    )
    return TokenVerifier(
        public_id=TOKENS["publicId"], base_url=BASE, jwks=JwksCache(http, clock=clock), clock=clock
    )


async def _verify(verifier: TokenVerifier, kind: str, token: str) -> Any:
    if kind == "context":
        return await verifier.context(token)
    if kind == "lifecycle":
        return await verifier.lifecycle(token, hook=TOKENS["hook"])
    if kind == "handoff":
        return await verifier.handoff(token)
    raise AssertionError(f"unknown verify {kind}")


@pytest.mark.parametrize("case", TOKENS["cases"], ids=[case["name"] for case in TOKENS["cases"]])
async def test_tokens(case: dict[str, Any]) -> None:
    verifier = _verifier(case["jwks"], lambda: TOKENS["now"])
    try:
        await _verify(verifier, case["verify"], case["token"])
        answer: dict[str, Any] = {"ok": True}
    except TokenRefused as refused:
        answer = {"ok": False, "code": refused.code}
    assert answer == case["expect"]


@pytest.mark.parametrize(
    "replay", TOKENS["replays"], ids=[replay["name"] for replay in TOKENS["replays"]]
)
async def test_replays(replay: dict[str, Any]) -> None:
    now = {"seconds": 0}

    def clock() -> float:
        return now["seconds"]

    verifier = _verifier(replay["jwks"], clock)
    spent = MemorySpentTokens(clock)
    for presented in replay["presented"]:
        now["seconds"] = presented["now"]
        try:
            claims = await _verify(verifier, replay["verify"], replay["token"])
            if not await spent.spend(claims.jti, spent_until(claims.exp)):
                raise TokenRefused("this token was already used", "replayed")
            answer: dict[str, Any] = {"ok": True}
        except TokenRefused as refused:
            answer = {"ok": False, "code": refused.code}
        assert answer == presented["expect"]


ID_TOKENS = vectors("id-token.json")


@pytest.mark.parametrize(
    "case", ID_TOKENS["cases"], ids=[case["name"] for case in ID_TOKENS["cases"]]
)
async def test_id_tokens(case: dict[str, Any]) -> None:
    http = httpx2.AsyncClient(
        transport=httpx2.MockTransport(lambda request: httpx2.Response(200, json=ID_TOKENS["jwks"]))
    )
    clock = lambda: ID_TOKENS["now"]  # noqa: E731
    verifier = TokenVerifier(
        public_id=ID_TOKENS["publicId"],
        base_url=BASE,
        jwks=JwksCache(http, clock=clock),
        clock=clock,
    )
    try:
        claims = await verifier.id_token(
            case["token"], issuer=ID_TOKENS["issuer"], nonce=case["nonce"]
        )
        said = json.loads(json.dumps(asdict(claims)))
        answer: dict[str, Any] = {
            "ok": True,
            "claims": {key: said[key] for key in ("sign_in", "nonce", "auth_time", "communities")},
        }
    except TokenRefused as refused:
        answer = {"ok": False, "code": refused.code}
    assert answer == case["expect"]


STATEMENTS = vectors("statements.json")


@pytest.mark.parametrize(
    "case", STATEMENTS["cases"], ids=[case["name"] for case in STATEMENTS["cases"]]
)
def test_statements(case: dict[str, Any]) -> None:
    statements = EntitlementStatements(
        listing_uid=STATEMENTS["listingUid"], issuer_key_pem=STATEMENTS["issuerKey"]
    )
    try:
        verified = statements.verify(case["statement"], community_ref=STATEMENTS["communityRef"])
        answer: dict[str, Any] = {
            "ok": True,
            "version": verified.version,
            "active": verified.active,
            "reason": verified.reason,
        }
    except StatementRefused as refused:
        answer = {"ok": False, "reason": refused.reason}
    assert answer == case["expect"]


# --------------------------------------------------------------------------
# Calling Initiative

PLUGIN_KEY = generate_key("plugin-1")
TOKEN_ENDPOINT = vectors("token-endpoint.json")


@pytest.mark.parametrize(
    "case", TOKEN_ENDPOINT["cases"], ids=[case["name"] for case in TOKEN_ENDPOINT["cases"]]
)
async def test_token_endpoint(case: dict[str, Any]) -> None:
    def answer(request: httpx2.Request) -> httpx2.Response:
        if not request.url.path.endswith("/plugin-platform/oauth/token"):
            return httpx2.Response(200, json=[])
        if case.get("failure") == "network":
            raise httpx2.ConnectError("connection refused", request=request)
        if case.get("failure") == "timeout":
            raise httpx2.ReadTimeout("timed out", request=request)
        if "text" in case:
            return httpx2.Response(case["status"], content=case["text"].encode())
        if case["body"] is None:
            return httpx2.Response(case["status"])
        return httpx2.Response(case["status"], json=case["body"])

    initiative = Initiative(
        base_url=BASE,
        public_id="acme.tracker",
        key=PLUGIN_KEY,
        http=new_http_client(transport=httpx2.MockTransport(answer)),
    )
    try:
        await initiative.as_installation("gref_1").request(
            "GET", "/projects", scope="projects:read"
        )
        got: dict[str, Any] = {"expect": "token"}
    except ConsentRequired:
        got = {"expect": "consent_required"}
    except InitiativeRefused as refused:
        got = {"expect": "refused", "error": refused.error}
    except InitiativeUnavailable:
        got = {"expect": "unavailable"}
    wanted = {"expect": case["expect"]}
    if case["expect"] == "refused":
        wanted["error"] = case["error"]
    assert got == wanted


ASSERTION = vectors("assertion.json")


@pytest.mark.parametrize(
    "case", ASSERTION["cases"], ids=[case["name"] for case in ASSERTION["cases"]]
)
async def test_assertion(case: dict[str, Any]) -> None:
    sent: list[tuple[str, dict[str, Any]]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        form = parse_qs(request.content.decode())
        if "client_assertion" in form:
            payload = form["client_assertion"][0].split(".")[1]
            sent.append((str(request.url), json.loads(b64url_decode(payload))))
            return httpx2.Response(
                200,
                json={
                    "access_token": "iat_1",
                    "token_type": "Bearer",
                    "expires_in": 600,
                    "scope": "projects:read",
                },
            )
        return httpx2.Response(200, json=[])

    initiative = Initiative(
        base_url=case["baseUrl"],
        public_base_url=case["publicBaseUrl"],
        public_id=ASSERTION["publicId"],
        key=PLUGIN_KEY,
        http=new_http_client(transport=httpx2.MockTransport(answer)),
    )
    await initiative.as_installation("gref_1").request("GET", "/projects", scope="projects:read")
    url, assertion = sent[0]
    assert url == case["request"]
    assert {
        "iss": assertion["iss"],
        "sub": assertion["sub"],
        "aud": assertion["aud"],
        "lifetime": assertion["exp"] - assertion["iat"],
    } == {
        "iss": ASSERTION["publicId"],
        "sub": ASSERTION["publicId"],
        "aud": case["aud"],
        "lifetime": ASSERTION["lifetimeSeconds"],
    }


SIGN_IN = vectors("sign-in-response.json")


@pytest.mark.parametrize("case", SIGN_IN["cases"], ids=[case["name"] for case in SIGN_IN["cases"]])
async def test_sign_in_response(case: dict[str, Any]) -> None:
    spent: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        spent.append(request)
        return httpx2.Response(400, json={"error": "invalid_grant"})

    sign_in = Initiative(
        base_url=f"{SIGN_IN['issuer']}/api/v1",
        public_id="acme.tracker",
        key=PLUGIN_KEY,
        http=new_http_client(transport=httpx2.MockTransport(answer)),
    ).sign_in
    pending = PendingSignIn(
        url="",
        state=SIGN_IN["state"],
        nonce="nonce-1",
        code_verifier="verifier-1",
        redirect_uri="https://plugin.example/return",
    )
    with pytest.raises(SignInError) as failed:
        await sign_in.complete(case["query"], pending)
    if case["expect"] == "code":
        assert len(spent) == 1
    else:
        assert spent == []
        assert failed.value.error == case["expect"]


COOKIES = vectors("cookies.json")


@pytest.mark.parametrize("case", COOKIES["cases"], ids=[case["name"] for case in COOKIES["cases"]])
def test_cookies(case: dict[str, Any]) -> None:
    from initiative_plugin_sdk.web.csrf import SameOriginOnly
    from initiative_plugin_sdk.web.sessions import cookies_of

    assert cookies_of(case["headers"]).get(COOKIES["cookie"]) == case["value"]
    check = SameOriginOnly(None, cookie_names=[COOKIES["cookie"]], origins=[])  # type: ignore[arg-type]
    assert check.carries_cookie(case["headers"]) == (case["value"] is not None)


DELIVERIES = vectors("deliveries.json")
KEPT = {
    (entry["communityRef"], entry["subscriptionId"]): entry["secret"]
    for entry in DELIVERIES["kept"]
}


def _wire(delivery: Delivery) -> dict[str, Any]:
    """A delivery in the wire's terms, as the vectors say it."""
    return {
        "event_id": delivery.event_id,
        "subscription_id": delivery.subscription_id,
        "community_ref": delivery.community_ref,
        "actor_ref": delivery.actor_ref,
        "actor_plugin": delivery.actor_plugin,
        "occurred_at": delivery.occurred_at,
        "changes": [
            {
                "kind": "plugin",
                "event_type": change.event_type,
                "initiative_id": change.initiative_id,
                "plugin": change.plugin,
                "payload": dict(change.payload),
            }
            if isinstance(change, PluginEvent)
            else {
                "kind": "resource",
                "event_type": change.event_type,
                "action": change.action,
                "initiative_id": change.initiative_id,
                "resource": {"type": change.resource_type, "id": change.resource_id},
                "parents": [{"type": kind, "id": id_} for kind, id_ in change.parents],
                "changed": list(change.changed),
                "person_ref": change.person_ref,
            }
            for change in delivery.changes
        ],
    }


@pytest.mark.parametrize(
    "case", DELIVERIES["cases"], ids=[case["name"] for case in DELIVERIES["cases"]]
)
def test_deliveries(case: dict[str, Any]) -> None:
    if "bodyBase64" in case:
        body = base64.b64decode(case["bodyBase64"])
    else:
        body = case["body"].encode("utf-8") + b" " * case.get("pad", 0)
    try:
        received = read_delivery(case["headers"], body, now=case["now"])
        delivery = received.verify(KEPT.get((received.community_ref, received.subscription_id)))
        answer: dict[str, Any] = {"ok": True, "delivery": _wire(delivery)}
    except DeliveryRefused as refused:
        answer = {"ok": False, "reason": refused.reason, "status": refused.status}
    assert answer == case["expect"]


def test_a_delivery_nested_past_reading_is_malformed() -> None:
    case = DELIVERIES["cases"][0]
    with pytest.raises(DeliveryRefused) as refused:
        read_delivery(case["headers"], b"[" * 500_000, now=case["now"])
    assert refused.value.reason == "malformed"
