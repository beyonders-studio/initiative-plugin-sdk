"""Sessions, CSRF and sealing for the plug-in's own pages."""

from __future__ import annotations

import time
from dataclasses import replace

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route, WebSocketRoute
from starlette.testclient import TestClient
from starlette.websockets import WebSocket, WebSocketDisconnect

from initiative_plugin_sdk.keys import generate_key
from initiative_plugin_sdk.web.csrf import SameOriginOnly
from initiative_plugin_sdk.web.framing import frame_ancestors
from initiative_plugin_sdk.web.sealing import Sealer, Unsealable
from initiative_plugin_sdk.web.sessions import (
    PlaceRefused,
    SessionPlace,
    SessionRefused,
    Sessions,
    route_key,
)

NOW = 1_780_000_000


def sessions(clock: float = NOW, **options: object) -> Sessions:
    return Sessions(
        app="hoard", key=generate_key("s-1"), cookie_secure=True, clock=lambda: clock, **options
    )  # type: ignore[arg-type]


PLACE = SessionPlace(
    organization_id=7,
    community_ref="gref_1",
    member_ref="uref_alice",
    page="stock",
    initiative_id=4,
    admin=True,
    permissions=("use", "prices"),
)


def mint(store: Sessions, **options: object) -> str:
    return store.mint(PLACE, **options)  # type: ignore[arg-type]


def test_a_session_round_trips_with_the_plug_ins_own_claims() -> None:
    store = sessions()
    claims = store.verify(mint(store, extra={"theme": "dark"}))
    assert (claims.organization_id, claims.member_ref, claims.page, claims.initiative_id) == (
        7,
        "uref_alice",
        "stock",
        4,
    )
    assert claims.permissions == ("use", "prices") and claims.admin and claims.via == "frame"
    assert claims.extra == {"theme": "dark"}
    assert claims.expires_at == NOW + 15 * 60


def test_a_session_never_outlives_what_it_was_made_from() -> None:
    store = sessions()
    assert store.verify(mint(store, not_after=NOW + 60)).expires_at == NOW + 60


def test_refuses_an_ended_session_or_another_plug_ins() -> None:
    store = sessions()
    token = mint(store)
    with pytest.raises(SessionRefused):
        sessions(clock=NOW + 15 * 60).verify(token)
    other = Sessions(app="ledger", key=store._key, cookie_secure=True, clock=lambda: NOW)
    with pytest.raises(SessionRefused):
        other.verify(token)
    with pytest.raises(SessionRefused):
        sessions().verify(token)


def test_the_sdks_own_claims_are_not_the_plug_ins_to_set() -> None:
    with pytest.raises(ValueError):
        mint(sessions(), extra={"communities": []})


def app_with(store: Sessions, *, mcp_routes: set[str] | None = None) -> TestClient:
    async def whoami(request: Request) -> Response:
        try:
            session = store.from_request(
                request, route=request.scope["route"].name, mcp_routes=mcp_routes
            )
        except SessionRefused as refused:
            return JSONResponse({"refused": str(refused)}, status_code=401)
        return JSONResponse({"via": session.via})

    return TestClient(
        Starlette(
            routes=[Route("/whoami", whoami, name="whoami"), Route("/tool", whoami, name="tool")]
        )
    )


def test_each_session_travels_only_the_way_it_was_made_to() -> None:
    store = sessions(clock=time.time())
    client = app_with(store)
    frame = mint(store)
    device = mint(store, via="device")
    assert client.get("/whoami", headers={"Cookie": f"__Host-hoard_session={frame}"}).json() == {
        "via": "frame"
    }
    assert client.get("/whoami", headers={"Authorization": f"Bearer {device}"}).json() == {
        "via": "device"
    }
    assert client.get("/whoami", headers={"Authorization": f"Bearer {frame}"}).status_code == 401
    assert (
        client.get("/whoami", headers={"Cookie": f"__Host-hoard_session={device}"}).status_code
        == 401
    )
    # An Authorization header means the cookie is not read.
    both = {"Authorization": "Bearer nonsense", "Cookie": f"__Host-hoard_session={frame}"}
    assert client.get("/whoami", headers=both).status_code == 401
    # Nor is the cookie read under the name a host other than this one could set.
    assert client.get("/whoami", headers={"Cookie": f"hoard_session={frame}"}).status_code == 401


