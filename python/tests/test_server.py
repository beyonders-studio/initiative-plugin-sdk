"""The routes Initiative calls: tokens checked and spent before the body is
read, endpoints and hooks answered from their handlers."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

import httpx2
import pytest
from cryptography.hazmat.primitives import serialization
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.testclient import TestClient

from initiative_plugin_sdk._jws import b64url_encode
from initiative_plugin_sdk.keys import generate_key, public_jwks, sign_jwt
from initiative_plugin_sdk.server import EndpointCall, HookBodyInvalid, HookCall, Platform, Refused
from initiative_plugin_sdk.statements import EntitlementStatements
from initiative_plugin_sdk.tokens import CONTEXT_TOKEN_TYPE, JwksCache, TokenVerifier, audience_for

PLATFORM = generate_key("platform-1")
PUBLIC_ID = "acme.tracker"
OPEN = f"plugin.{PUBLIC_ID}.open-tickets"


def token(**claims: Any) -> str:
    now = int(time.time())
    return sign_jwt(
        PLATFORM,
        {
            "jti": str(uuid.uuid4()),
            "iss": "initiative",
            "aud": audience_for(PUBLIC_ID),
            "iat": now,
            "exp": now + 60,
            "community_ref": "gref_1",
            "plugin_install_id": 1,
            "community_status": "active",
            **claims,
        },
        CONTEXT_TOKEN_TYPE,
    )


def endpoint_token(**claims: Any) -> str:
    return token(scope="endpoint", endpoint_id=OPEN, **claims)


def hook_token(hook: str, **claims: Any) -> str:
    return token(scope="lifecycle", hook=hook, **claims)


@pytest.fixture
def seen() -> list[Any]:
    return []


@pytest.fixture
def client(seen: list[Any]) -> TestClient:
    keys = httpx2.AsyncClient(
        transport=httpx2.MockTransport(
            lambda request: httpx2.Response(200, json=public_jwks(PLATFORM))
        )
    )
    verifier = TokenVerifier(
        public_id=PUBLIC_ID, base_url="https://initiative.example.com", jwks=JwksCache(keys)
    )

    async def open_tickets(call: EndpointCall) -> dict[str, Any]:
        seen.append(call)
        if call.params.get("project") == "refuse":
            raise Refused(409, "PROJECT_CLOSED")
        if call.params.get("project") == "crash":
            raise RuntimeError("boom")
        return {"open": 3, "community": call.community_ref}

    async def installed(call: HookCall) -> None:
        seen.append(call)

    async def after_connect(call: HookCall) -> dict[str, Any]:
        if "connection" not in call.body:
            raise HookBodyInvalid("connection is required")
        return {"values": {"account": "acme"}}

    async def schedule(call: HookCall) -> PlainTextResponse:
        return PlainTextResponse("later", status_code=202)

    async def entitlement(call: HookCall) -> None:
        seen.append(call.statement)

    platform = Platform(
        verifier=verifier,
        hooks={
            "installed": installed,
            "after_connect": after_connect,
            "schedule": schedule,
            "entitlement": entitlement,
        },
        endpoints={OPEN: open_tickets},
        public={OPEN},
        statements=EntitlementStatements(listing_uid="K7M2QX8N4TVB9C", issuer_key_pem=None),
        jwks={"keys": []},
    )
    return TestClient(Starlette(routes=platform.routes()))


def post(client: TestClient, path: str, body: Any, bearer: str | None) -> httpx2.Response:
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
    return client.post(path, json=body, headers=headers)


def test_answers_an_endpoint_from_its_handler(client: TestClient, seen: list[Any]) -> None:
    answer = post(
        client, "/v1/endpoints", {"endpoint": OPEN, "params": {"project": "p1"}}, endpoint_token()
    )
    assert answer.status_code == 200
    assert answer.json() == {
        "endpoint": OPEN,
        "actor": "installation",
        "result": {"open": 3, "community": "gref_1"},
    }
    assert seen[0].params == {"project": "p1"}


def test_takes_each_token_once(client: TestClient) -> None:
    once = endpoint_token()
    assert post(client, "/v1/endpoints", {"endpoint": OPEN}, once).status_code == 200
    again = post(client, "/v1/endpoints", {"endpoint": OPEN}, once)
    assert again.status_code == 401
    assert again.json() == {"error": "unauthorized", "detail": "this token was already used"}


def test_refuses_a_call_without_a_token_or_with_another_kind(client: TestClient) -> None:
    assert post(client, "/v1/endpoints", {"endpoint": OPEN}, None).status_code == 401
    assert (
        post(client, "/v1/endpoints", {"endpoint": OPEN}, hook_token("installed")).status_code
        == 400
    )
    other = sign_jwt(generate_key("platform-1"), {"x": 1}, CONTEXT_TOKEN_TYPE)
    assert post(client, "/v1/endpoints", {"endpoint": OPEN}, other).status_code == 401


def test_refuses_a_token_minted_for_another_endpoint(client: TestClient) -> None:
    answer = post(
        client,
        "/v1/endpoints",
        {"endpoint": OPEN},
        token(scope="endpoint", endpoint_id=f"plugin.{PUBLIC_ID}.close"),
    )
    assert answer.status_code == 400


def test_takes_another_plug_ins_call_only_on_a_public_endpoint(client: TestClient) -> None:
    member = {"act": {"sub": "acme.github"}, "actor": "member", "member": "uref_alice"}
    answer = post(client, "/v1/endpoints", {"endpoint": OPEN}, endpoint_token(**member))
    assert answer.json()["actor"] == "member"


def test_answers_a_handlers_refusal_and_hides_its_failure(client: TestClient) -> None:
    refused = post(
        client,
        "/v1/endpoints",
        {"endpoint": OPEN, "params": {"project": "refuse"}},
        endpoint_token(),
    )
    assert (refused.status_code, refused.json()) == (409, {"error": "PROJECT_CLOSED"})
    failed = post(
        client,
        "/v1/endpoints",
        {"endpoint": OPEN, "params": {"project": "crash"}},
        endpoint_token(),
    )
    assert (failed.status_code, failed.json()) == (500, {"error": "internal"})


def test_answers_an_unknown_hook_404_before_reading_its_token(client: TestClient) -> None:
    assert post(client, "/v1/hooks/revoke", {}, None).status_code == 404


def test_answers_a_hook_by_what_its_handler_answers(client: TestClient, seen: list[Any]) -> None:
    assert post(client, "/v1/hooks/installed", {}, hook_token("installed")).status_code == 204
    assert seen[0].community_ref == "gref_1"
    connected = post(
        client, "/v1/hooks/after_connect", {"connection": "c"}, hook_token("after_connect")
    )
    assert connected.json() == {"values": {"account": "acme"}}
    invalid = post(client, "/v1/hooks/after_connect", {}, hook_token("after_connect"))
    assert invalid.status_code == 400
    scheduled = post(client, "/v1/hooks/schedule", {"schedule": "s"}, hook_token("schedule"))
    assert (scheduled.status_code, scheduled.text) == (202, "later")


def test_refuses_a_hook_token_minted_for_another_hook(client: TestClient) -> None:
    assert post(client, "/v1/hooks/installed", {}, hook_token("uninstalled")).status_code == 401


def test_refuses_a_statement_before_its_handler_runs(client: TestClient, seen: list[Any]) -> None:
    answer = post(client, "/v1/hooks/entitlement", {"statement": "abc"}, hook_token("entitlement"))
    assert (answer.status_code, answer.json()) == (
        422,
        {"error": "statement-refused", "detail": "no-key"},
    )
    assert seen == []


def test_refuses_every_statement_without_billings_key(seen: list[Any]) -> None:
    keys = httpx2.AsyncClient(
        transport=httpx2.MockTransport(
            lambda request: httpx2.Response(200, json=public_jwks(PLATFORM))
        )
    )

    async def entitlement(call: HookCall) -> None:
        seen.append(call)

    platform = Platform(
        verifier=TokenVerifier(
            public_id=PUBLIC_ID, base_url="https://initiative.example.com", jwks=JwksCache(keys)
        ),
        hooks={"entitlement": entitlement},
        jwks={"keys": []},
    )
    client = TestClient(Starlette(routes=platform.routes()))
    body = {"statement": "abc", "values": {"active": True}}

    answer = post(client, "/v1/hooks/entitlement", body, hook_token("entitlement"))

    assert (answer.status_code, answer.json()) == (
        422,
        {"error": "statement-refused", "detail": "no-key"},
    )
    assert seen == []


def test_refuses_a_body_too_large_after_checking_the_token(client: TestClient) -> None:
    big = {"endpoint": OPEN, "params": {"blob": "x" * (5 * 1024 * 1024)}}
    assert post(client, "/v1/endpoints", big, None).status_code == 401
    assert post(client, "/v1/endpoints", big, endpoint_token()).status_code == 413


def test_serves_the_plug_ins_keys_when_given(client: TestClient) -> None:
    assert client.get("/.well-known/jwks.json").json() == {"keys": []}


def _signed_statement(billing: Any, **claims: Any) -> str:
    """A statement of billing's shape, signed with ``billing``'s key."""

    def part(value: Any) -> str:
        return b64url_encode(json.dumps(value, separators=(",", ":")).encode())

    head = part({"alg": "EdDSA", "typ": "initiative-entitlement+jwt", "kid": "billing-1"})
    body = part(
        {
            "iss": "initiative-billing",
            "listing_uid": "K7M2QX8N4TVB9C",
            "community_ref": "bref_1",
            "version": 4,
            "values": {"monthly_allowance": 30000},
            "iat": int(time.time()),
            **claims,
        }
    )
    signature = billing.private_key.sign(f"{head}.{body}".encode("ascii"))
    return f"{head}.{body}.{b64url_encode(signature)}"


@pytest.mark.parametrize(
    ("sub", "status"),
    [("gref_1", 204), ("gref_2", 422), (None, 422)],
    ids=["its own community", "another community", "no community"],
)
def test_a_statement_is_taken_only_for_the_hooks_community(
    seen: list[Any], sub: str | None, status: int
) -> None:
    keys = httpx2.AsyncClient(
        transport=httpx2.MockTransport(
            lambda request: httpx2.Response(200, json=public_jwks(PLATFORM))
        )
    )
    billing = generate_key("billing-1")

    async def entitlement(call: HookCall) -> None:
        seen.append(call.statement)

    platform = Platform(
        verifier=TokenVerifier(
            public_id=PUBLIC_ID, base_url="https://initiative.example.com", jwks=JwksCache(keys)
        ),
        hooks={"entitlement": entitlement},
        jwks={"keys": []},
        statements=EntitlementStatements(
            listing_uid="K7M2QX8N4TVB9C",
            issuer_key_pem=billing.public_key.public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
            ).decode(),
        ),
    )
    client = TestClient(Starlette(routes=platform.routes()))
    claims = {} if sub is None else {"sub": sub}

    answer = post(
        client,
        "/v1/hooks/entitlement",
        {"statement": _signed_statement(billing, **claims)},
        hook_token("entitlement"),
    )

    assert answer.status_code == status, answer.text
    if status == 204:
        assert [statement.community_ref for statement in seen] == ["gref_1"]
    else:
        assert answer.json() == {"error": "statement-refused", "detail": "community"}
        assert seen == []
