"""The typed client: scopes checked before sending, answers checked on arrival."""

from __future__ import annotations

import httpx2
import pytest

from initiative_plugin_sdk.api.models import WebhookSubscriptionCreate, WebhookSubscriptionUpdate
from initiative_plugin_sdk.api.operations import PluginApi
from initiative_plugin_sdk.api.runtime import ResponseShapeError
from initiative_plugin_sdk.client import (
    Initiative,
    InitiativeApiError,
    MissingScope,
    new_http_client,
)
from initiative_plugin_sdk.keys import generate_key

BASE = "https://initiative.example.com/api/v1"
TAG = {
    "name": "urgent",
    "color": "#f00",
    "id": 1,
    "community_id": "gref_1",
    "initiative_id": None,
    "type": None,
    "position": 0,
    "options": None,
    "currency": None,
    "counter": None,
    "uses": 0,
    "created_at": "2026-12-01T00:00:00Z",
    "updated_at": "2026-12-01T00:00:00Z",
}


def initiative(scope: str, answer: httpx2.Response, sent: list[httpx2.Request]) -> Initiative:
    def handle(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        if request.url.path.endswith("/oauth/token"):
            return httpx2.Response(
                200,
                json={
                    "access_token": "t",
                    "token_type": "Bearer",
                    "expires_in": 600,
                    "scope": scope,
                },
            )
        return answer

    return Initiative(
        base_url=BASE,
        public_id="acme.tracker",
        key=generate_key("p-1"),
        http=new_http_client(transport=httpx2.MockTransport(handle)),
    )


async def test_answers_a_checked_body() -> None:
    sent: list[httpx2.Request] = []
    api = (
        initiative("tags:read", httpx2.Response(200, json={"items": [TAG]}), sent)
        .as_installation("gref_1")
        .api
    )
    assert await api.list_tags() == {"items": [TAG]}
    assert sent[-1].url.path == "/api/v1/c/0/tags"


async def test_sends_nothing_the_token_does_not_cover() -> None:
    sent: list[httpx2.Request] = []
    api = (
        initiative("projects:read", httpx2.Response(200, json=[]), sent)
        .as_installation("gref_1")
        .api
    )
    with pytest.raises(MissingScope):
        await api.list_tags()
    assert all(request.url.path.endswith("/oauth/token") for request in sent)


async def test_writing_covers_reading() -> None:
    sent: list[httpx2.Request] = []
    api = (
        initiative("tags:write", httpx2.Response(200, json={"items": [TAG]}), sent)
        .as_installation("gref_1")
        .api
    )
    assert await api.list_tags() == {"items": [TAG]}


async def test_refuses_an_answer_not_of_the_published_shape() -> None:
    sent: list[httpx2.Request] = []
    wrong = {**TAG, "id": "one"}
    api = (
        initiative("tags:read", httpx2.Response(200, json={"items": [wrong]}), sent)
        .as_installation("gref_1")
        .api
    )
    with pytest.raises(ResponseShapeError) as failed:
        await api.list_tags()
    assert "list_tags" in str(failed.value)


async def test_hands_on_a_value_initiative_has_added_to_a_list() -> None:
    added = {**TAG, "type": "constellation"}
    api = (
        initiative("tags:read", httpx2.Response(200, json={"items": [added]}), [])
        .as_installation("gref_1")
        .api
    )
    assert await api.list_tags() == {"items": [added]}


async def test_sends_nothing_for_a_value_that_would_take_the_call_to_another_route() -> None:
    sent: list[httpx2.Request] = []
    client = initiative(
        "tasks:read plugins:acme.github", httpx2.Response(200, json={}), sent
    ).as_installation("gref_1")
    for value in ("", ".", ".."):
        with pytest.raises(ValueError, match="task_id can't be"):
            await client.api.read_task(task_id=value)
        with pytest.raises(ValueError, match="endpoint_id can't be"):
            await client.call_plugin("acme.github", value)
        with pytest.raises(ValueError, match="connection_ref can't be"):
            await client.connection_token(value)
    assert sent == []


async def test_raises_initiatives_refusal() -> None:
    sent: list[httpx2.Request] = []
    api = (
        initiative(
            "tags:read",
            httpx2.Response(404, json={"code": "NOT_FOUND", "detail": "Tag not found"}),
            sent,
        )
        .as_installation("gref_1")
        .api
    )
    with pytest.raises(InitiativeApiError) as failed:
        await api.list_tags()
    assert str(failed.value) == "Initiative answered 404 NOT_FOUND: Tag not found"
    assert (failed.value.code, failed.value.detail) == ("NOT_FOUND", "Tag not found")


async def test_a_tool_scope_is_matched_by_its_uid() -> None:
    sent: list[httpx2.Request] = []
    api = (
        initiative("rows.K7M2QX8N4TVB9C:read", httpx2.Response(404, json={}), sent)
        .as_installation("gref_1")
        .api
    )
    with pytest.raises(InitiativeApiError):
        await api.read_plugin_tool(kind="rows.K7M2QX8N4TVB9C")
    with pytest.raises(MissingScope):
        await api.read_plugin_tool(kind="rows.ZZZZZZZZZZZZZZ")


async def test_a_kind_with_no_scope_of_its_own_takes_its_tools() -> None:
    sent: list[httpx2.Request] = []
    api = (
        initiative(
            "rows.K7M2QX8N4TVB9C:write", httpx2.Response(200, json={"updated_count": 1}), sent
        )
        .as_installation("gref_1")
        .api
    )
    body = {"entity_ids": [1], "changes": {"name": "Spent"}}
    await api.edit_entities(entity_type="row.K7M2QX8N4TVB9C", body=body)
    with pytest.raises(MissingScope):
        await api.edit_entities(entity_type="row.ZZZZZZZZZZZZZZ", body=body)
    with pytest.raises(MissingScope):
        await api.edit_entities(entity_type="tag", body=body)
    edits = [r.url.path for r in sent if not r.url.path.endswith("/oauth/token")]
    assert len(edits) == 1 and edits[0].endswith("/edit/row.K7M2QX8N4TVB9C/bulk")


async def test_a_subscription_needs_the_scope_of_each_event_type_it_names() -> None:
    sent: list[httpx2.Request] = []

    def api(scope: str) -> PluginApi:
        answer = httpx2.Response(409, json={"code": "SENT"})
        return initiative(scope, answer, sent).as_installation("gref_1").api

    def subscribing(*event_types: str) -> WebhookSubscriptionCreate:
        return {"target_url": "https://acme.example.com/hook", "event_types": list(event_types)}

    # projects:write reads tasks; another plug-in's event is Initiative's to decide.
    with pytest.raises(InitiativeApiError):
        await api("projects:write").create_subscription(
            body=subscribing("tasks.updated", "plugin.acme.github.pushed")
        )
    with pytest.raises(MissingScope) as missing:
        await api("projects:write").create_subscription(
            body=subscribing("tasks.updated", "calendar_events.created")
        )
    assert missing.value.scope == "calendars:read"
    # A tool plug-in's events need its tool's scope.
    with pytest.raises(InitiativeApiError):
        await api("rows.k7m2qx8n4tvb9c:read").create_subscription(
            body=subscribing("row.k7m2qx8n4tvb9c.updated")
        )
    with pytest.raises(MissingScope):
        await api("projects:read").create_subscription(
            body=subscribing("row.k7m2qx8n4tvb9c.updated")
        )
    # A rewrite naming none needs one of them.
    moved: WebhookSubscriptionUpdate = {"target_url": "https://acme.example.com/moved"}
    with pytest.raises(MissingScope):
        await api("sharing:write").update_subscription(subscription_id=1, body=moved)
    with pytest.raises(InitiativeApiError):
        await api("projects:read").update_subscription(subscription_id=1, body=moved)
    calls = [r.url.path for r in sent if not r.url.path.endswith("/oauth/token")]
    assert calls == [
        "/api/v1/c/0/webhooks/subscriptions",
        "/api/v1/c/0/webhooks/subscriptions",
        "/api/v1/c/0/webhooks/subscriptions/1",
    ]


async def test_a_plug_in_may_send_each_call_its_own_way() -> None:
    from pydantic import ValidationError

    from initiative_plugin_sdk.api.operations import PluginApi
    from initiative_plugin_sdk.api.runtime import Call

    class Mine(Exception):
        pass

    sent: list[tuple[Call, frozenset[str]]] = []

    class OwnWay(PluginApi):
        def __init__(self, answer: httpx2.Response) -> None:
            super().__init__()
            self.answer = answer

        async def send_call(self, call: Call) -> httpx2.Response:
            sent.append((call, call.scopes()))
            return self.answer

        def call_refused(self, call: Call, response: httpx2.Response) -> Exception:
            return Mine(call.operation.id, response.status_code)

        def call_misshapen(self, call: Call, error: ValidationError) -> Exception:
            return Mine(call.operation.id, "shape")

    assert await OwnWay(httpx2.Response(200, json={"items": [TAG]})).list_tags() == {"items": [TAG]}
    call, scopes = sent[0]
    assert (call.operation.id, call.path, scopes) == ("list_tags", "/tags", {"tags:read"})
    assert not call.scopes_follow_token

    with pytest.raises(Mine) as refused:
        await OwnWay(httpx2.Response(404, json={"code": "NOT_FOUND"})).read_project(project_id=7)
    assert refused.value.args == ("read_project", 404)
    assert sent[1][0].path == "/projects/7"

    with pytest.raises(Mine) as misshapen:
        await OwnWay(httpx2.Response(200, json={"nope": 1})).list_tags()
    assert misshapen.value.args == ("list_tags", "shape")


async def test_the_default_way_needs_a_client() -> None:
    from initiative_plugin_sdk.api.operations import PluginApi

    with pytest.raises(TypeError, match="send_call"):
        await PluginApi().list_tags()


def test_each_kind_edit_entities_takes_has_its_changes() -> None:
    from initiative_plugin_sdk.api.operations import OPERATIONS
    from initiative_plugin_sdk.api.resources import CHANGES
    from initiative_plugin_sdk.api.runtime import ScopeBy

    scope = OPERATIONS["edit_entities"].scope
    assert isinstance(scope, ScopeBy)
    assert set(CHANGES) == set(scope.scopes)
    assert CHANGES["task"]["task_status_id"]["type"] == "int"
