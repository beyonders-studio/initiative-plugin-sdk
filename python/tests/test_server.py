"""The routes Initiative calls: tokens checked and spent before the body is
read, endpoints and hooks answered from their handlers."""

from __future__ import annotations

import base64
import json
import logging
import time
import uuid
from http import HTTPStatus
from pathlib import Path
from typing import Any

import httpx2
import pytest
from cryptography.hazmat.primitives import serialization
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.testclient import TestClient

from initiative_plugin_sdk import server
from initiative_plugin_sdk._jws import b64url_encode
from initiative_plugin_sdk.keys import generate_key, public_jwks, sign_jwt
from initiative_plugin_sdk.server import (
    MANIFEST_PATH,
    EndpointCall,
    HookBodyInvalid,
    HookCall,
    Platform,
    Refused,
    SetupStep,
    SetupSteps,
    plugin_document,
)
from initiative_plugin_sdk.statements import EntitlementStatements
from initiative_plugin_sdk.tokens import CONTEXT_TOKEN_TYPE, JwksCache, TokenVerifier, audience_for

PLATFORM = generate_key("platform-1")
PUBLIC_ID = "acme.tracker"
MANIFEST = {
    "plugin_kind": "container",
    "features": [],
    "service": {"public_id": PUBLIC_ID, "protocol": 1},
}
OPEN = f"plugin.{PUBLIC_ID}.open-tickets"


def refusal(status: int, code: str, detail: str | None = None) -> dict[str, Any]:
    """A refusal's body (RFC 9457)."""
    body = {"title": HTTPStatus(status).phrase, "status": status, "code": code}
    return body | ({"detail": detail} if detail else {})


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
        public_id=PUBLIC_ID, base_url="https://initiative.example.com/api/v1", jwks=JwksCache(keys)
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

    async def email(call: HookCall) -> None:
        seen.append(call)

    async def setup(call: HookCall) -> SetupSteps | dict[str, Any]:
        seen.append(call)
        if call.answers is not None:
            if call.answers.get("location-1") == "none":
                return {"refuse": True, "message": {"en": "Choose where the stock goes."}}
            return {}
        if call.body["values"].get("synced"):
            return {"steps": []}
        location: SetupStep = {
            "title": {"en": "Locations"},
            "questions": [
                {
                    "key": "location-1",
                    "label": {"en": "Main Street"},
                    "options": [
                        {"value": "new", "label": {"en": "A new location: Main Street"}},
                        {"value": "none", "label": {"en": "Nothing"}},
                    ],
                    "value": call.body["values"].get("suggest", "new"),
                }
            ],
        }
        more: list[SetupStep] = [
            {"title": {"en": "More"}} for _ in range(call.body["values"].get("more", 0))
        ]
        intro: SetupStep = {
            "title": {"en": "What syncing does"},
            "text": {"en": "The store's stock follows yours."},
        }
        return {"steps": [intro, location, *more], "submit": {"en": "Sync now"}}

    platform = Platform(
        verifier=verifier,
        hooks={
            "installed": installed,
            "after_connect": after_connect,
            "schedule": schedule,
            "entitlement": entitlement,
            "setup": setup,
            "email": email,
        },
        endpoints={OPEN: open_tickets},
        public={OPEN},
        statements=EntitlementStatements(listing_uid="K7M2QX8N4TVB9C", issuer_key_pem=None),
        jwks={"keys": []},
        document=plugin_document(MANIFEST, version="1.4.0", uid="K7M2QX8N4TVB9C", name="Tracker"),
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
    assert again.json() == refusal(401, "unauthorized", "this token was already used")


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
    assert (refused.status_code, refused.json()) == (409, refusal(409, "PROJECT_CLOSED"))
    failed = post(
        client,
        "/v1/endpoints",
        {"endpoint": OPEN, "params": {"project": "crash"}},
        endpoint_token(),
    )
    assert (failed.status_code, failed.json()) == (500, refusal(500, "internal"))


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


def call_setup(client: TestClient, **body: Any) -> httpx2.Response:
    return post(client, "/v1/hooks/setup", {"connection": "store", **body}, hook_token("setup"))


def test_answers_setup_with_the_steps_to_ask_or_none(client: TestClient, seen: list[Any]) -> None:
    asked = call_setup(client, values={"domain": "shop.example"})
    assert asked.status_code == 200
    assert asked.json()["submit"] == {"en": "Sync now"}
    assert asked.json()["steps"][1]["questions"][0]["value"] == "new"
    assert seen[0].answers is None
    assert call_setup(client, values={"synced": True}).json() == {"steps": []}


def test_hands_setup_the_answers_and_answers_its_refusal(
    client: TestClient, seen: list[Any]
) -> None:
    done = call_setup(client, values={}, answers={"location-1": "new"})
    assert (done.status_code, done.json()) == (200, {})
    assert seen[0].answers == {"location-1": "new"}
    refused = call_setup(client, values={}, answers={"location-1": "none"})
    assert refused.json() == {"refuse": True, "message": {"en": "Choose where the stock goes."}}


def test_answers_500_for_steps_initiative_would_not_take(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.ERROR):
        # A suggestion that is not one of the question's options.
        elsewhere = call_setup(client, values={"suggest": "elsewhere"})
        # More steps than the contract's cap.
        many = call_setup(client, values={"more": 7})
    assert (elsewhere.status_code, elsewhere.json()) == (500, refusal(500, "internal"))
    assert many.status_code == 500
    assert 'steps/1/questions/0/value "elsewhere" is not one of its options' in caplog.text
    assert "steps: 9, more than 8" in caplog.text


def test_refuses_setup_answers_that_are_not_each_a_key_and_a_value(
    client: TestClient, seen: list[Any]
) -> None:
    bad = call_setup(client, values={}, answers={"location-1": 3})
    assert (bad.status_code, bad.json()) == (
        400,
        refusal(400, "invalid-request", "not a setup call"),
    )
    assert seen == []


def test_holds_setup_answers_to_the_contracts_caps() -> None:
    contract = Path(__file__).resolve().parents[2] / "manifest.contract.json"
    caps = json.loads(contract.read_text(encoding="utf-8"))["caps"]
    assert (
        server.SETUP_STEPS,
        server.SETUP_QUESTIONS,
        server.SETUP_OPTIONS,
        server.SETUP_TEXT_LENGTH,
        server.TEXT_LENGTH,
        server.OPTION_VALUE_LENGTH,
    ) == (
        caps["setupSteps"],
        caps["setupQuestions"],
        caps["setupOptions"],
        caps["setupTextLength"],
        caps["textLength"],
        caps["optionValueLength"],
    )


def test_refuses_a_hook_token_minted_for_another_hook(client: TestClient) -> None:
    assert post(client, "/v1/hooks/installed", {}, hook_token("uninstalled")).status_code == 401


def test_refuses_a_statement_before_its_handler_runs(client: TestClient, seen: list[Any]) -> None:
    answer = post(client, "/v1/hooks/entitlement", {"statement": "abc"}, hook_token("entitlement"))
    assert (answer.status_code, answer.json()) == (
        422,
        refusal(422, "statement-refused", "no-key"),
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
            public_id=PUBLIC_ID,
            base_url="https://initiative.example.com/api/v1",
            jwks=JwksCache(keys),
        ),
        hooks={"entitlement": entitlement},
        jwks={"keys": []},
    )
    client = TestClient(Starlette(routes=platform.routes()))
    body = {"statement": "abc", "values": {"active": True}}

    answer = post(client, "/v1/hooks/entitlement", body, hook_token("entitlement"))

    assert (answer.status_code, answer.json()) == (
        422,
        refusal(422, "statement-refused", "no-key"),
    )
    assert seen == []


