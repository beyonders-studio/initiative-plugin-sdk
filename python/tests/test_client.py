"""The client: tokens cached and shared, a 401 sent once more, scopes checked
before sending, paging kept on Initiative's origin, no cookies carried."""

from __future__ import annotations

import asyncio
import json
from typing import Any
from urllib.parse import parse_qs

import httpx2
import pytest

from initiative_plugin_sdk._jws import b64url_decode
from initiative_plugin_sdk.client import (
    Initiative,
    InitiativeApiError,
    InitiativeUnavailable,
    MissingScope,
    grants,
    new_http_client,
)
from initiative_plugin_sdk.keys import generate_key

BASE = "https://initiative.example.com/api/v1"
TOKEN_URL = f"{BASE}/plugin-platform/oauth/token"
KEY = generate_key("plugin-1")


class Initiative_:
    """A stand-in for Initiative: issues tokens and answers routes by ``METHOD path``."""

    def __init__(self) -> None:
        self.sent: list[httpx2.Request] = []
        self.issued = 0
        self.scope = "projects:write"
        self.routes: dict[str, Any] = {}
        self.clock = 1_780_000_000.0

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        self.sent.append(request)
        if str(request.url) == TOKEN_URL:
            self.issued += 1
            return httpx2.Response(
                200,
                json={
                    "access_token": f"token-{self.issued}",
                    "token_type": "Bearer",
                    "expires_in": 600,
                    "scope": self.scope,
                },
                headers={"Set-Cookie": "tracking=1; Path=/"},
            )
        route = self.routes.get(f"{request.method} {request.url.path}")
        if route is None:
            return httpx2.Response(404, json={"code": "not_found"})
        return route(request) if callable(route) else route

    def initiative(self, **options: Any) -> Initiative:
        return Initiative(
            base_url=BASE,
            public_id="acme.tracker",
            key=KEY,
            http=new_http_client(transport=httpx2.MockTransport(self.answer)),
            clock=lambda: self.clock,
            **options,
        )

    def token_forms(self) -> list[dict[str, list[str]]]:
        return [parse_qs(one.content.decode()) for one in self.sent if str(one.url) == TOKEN_URL]

    def calls(self) -> list[httpx2.Request]:
        return [one for one in self.sent if str(one.url) != TOKEN_URL]


@pytest.fixture
def initiative() -> Initiative_:
    return Initiative_()


def decode(jwt: str) -> dict[str, Any]:
    return json.loads(b64url_decode(jwt.split(".")[1]))


async def test_asks_for_an_installation_token_with_an_assertion(initiative: Initiative_) -> None:
    initiative.routes["GET /api/v1/c/0/projects/"] = httpx2.Response(200, json=[])
    client = initiative.initiative().as_installation("gref_1", initiative=4)
    assert await client.request("GET", "/projects/", scope="projects:read") == []
    [form] = initiative.token_forms()
    assert form["grant_type"] == ["client_credentials"]
    assert form["installation"] == ["gref_1"]
    assert form["resource"] == ["urn:initiative:initiative:4"]
    assertion = decode(form["client_assertion"][0])
    assert assertion["aud"] == TOKEN_URL
    assert assertion["iss"] == assertion["sub"] == "acme.tracker"


async def test_asks_for_a_member_token_with_the_member_as_subject(initiative: Initiative_) -> None:
    initiative.routes["GET /api/v1/c/0/projects/"] = httpx2.Response(200, json=[])
    client = initiative.initiative().as_member("gref_1", "uref_alice", purpose="reminders")
    await client.request("GET", "/projects/", scope="projects:read")
    [form] = initiative.token_forms()
    assertion = decode(form["assertion"][0])
    assert (assertion["sub"], assertion["installation"], assertion["purpose"]) == (
        "uref_alice",
        "gref_1",
        "reminders",
    )


async def test_caches_tokens_and_shares_one_request_between_callers(
    initiative: Initiative_,
) -> None:
    initiative.routes["GET /api/v1/c/0/projects/"] = httpx2.Response(200, json=[])
    client = initiative.initiative().as_installation("gref_1")
    await asyncio.gather(
        *(client.request("GET", "/projects/", scope="projects:read") for _ in range(5))
    )
    assert initiative.issued == 1
    initiative.clock += 600 - 30
    await client.request("GET", "/projects/", scope="projects:read")
    assert initiative.issued == 2


async def test_a_cancelled_caller_leaves_the_token_request_to_the_others(
    initiative: Initiative_,
) -> None:
    sdk = initiative.initiative()
    first, second = (asyncio.create_task(sdk.token(None)) for _ in range(2))
    await asyncio.sleep(0)
    first.cancel()
    assert (await second).token == "token-1"
    assert first.cancelled()


async def test_drops_expired_tokens_from_the_cache(initiative: Initiative_) -> None:
    initiative.routes["GET /api/v1/c/0/projects/"] = httpx2.Response(200, json=[])
    sdk = initiative.initiative()
    for community in range(5):
        await sdk.as_installation(f"gref_{community}").request(
            "GET", "/projects/", scope="projects:read"
        )
    initiative.clock += 601
    await sdk.as_installation("gref_new").request("GET", "/projects/", scope="projects:read")
    assert len(sdk._cache) == 1