def test_the_cookie_is_bound_to_its_origin_over_https() -> None:
    assert sessions().cookie_name == "__Host-hoard_session"
    plain = Sessions(app="hoard", key=generate_key("s-1"), cookie_secure=False)
    assert plain.cookie_name == "hoard_session"


@pytest.mark.parametrize("framed", [True, False])
def test_a_cookie_is_cleared_as_it_was_set(framed: bool) -> None:
    store = sessions(clock=time.time())
    setting, clearing = Response(), Response()
    store.set_cookie(setting, mint(store), framed=framed)
    store.clear_cookie(clearing, framed=framed)

    def attributes(response: Response) -> set[str]:
        header = response.headers["set-cookie"].lower()
        return {
            part.strip()
            for part in header.split(";")[1:]
            if not part.strip().startswith(("max-age", "expires"))
        }

    assert attributes(clearing) == attributes(setting)
    assert ("samesite=none" in attributes(clearing)) is framed


def test_an_mcp_clients_session_reaches_only_the_named_tools() -> None:
    store = sessions(clock=time.time())
    client = app_with(store, mcp_routes={"tool"})
    mcp = {
        "Authorization": f"Bearer {mint(store, via='mcp')}",
        "Place-Organization-Id": "7",
        "Place-Initiative-Id": "4",
    }
    assert client.get("/tool", headers=mcp).json() == {"via": "mcp"}
    assert client.get("/whoami", headers=mcp).status_code == 401
    # A phone app's session reaches every route.
    device = {"Authorization": f"Bearer {mint(store, via='device')}"}
    assert client.get("/whoami", headers=device).status_code == 200


def test_an_mcp_clients_session_reaches_nothing_where_no_tools_are_named() -> None:
    store = sessions(clock=time.time())
    client = app_with(store)
    mcp = {"Authorization": f"Bearer {mint(store, via='mcp')}"}
    assert client.get("/tool", headers=mcp).status_code == 401
    assert client.get("/whoami", headers=mcp).status_code == 401


def request(*headers: tuple[str, str]) -> Request:
    return Request({"type": "http", "headers": [(k.encode(), v.encode()) for k, v in headers]})


def test_an_mcp_clients_request_acts_in_the_place_it_names() -> None:
    store = sessions(clock=time.time())
    whole = replace(PLACE, initiative_id=None, community_name="Barovia")
    vallaki = replace(PLACE, organization_id=8, community_ref="gref_2", initiative_id=9)
    bearer = ("authorization", f"Bearer {store.mint(whole, PLACE, vallaki, via='mcp')}")

    def acting_in(*place: tuple[str, str]) -> tuple[int, int | None]:
        claims = store.from_request(request(bearer, *place), route="tool", mcp_routes={"tool"})
        return claims.organization_id, claims.initiative_id

    assert acting_in(("place-organization-id", "7")) == (7, None)
    assert acting_in(("place-organization-id", "7"), ("place-initiative-id", "4")) == (7, 4)
    assert acting_in(("place-organization-id", "8"), ("place-initiative-id", "9")) == (8, 9)
    every = store.places_from_request(request(bearer), route="tool", mcp_routes={"tool"})
    assert every.places == (whole, PLACE, vallaki)
    with pytest.raises(SessionRefused):
        store.verify(bearer[1].removeprefix("Bearer "))


@pytest.mark.parametrize(
    "place",
    [
        [("place-organization-id", "8")],
        [("place-organization-id", "7"), ("place-initiative-id", "9")],
        [("place-initiative-id", "4")],
        [],
        [("place-organization-id", "7"), ("place-organization-id", "8")],
        [("place-organization-id", "-7")],
    ],
)
def test_an_mcp_clients_request_for_a_place_its_session_does_not_hold_is_refused(
    place: list[tuple[str, str]],
) -> None:
    store = sessions(clock=time.time())
    bearer = ("authorization", f"Bearer {store.mint(PLACE, via='mcp')}")
    with pytest.raises(PlaceRefused):
        store.from_request(request(bearer, *place), route="tool", mcp_routes={"tool"})


def test_a_session_for_one_place_ignores_a_place_named() -> None:
    store = sessions(clock=time.time())
    device = ("authorization", f"Bearer {mint(store, via='device')}")
    claims = store.from_request(request(device, ("place-organization-id", "8")))
    assert (claims.organization_id, claims.initiative_id) == (7, 4)
    with pytest.raises(ValueError):
        store.mint(PLACE, PLACE, via="browser")