def test_refuses_a_body_too_large_after_checking_the_token(client: TestClient) -> None:
    big = {"endpoint": OPEN, "params": {"blob": "x" * (5 * 1024 * 1024)}}
    assert post(client, "/v1/endpoints", big, None).status_code == 401
    assert post(client, "/v1/endpoints", big, endpoint_token()).status_code == 413


RECEIVED = b"From: alice@example.com\r\nSubject: Caf\xc3\xa9\r\n\r\nSee attached.\r\n"


def call_email(client: TestClient, body: Any) -> httpx2.Response:
    return post(client, "/v1/hooks/email", body, hook_token("email"))


def test_hands_the_email_hook_the_member_and_the_message_decoded(
    client: TestClient, seen: list[Any]
) -> None:
    message = base64.b64encode(RECEIVED).decode()
    assert call_email(client, {"member": "uref_alice", "message": message}).status_code == 204
    assert (seen[0].community_ref, seen[0].member, seen[0].message) == (
        "gref_1",
        "uref_alice",
        RECEIVED,
    )


def test_refuses_an_email_hook_body_that_is_not_one(client: TestClient, seen: list[Any]) -> None:
    for body in (
        {"message": "QQ=="},
        {"member": "uref_alice"},
        {"member": "uref_alice", "message": "not base64!"},
    ):
        answer = call_email(client, body)
        assert (answer.status_code, answer.json()) == (
            400,
            refusal(400, "invalid-request", "not an email call"),
        )
    assert seen == []


def test_takes_an_email_over_5_mb_where_every_other_hook_refuses_it(
    client: TestClient, seen: list[Any]
) -> None:
    message = base64.b64encode(b"x" * (6 * 1024 * 1024)).decode()
    assert call_email(client, {"member": "uref_alice", "message": message}).status_code == 204
    assert len(seen[0].message) == 6 * 1024 * 1024
    assert (
        post(client, "/v1/hooks/installed", {"x": message}, hook_token("installed")).status_code
        == 413
    )
    over = {"member": "uref_alice", "message": "x" * (36 * 1024 * 1024)}
    assert call_email(client, over).status_code == 413
    assert len(seen) == 1


def test_serves_the_plug_ins_keys_when_given(client: TestClient) -> None:
    assert client.get("/.well-known/jwks.json").json() == {"keys": []}


def test_serves_its_document_naming_the_release_it_is(client: TestClient) -> None:
    assert client.get(MANIFEST_PATH).json() == {
        "protocol_version": 1,
        "public_id": PUBLIC_ID,
        "kind": "plugin",
        "uid": "K7M2QX8N4TVB9C",
        "name": "Tracker",
        "version": "1.4.0",
        "definition": MANIFEST,
    }


def test_a_document_names_its_release() -> None:
    # A deployment runs only a release its catalog holds, so a build that
    # cannot say which it is would never run.
    with pytest.raises(ValueError):
        plugin_document(MANIFEST, version=" ")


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
            public_id=PUBLIC_ID,
            base_url="https://initiative.example.com/api/v1",
            jwks=JwksCache(keys),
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
        assert answer.json() == refusal(422, "statement-refused", "community")
        assert seen == []
