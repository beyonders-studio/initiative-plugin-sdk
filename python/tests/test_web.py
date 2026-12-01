"""Sessions, CSRF and sealing for the plug-in's own pages."""

from __future__ import annotations

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.testclient import TestClient

from initiative_plugin_sdk.keys import generate_key
from initiative_plugin_sdk.web.csrf import SameOriginOnly
from initiative_plugin_sdk.web.sealing import Sealer, Unsealable
from initiative_plugin_sdk.web.sessions import SessionRefused, Sessions, route_key

NOW = 1_780_000_000


def sessions(clock: float = NOW, **options: object) -> Sessions:
    return Sessions(
        app="hoard", key=generate_key("s-1"), cookie_secure=True, clock=lambda: clock, **options
    )  # type: ignore[arg-type]


def mint(store: Sessions, **overrides: object) -> str:
    claims: dict[str, object] = {
        "organization_id": 7,
        "community_ref": "gref_1",
        "member_ref": "uref_alice",
        "page": "stock",
        "initiative_id": 4,
        "admin": True,
        "permissions": ["use", "prices"],
        **overrides,
    }
    return store.mint(**claims)  # type: ignore[arg-type]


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
        mint(sessions(), extra={"organization_id": 9})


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
    store = sessions(clock=__import__("time").time())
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
    store = sessions(clock=__import__("time").time())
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
    store = sessions(clock=__import__("time").time())
    client = app_with(store, mcp_routes={"tool"})
    mcp = {"Authorization": f"Bearer {mint(store, via='mcp')}"}
    assert client.get("/tool", headers=mcp).json() == {"via": "mcp"}
    assert client.get("/whoami", headers=mcp).status_code == 401
    # A phone app's session reaches every route.
    device = {"Authorization": f"Bearer {mint(store, via='device')}"}
    assert client.get("/whoami", headers=device).status_code == 200


def test_an_mcp_clients_session_reaches_nothing_where_no_tools_are_named() -> None:
    store = sessions(clock=__import__("time").time())
    client = app_with(store)
    mcp = {"Authorization": f"Bearer {mint(store, via='mcp')}"}
    assert client.get("/tool", headers=mcp).status_code == 401
    assert client.get("/whoami", headers=mcp).status_code == 401


def test_a_request_carrying_two_authorizations_is_refused() -> None:
    store = sessions(clock=__import__("time").time())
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

    app = Starlette(routes=[Route("/change", change, methods=["POST", "GET"])])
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
        assert answer.json() == {"detail": "CROSS_SITE_REQUEST"}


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
