"""The typed client: scopes checked before sending, answers checked on arrival."""

from __future__ import annotations

import httpx2
import pytest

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
        initiative("tags:read", httpx2.Response(200, json=[TAG]), sent)
        .as_installation("gref_1")
        .api
    )
    assert await api.list_tags() == [TAG]
    assert sent[-1].url.path == "/api/v1/c/0/tags/"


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
        initiative("tags:write", httpx2.Response(200, json=[TAG]), sent)
        .as_installation("gref_1")
        .api
    )
    assert await api.list_tags() == [TAG]


async def test_refuses_an_answer_not_of_the_published_shape() -> None:
    sent: list[httpx2.Request] = []
    wrong = {**TAG, "id": "one"}
    api = (
        initiative("tags:read", httpx2.Response(200, json=[wrong]), sent)
        .as_installation("gref_1")
        .api
    )
    with pytest.raises(ResponseShapeError) as failed:
        await api.list_tags()
    assert "list_tags" in str(failed.value)


async def test_raises_initiatives_refusal() -> None:
    sent: list[httpx2.Request] = []
    api = (
        initiative("tags:read", httpx2.Response(404, json={"detail": "NOT_FOUND"}), sent)
        .as_installation("gref_1")
        .api
    )
    with pytest.raises(InitiativeApiError) as failed:
        await api.list_tags()
    assert (failed.value.status, failed.value.detail) == (404, "NOT_FOUND")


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
