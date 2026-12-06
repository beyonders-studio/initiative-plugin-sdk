"""A plug-in's MCP server: its own routes as tools, default-deny, shaped for
a model, each call going through the route as the person who signed the
client in."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated, Any

import pytest
from fastapi import Cookie, Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from starlette.responses import Response
from starlette.testclient import TestClient

from initiative_plugin_sdk.keys import generate_key
from initiative_plugin_sdk.web.mcp import McpServer, build_server, mount, route_key
from initiative_plugin_sdk.web.oauth import Admitted, McpAuthorization
from initiative_plugin_sdk.web.sealing import Sealer
from initiative_plugin_sdk.web.sessions import (
    PlaceRefused,
    SessionClaims,
    SessionPlace,
    SessionRefused,
    Sessions,
    Via,
)

ORIGIN = "https://hoard.example"
SESSIONS = Sessions(app="hoard", key=generate_key("s-1"), cookie_secure=True)
WHOLE = SessionPlace(
    organization_id=7,
    community_ref="gref_1",
    member_ref="uref_alice",
    page="stock",
    initiative_id=None,
    admin=False,
)
CASTLE = SessionPlace(
    organization_id=7,
    community_ref="gref_1",
    member_ref="uref_alice",
    page="stock",
    initiative_id=4,
    admin=False,
)


class NoSignIns:
    def start(self, request: Any, pending: Any) -> Response:
        raise AssertionError("not signing in here")

    async def renew(self, renewal: str, *, client_key: str, user_agent: str | None) -> Admitted:
        raise AssertionError("not renewing here")

    async def end(self, renewal: str, *, misused: bool) -> None:
        raise AssertionError("not ending here")

    async def spend(self, key: str, *, until: int) -> bool:
        raise AssertionError("not spending here")


class Lot(BaseModel):
    """A lot of stock."""

    code: str = Field(description="The lot's code, as ``printed``.")


class Count(BaseModel):
    lots: list[Lot]


class Unused(BaseModel):
    note: str


def _session(request: Request) -> SessionClaims:
    try:
        return SESSIONS.from_request(
            request,
            route=route_key(request.scope["endpoint"]),
            mcp_routes=request.app.state.mcp_routes,
        )
    except PlaceRefused:
        raise HTTPException(status_code=403, detail="NOT_THERE") from None
    except SessionRefused:
        raise HTTPException(status_code=401, detail="NOT_AUTHENTICATED") from None


Session = Annotated[SessionClaims, Depends(_session)]


def _app() -> tuple[FastAPI, McpServer]:
    served: list[Any] = []

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        async with served[0].lifespan(served[0]):
            yield

    app = FastAPI(lifespan=lifespan)

    @app.get("/api/v1/me", tags=["auth"])
    async def read_me(claims: Session, request: Request) -> dict[str, Any]:
        """Who signed the client in, per :func:`read_me`."""
        return {
            "member_ref": claims.member_ref,
            "organization_id": claims.organization_id,
            "initiative_id": claims.initiative_id,
            "headers": sorted(request.headers.keys()),
        }

    @app.post("/api/v1/counts", tags=["stock"])
    async def count_lots(
        body: Count,
        claims: Session,
        initiative_id: int | None = None,
        hoard_session: Annotated[str | None, Cookie()] = None,
    ) -> Count:
        return body

    @app.get("/api/v1/places", tags=["auth"])
    async def read_places(request: Request) -> list[list[int | None]]:
        """Where the client may act."""
        session = SESSIONS.places_from_request(
            request,
            route=route_key(request.scope["endpoint"]),
            mcp_routes=request.app.state.mcp_routes,
        )
        return [[place.organization_id, place.initiative_id] for place in session.places]

    @app.get("/api/v1/jobs", tags=["jobs"])
    async def list_jobs(claims: Session) -> list[str]:
        return []

    server = build_server(
        app,
        name="hoard",
        instructions="Hoard.",
        tools=lambda route, name: name in {"read_me", "count_lots", "read_places"},
        place_free={"read_places"},
        describe=lambda name: "Count lots." if name == "count_lots" else None,
    )
    app.state.mcp_routes = server.routes
    authorization = McpAuthorization(
        origin=ORIGIN,
        sessions=SESSIONS,
        sealer=Sealer("s" * 32, namespace="hoard"),
        sign_ins=NoSignIns(),
    )
    served.append(mount(app, server, authorization))
    return app, server


@pytest.fixture
def client() -> Any:
    app, _ = _app()
    with TestClient(app, base_url=ORIGIN) as client:
        yield client


def _token(via: Via = "mcp") -> str:
    return SESSIONS.mint(WHOLE, CASTLE, via=via)


def _call(client: TestClient, method: str, path: str = "/api/v1/mcp/", **params: Any) -> Any:
    return client.post(
        path,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={
            "Authorization": f"Bearer {_token()}",
            "Accept": "application/json, text/event-stream",
        },
    )


def test_only_the_routes_named_are_tools_and_each_is_named_after_its_function() -> None:
    _, server = _app()

    assert server.tools == {"read_me", "count_lots", "read_places"}
    assert server.routes == {
        f"{__name__}._app.<locals>.read_me",
        f"{__name__}._app.<locals>.count_lots",
        f"{__name__}._app.<locals>.read_places",
    }


def test_a_tool_is_shaped_for_a_model(client: TestClient) -> None:
    listed = _call(client, "tools/list")

    assert listed.status_code == 200, listed.text
    tools = {tool["name"]: tool for tool in listed.json()["result"]["tools"]}
    assert set(tools) == {"read_me", "count_lots", "read_places"}
    me, count = tools["read_me"], tools["count_lots"]
    assert me["description"].startswith("Who signed the client in, per `read_me`.")
    assert count["description"] == "Count lots."
    assert "outputSchema" not in me and "outputSchema" not in count
    schema = json.dumps(count["inputSchema"])
    assert "hoard_session" not in schema
    assert '"title"' not in schema
    assert "The lot's code, as `printed`." in schema


def test_a_tool_takes_the_place_it_acts_in_but_a_place_free_one(client: TestClient) -> None:
    listed = _call(client, "tools/list").json()["result"]["tools"]
    tools = {tool["name"]: tool["inputSchema"] for tool in listed}

    me, count, places = tools["read_me"], tools["count_lots"], tools["read_places"]
    assert set(me["properties"]) == {"organization_id", "initiative_id"}
    assert me["required"] == ["organization_id"]
    assert "list" in me["properties"]["organization_id"]["description"]
    # The route's own initiative_id is kept, and the place's is named apart.
    assert {"initiative_id", "place_initiative_id", "organization_id"} <= set(count["properties"])
    assert "place" in count["properties"]["place_initiative_id"]["description"]
    assert not places.get("properties")


def test_a_tool_calls_its_route_as_the_person_who_signed_the_client_in(
    client: TestClient,
) -> None:
    def me(**place: int) -> dict[str, Any]:
        called = _call(client, "tools/call", name="read_me", arguments=place)
        assert called.status_code == 200, called.text
        result = called.json()["result"]
        assert result.get("isError") is not True, result
        return json.loads(result["content"][0]["text"])

    whole, castle = me(organization_id=7), me(organization_id=7, initiative_id=4)

    assert (whole["member_ref"], whole["organization_id"], whole["initiative_id"]) == (
        "uref_alice",
        7,
        None,
    )
    assert castle["initiative_id"] == 4


def test_a_tool_acting_where_the_client_may_not_is_refused(client: TestClient) -> None:
    called = _call(
        client, "tools/call", name="read_me", arguments={"organization_id": 7, "initiative_id": 5}
    )

    result = called.json()["result"]
    assert result["isError"] is True
    assert "403" in result["content"][0]["text"]


def test_a_place_free_tool_reads_every_place(client: TestClient) -> None:
    called = _call(client, "tools/call", name="read_places", arguments={})

    result = called.json()["result"]
    assert json.loads(result["content"][0]["text"]) == {"result": [[7, None], [7, 4]]}


def test_a_tool_call_carries_only_the_session_the_gate_checked(client: TestClient) -> None:
    called = client.post(
        "/api/v1/mcp/",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "read_me", "arguments": {"organization_id": 7}},
        },
        headers={
            "Authorization": f"Bearer {_token()}",
            "Accept": "application/json, text/event-stream",
            "X-Forwarded-For": "203.0.113.9",
            "X-Custom": "from-the-client",
            "Origin": ORIGIN,
        },
    )

    me = json.loads(called.json()["result"]["content"][0]["text"])
    assert {"authorization", "place-organization-id"} <= set(me["headers"])
    for sent_by_the_client in ("x-forwarded-for", "x-custom", "origin"):
        assert sent_by_the_client not in me["headers"]


def test_the_server_answers_without_its_trailing_slash(client: TestClient) -> None:
    assert _call(client, "tools/list", path="/api/v1/mcp").status_code == 200


def test_an_mcp_clients_session_reaches_only_the_tools(client: TestClient) -> None:
    bearer = {"Authorization": f"Bearer {_token()}", "Place-Organization-Id": "7"}

    assert client.get("/api/v1/me", headers=bearer).status_code == 200
    assert client.get("/api/v1/jobs", headers=bearer).status_code == 401


def test_two_tools_answered_by_functions_of_one_name_are_refused() -> None:
    app = FastAPI()

    def make(path: str) -> None:
        @app.get(path, operation_id=f"op{path.replace('/', '_')}")
        async def read_thing() -> dict[str, str]:
            return {}

    make("/a")
    make("/b")

    with pytest.raises(ValueError, match="read_thing"):
        build_server(app, name="x", instructions="", tools=lambda route, name: True)


def test_a_place_free_name_that_is_no_tool_is_refused() -> None:
    app = FastAPI()

    @app.get("/a")
    async def read_a() -> dict[str, str]:
        return {}

    with pytest.raises(ValueError, match="read_b"):
        build_server(
            app, name="x", instructions="", tools=lambda route, name: True, place_free={"read_b"}
        )