def test_a_request_carrying_two_authorizations_is_refused() -> None:
    store = sessions(clock=time.time())
    client = app_with(store)
    device = f"Bearer {mint(store, via='device')}"
    answer = client.get("/whoami", headers=[("Authorization", device), ("Authorization", device)])
    assert answer.json() == {"refused": "more than one Authorization header"}


def test_a_route_is_named_by_the_function_that_answers_it() -> None:
    assert route_key(app_with) == f"{__name__}.app_with"


def test_a_session_too_deeply_nested_to_read_is_refused() -> None:
    from initiative_plugin_sdk._jws import b64url_encode

    deep = b64url_encode(b"[" * 20_000)
    with pytest.raises(SessionRefused):
        sessions().verify(f"{deep}.{deep}.sig")


def guarded() -> TestClient:
    async def change(request: Request) -> Response:
        return JSONResponse({"changed": True})

    async def live(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.close()

    app = Starlette(
        routes=[
            Route("/change", change, methods=["POST", "GET"]),
            WebSocketRoute("/live", live),
        ]
    )
    app.add_middleware(
        SameOriginOnly, cookie_names={"hoard_session"}, origins={"https://hoard.example.com/"}
    )
    return TestClient(app, base_url="https://hoard.example.com")


@pytest.mark.parametrize(
    ("headers", "allowed"),
    [
        ({"Cookie": "hoard_session=s", "Sec-Fetch-Site": "same-origin"}, True),
        ({"Cookie": "hoard_session=s", "Origin": "https://hoard.example.com"}, True),
        ({"Cookie": "hoard_session=s", "Origin": "https://evil.example"}, False),
        (
            {
                "Cookie": "hoard_session=s",
                "Sec-Fetch-Site": "cross-site",
                "Origin": "https://evil.example",
            },
            False,
        ),
        ({"Cookie": "hoard_session=s"}, False),
        ({"Cookie": "hoard_session=s", "Origin": "null"}, False),
        ({"Cookie": 'x="a"b; hoard_session=s', "Origin": "https://evil.example"}, False),
        ({"Cookie": "theme=dark", "Origin": "https://evil.example"}, True),
        ({"Origin": "https://evil.example"}, True),
    ],
)
def test_refuses_an_unsafe_request_carrying_the_cookie_from_another_site(
    headers: dict[str, str], allowed: bool
) -> None:
    answer = guarded().post("/change", headers=headers)
    assert (answer.status_code == 200) == allowed
    if not allowed:
        assert answer.json() == {"title": "Forbidden", "status": 403, "code": "CROSS_SITE_REQUEST"}


def test_refuses_a_web_socket_carrying_the_cookie_from_another_site() -> None:
    cookie = {"Cookie": "hoard_session=s"}
    with guarded().websocket_connect(
        "/live", headers={**cookie, "Origin": "https://hoard.example.com"}
    ):
        pass
    with (
        pytest.raises(WebSocketDisconnect) as refused,
        guarded().websocket_connect("/live", headers={**cookie, "Origin": "https://evil.example"}),
    ):
        pass
    assert refused.value.code == 1008


def test_a_page_is_framed_by_initiative_alone() -> None:
    assert frame_ancestors("https://initiative.example.com/", "capacitor://localhost") == (
        "frame-ancestors https://initiative.example.com capacitor://localhost"
        " https://studio.beyonders.initiative capacitor://studio.beyonders.initiative"
    )


def test_lets_a_safe_request_through_from_anywhere() -> None:
    answer = guarded().get(
        "/change", headers={"Cookie": "hoard_session=s", "Origin": "https://evil.example"}
    )
    assert answer.status_code == 200


def test_seals_for_one_use_and_refuses_another_or_one_too_old() -> None:
    now = {"t": NOW}
    sealer = Sealer("s" * 32, namespace="hoard", clock=lambda: now["t"])
    sealed = sealer.seal("renewal", {"g": 7, "t": "secret"})
    assert sealer.unseal("renewal", sealed) == {"g": 7, "t": "secret"}
    with pytest.raises(Unsealable):
        sealer.unseal("sign-in-pending", sealed)
    with pytest.raises(Unsealable):
        Sealer("s" * 32, namespace="ledger").unseal("renewal", sealed)
    now["t"] += 601
    with pytest.raises(Unsealable):
        sealer.unseal("renewal", sealed, max_age=600)
    with pytest.raises(ValueError):
        Sealer("short", namespace="hoard")