async def test_sends_a_call_answered_401_once_more_on_a_fresh_token(
    initiative: Initiative_,
) -> None:
    answers = iter([httpx2.Response(401, json={"code": "expired"}), httpx2.Response(200, json=[])])
    initiative.routes["GET /api/v1/c/0/projects/"] = lambda request: next(answers)
    await (
        initiative.initiative()
        .as_installation("gref_1")
        .request("GET", "/projects/", scope="projects:read")
    )
    assert [one.headers["authorization"] for one in initiative.calls()] == [
        "Bearer token-1",
        "Bearer token-2",
    ]


async def test_sends_nothing_a_token_does_not_cover(initiative: Initiative_) -> None:
    client = initiative.initiative().as_installation("gref_1")
    with pytest.raises(MissingScope) as missing:
        await client.request("GET", "/files/", scope="files:read")
    assert missing.value.scope == "files:read"
    assert initiative.calls() == []


def test_writing_implies_reading() -> None:
    assert grants(["projects:write"], "projects:read")
    assert not grants(["projects:read"], "projects:write")


async def test_raises_initiatives_refusal(initiative: Initiative_) -> None:
    refusal = {
        "code": "REQUEST_INVALID",
        "detail": "1 field is wrong",
        "params": {"count": 1},
        "errors": [{"detail": "Too long", "pointer": "#/state", "code": "too_long"}],
    }
    initiative.routes["POST /api/v1/plugin-platform/installation/config-status"] = httpx2.Response(
        422, json={"title": "Unprocessable Content", "status": 422, **refusal}
    )
    with pytest.raises(InitiativeApiError) as failed:
        await initiative.initiative().as_installation("gref_1").report_config_status("ok")
    assert failed.value.status == 422
    assert {name: getattr(failed.value, name) for name in refusal} == refusal
    assert not failed.value.retryable


async def test_follows_no_redirect_and_takes_none_for_an_answer(initiative: Initiative_) -> None:
    initiative.routes["GET /api/v1/plugin-platform/installation/config"] = httpx2.Response(
        302, headers={"Location": "https://elsewhere.example/login"}
    )
    with pytest.raises(InitiativeUnavailable) as failed:
        await initiative.initiative().as_installation("gref_1").config()
    assert failed.value.status == 302
    assert [one.url.host for one in initiative.calls()] == ["initiative.example.com"]


async def test_keeps_no_cookies_between_calls(initiative: Initiative_) -> None:
    initiative.routes["GET /api/v1/c/0/projects/"] = httpx2.Response(200, json=[])
    sdk = initiative.initiative()
    await sdk.as_installation("gref_1").request("GET", "/projects/", scope="projects:read")
    await sdk.as_installation("gref_2").request("GET", "/projects/", scope="projects:read")
    assert all("cookie" not in one.headers for one in initiative.sent)


async def test_follows_pages_but_never_off_initiatives_origin(initiative: Initiative_) -> None:
    pages = iter(
        [
            httpx2.Response(
                200,
                json={"items": [{"installation": "gref_1", "active": True}]},
                headers={"Link": '</api/v1/plugin-platform/installations?page=2>; rel="next"'},
            ),
            httpx2.Response(200, json={"items": [{"installation": "gref_2", "active": False}]}),
        ]
    )
    initiative.routes["GET /api/v1/plugin-platform/installations"] = lambda request: next(pages)
    found = await initiative.initiative().installations()
    assert [(one.installation, one.active) for one in found] == [
        ("gref_1", True),
        ("gref_2", False),
    ]

    initiative.routes["GET /api/v1/plugin-platform/installations"] = httpx2.Response(
        200,
        json={"items": []},
        headers={"Link": '<https://elsewhere.example/next>; rel="next"'},
    )
    with pytest.raises(InitiativeApiError):
        await initiative.initiative().installations()
    assert not any(one.url.host == "elsewhere.example" for one in initiative.sent)


def test_refuses_a_moderator_token_not_narrowed_to_an_initiative(initiative: Initiative_) -> None:
    sdk = initiative.initiative()
    with pytest.raises(ValueError):
        sdk.as_installation("gref_1", level="moderator")
    with pytest.raises(ValueError):
        sdk.as_installation("gref_1", initiative=4, level="community_admin")
    assert sdk.as_installation("gref_1", initiative=4, level="moderator").grant.level == "moderator"


async def test_writes_and_reads_values_on_items(initiative: Initiative_) -> None:
    initiative.routes["PUT /api/v1/plugin-platform/installation/properties"] = lambda request: (
        httpx2.Response(200, json={"values": json.loads(request.content)["values"]})
    )
    initiative.routes["GET /api/v1/plugin-platform/installation/properties"] = lambda request: (
        httpx2.Response(
            200, json={"items": [{"entity_type": "task", "entity_id": 7, "values": {"a": 1}}]}
        )
    )
    client = initiative.initiative().as_installation("gref_1")
    assert await client.set_properties("task", 7, {"a": 1}) == {"a": 1}
    assert await client.properties("task", [7, 8]) == {7: {"a": 1}}
    [_, read] = initiative.calls()
    assert read.url.params.get_list("entity_ids") == ["7", "8"]


async def test_reads_what_plugins_bring_to_automations_once_per_change(
    initiative: Initiative_,
) -> None:
    initiative.routes["GET /api/v1/plugin-platform/automations"] = lambda request: (
        httpx2.Response(304)
        if request.headers.get("if-none-match") == '"v1"'
        else httpx2.Response(
            200, json={"items": [{"public_id": "acme.github"}]}, headers={"ETag": '"v1"'}
        )
    )
    client = initiative.initiative().as_installation("gref_1")
    assert await client.plugin_automations() == ([{"public_id": "acme.github"}], '"v1"')
    assert await client.plugin_automations('"v1"') is None
