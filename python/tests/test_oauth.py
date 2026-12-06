"""The authorization server MCP clients sign in through, and the gate in
front of the MCP server."""

from __future__ import annotations

import base64
import hashlib
from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.testclient import TestClient

from initiative_plugin_sdk.keys import generate_key
from initiative_plugin_sdk.tokens import IdTokenClaims, SignInCommunity, SignInPlace
from initiative_plugin_sdk.web.oauth import (
    MAX_BODY_BYTES,
    Admitted,
    McpAuthorization,
    RenewalUnavailable,
    SignInEnded,
)
from initiative_plugin_sdk.web.sealing import Sealer
from initiative_plugin_sdk.web.sessions import SessionPlace, Sessions, Via

ORIGIN = "https://hoard.example"
REDIRECT = "http://127.0.0.1:33418/callback"
CLAUDE = "https://claude.ai/api/mcp/auth_callback"
PLACE = SessionPlace(
    organization_id=7,
    community_ref="gref_1",
    member_ref="uref_alice",
    page="stock",
    initiative_id=4,
    admin=False,
    permissions=("use",),
)
VERIFIER = "v" * 64
CHALLENGE = (
    base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
)


class SignIns:
    """A plug-in's sign-in, kept in memory: a renewal is ``r<n>``."""

    def __init__(self) -> None:
        self.started: list[Mapping[str, Any]] = []
        self.ended: list[tuple[str, bool]] = []
        self.spent: set[str] = set()
        self.renewed: list[tuple[str, str]] = []
        self.user_agents: list[str | None] = []
        self.refuse: Exception | None = None
        self.places = (PLACE,)
        self.count = 0

    def start(self, request: Request, pending: Mapping[str, Any]) -> Response:
        self.started.append(pending)
        return Response("to Initiative", status_code=303, headers={"location": "/initiative"})

    async def renew(self, renewal: str, *, client_key: str, user_agent: str | None) -> Admitted:
        self.renewed.append((renewal, client_key))
        self.user_agents.append(user_agent)
        if self.refuse is not None:
            raise self.refuse
        self.count += 1
        return Admitted(
            sign_in="sign-in-1",
            places=self.places,
            expires_at=2_000_000_000,
            renewal=f"r{self.count}",
            extra={"theme": "dark"},
        )

    async def end(self, renewal: str, *, misused: bool) -> None:
        self.ended.append((renewal, misused))

    async def spend(self, key: str, *, until: int) -> bool:
        if key in self.spent:
            return False
        self.spent.add(key)
        return True


@pytest.fixture
def sign_ins() -> SignIns:
    return SignIns()


@pytest.fixture
def sessions() -> Sessions:
    return Sessions(app="hoard", key=generate_key("s-1"), cookie_secure=True)


@pytest.fixture
def enabled() -> list[bool]:
    return [True]


@pytest.fixture
def authorization(sessions: Sessions, sign_ins: SignIns, enabled: list[bool]) -> McpAuthorization:
    return McpAuthorization(
        origin=ORIGIN,
        sessions=sessions,
        sealer=Sealer("s" * 32, namespace="hoard"),
        sign_ins=sign_ins,
        enabled=lambda: enabled[0],
    )


@pytest.fixture
def client(authorization: McpAuthorization) -> TestClient:
    app = Starlette(routes=authorization.routes)
    # The MCP server, as far as the gate can tell.
    app.mount(authorization.mcp_path, authorization.gate(JSONResponse({"reached": True})))
    return TestClient(app, base_url=ORIGIN)


def register(client: TestClient, **body: Any) -> dict[str, Any]:
    answer = client.post("/api/v1/auth/oauth/register", json={"redirect_uris": [REDIRECT], **body})
    assert answer.status_code == 201, answer.text
    return answer.json()


def authorize(client: TestClient, client_id: str, **params: str) -> Any:
    query = {
        "client_id": client_id,
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "state": "client-state",
        **params,
    }
    return client.get("/api/v1/auth/oauth/authorize", params=query, follow_redirects=False)


def returned(answer: Any) -> dict[str, str]:
    assert answer.status_code == 303
    return {
        key: values[0]
        for key, values in parse_qs(urlsplit(answer.headers["location"]).query).items()
    }


def signed_in_code(
    client: TestClient, authorization: McpAuthorization, sign_ins: SignIns
) -> tuple[str, str]:
    client_id = register(client)["client_id"]
    assert authorize(client, client_id).status_code == 303
    back = authorization.signed_in(sign_ins.started[-1], renewal="r0")
    query = returned(back)
    assert (query["state"], query["iss"]) == ("client-state", ORIGIN)
    return client_id, query["code"]


def exchange(client: TestClient, client_id: str, code: str, **form: str) -> Any:
    return client.post(
        "/api/v1/auth/oauth/token",
        data={
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": code,
            "code_verifier": VERIFIER,
            "redirect_uri": REDIRECT,
            **form,
        },
    )


def test_the_metadata_names_the_server_and_the_resource(client: TestClient) -> None:
    server = client.get("/.well-known/oauth-authorization-server").json()
    resource = client.get("/.well-known/oauth-protected-resource/api/v1/mcp").json()

    assert server["issuer"] == ORIGIN
    assert server["token_endpoint"] == f"{ORIGIN}/api/v1/auth/oauth/token"
    assert server["code_challenge_methods_supported"] == ["S256"]
    assert resource == {
        "resource": f"{ORIGIN}/api/v1/mcp",
        "authorization_servers": [ORIGIN],
        "bearer_methods_supported": ["header"],
        "scopes_supported": [],
    }


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ({"redirect_uris": ["http://evil.example/cb"]}, "invalid_redirect_uri"),
        ({"redirect_uris": ["claude://callback"]}, "invalid_redirect_uri"),
        ({"redirect_uris": [f"{CLAUDE}#fragment"]}, "invalid_redirect_uri"),
        ({"redirect_uris": ["https://someone@claude.ai/cb"]}, "invalid_redirect_uri"),
        ({"redirect_uris": ["https://claude_ai.example/cb"]}, "invalid_redirect_uri"),
        ({"redirect_uris": [CLAUDE] * 9}, "invalid_client_metadata"),
        ({"redirect_uris": []}, "invalid_client_metadata"),
        (
            {"redirect_uris": [REDIRECT], "token_endpoint_auth_method": "client_secret_basic"},
            "invalid_client_metadata",
        ),
        (
            {"redirect_uris": [REDIRECT], "grant_types": ["client_credentials"]},
            "invalid_client_metadata",
        ),
        ({"redirect_uris": [REDIRECT], "response_types": ["token"]}, "invalid_client_metadata"),
        ({"redirect_uris": [REDIRECT], "client_name": "x" * 101}, "invalid_client_metadata"),
    ],
)
def test_a_client_registers_only_https_or_loopback_public_clients(
    client: TestClient, body: dict[str, Any], error: str
) -> None:
    answer = client.post("/api/v1/auth/oauth/register", json=body)

    assert (answer.status_code, answer.json()) == (400, {"error": error})


def test_a_body_past_the_limit_is_not_read(client: TestClient) -> None:
    padding = "x" * MAX_BODY_BYTES
    registered = client.post(
        "/api/v1/auth/oauth/register", json={"redirect_uris": [REDIRECT], "client_name": padding}
    )
    token = client.post("/api/v1/auth/oauth/token", data={"grant_type": padding})

    assert registered.json() == {"error": "invalid_client_metadata"}
    assert token.json() == {"error": "invalid_request"}


def test_an_authorize_request_starts_the_plug_ins_sign_in(
    client: TestClient, sign_ins: SignIns
) -> None:
    client_id = register(client)["client_id"]

    answer = authorize(client, client_id, redirect_uri="http://127.0.0.1:50001/callback")

    assert answer.headers["location"] == "/initiative"
    pending = sign_ins.started[0]
    assert pending["client"] == "mcp"
    assert pending["challenge"] == CHALLENGE
    assert pending["client_state"] == "client-state"
    assert pending["client_key"].startswith("mcp-")
    assert McpAuthorization.consent_params(pending) == {
        "mcp_client_name": "127.0.0.1",
        "mcp_client_host": "127.0.0.1",
    }
    assert McpAuthorization.consent_params({"state": "a page's own sign-in"}) == {}


def test_a_client_at_an_https_address_is_sent_back_there_exactly(
    client: TestClient, sign_ins: SignIns
) -> None:
    client_id = register(client, redirect_uris=[CLAUDE], client_name=" Claude ")["client_id"]

    other_port = authorize(
        client, client_id, redirect_uri="https://claude.ai:8443/api/mcp/auth_callback"
    )
    answer = authorize(client, client_id, redirect_uri=CLAUDE)

    assert (other_port.status_code, other_port.json()) == (400, {"error": "invalid_request"})
    assert answer.headers["location"] == "/initiative"
    assert sign_ins.started[0]["redirect_uri"] == CLAUDE
    assert McpAuthorization.consent_params(sign_ins.started[0]) == {
        "mcp_client_name": "Claude",
        "mcp_client_host": "claude.ai",
    }


def test_an_unknown_client_or_redirect_goes_back_nowhere(client: TestClient) -> None:
    client_id = register(client)["client_id"]

    unknown = authorize(client, "not-a-client")
    elsewhere = authorize(client, client_id, redirect_uri="http://127.0.0.1:1/other")

    assert (unknown.status_code, unknown.json()) == (400, {"error": "invalid_client"})
    assert (elsewhere.status_code, elsewhere.json()) == (400, {"error": "invalid_request"})


@pytest.mark.parametrize(
    ("params", "error"),
    [
        ({"response_type": "token"}, "unsupported_response_type"),
        ({"code_challenge_method": "plain"}, "invalid_request"),
        ({"code_challenge": "short"}, "invalid_request"),
        ({"resource": "https://elsewhere.example/mcp"}, "invalid_target"),
    ],
)
def test_a_bad_authorize_request_goes_back_to_the_client(
    client: TestClient, sign_ins: SignIns, params: dict[str, str], error: str
) -> None:
    client_id = register(client)["client_id"]

    query = returned(authorize(client, client_id, **params))

    assert (query["error"], query["state"], query["iss"]) == (error, "client-state", ORIGIN)
    assert sign_ins.started == []


def test_a_code_is_traded_for_a_session_and_a_refresh_token(
    client: TestClient, authorization: McpAuthorization, sign_ins: SignIns, sessions: Sessions
) -> None:
    client_id, code = signed_in_code(client, authorization, sign_ins)

    answer = exchange(client, client_id, code, resource=f"{ORIGIN}/api/v1/mcp")

    assert answer.status_code == 200, answer.text
    assert answer.headers["cache-control"] == "no-store"
    tokens = answer.json()
    assert (tokens["token_type"], tokens["refresh_token"]) == ("Bearer", "r1")
    session = sessions.verify_places(tokens["access_token"])
    assert (session.via, session.places) == ("mcp", (PLACE,))
    assert session.extra == {"theme": "dark"}
    assert 0 < tokens["expires_in"] <= 15 * 60
    assert sign_ins.renewed == [("r0", sign_ins.started[0]["client_key"])]


def test_a_code_is_spent_at_the_first_attempt(
    client: TestClient, authorization: McpAuthorization, sign_ins: SignIns
) -> None:
    client_id, code = signed_in_code(client, authorization, sign_ins)

    first = exchange(client, client_id, code)
    again = exchange(client, client_id, code)

    assert first.status_code == 200
    assert (again.status_code, again.json()) == (400, {"error": "invalid_grant"})


@pytest.mark.parametrize(
    "form",
    [
        {"code_verifier": "w" * 64},
        {"redirect_uri": "http://127.0.0.1:33418/other"},
    ],
)
def test_a_code_presented_wrongly_ends_its_sign_in(
    client: TestClient, authorization: McpAuthorization, sign_ins: SignIns, form: dict[str, str]
) -> None:
    client_id, code = signed_in_code(client, authorization, sign_ins)

    answer = exchange(client, client_id, code, **form)

    assert (answer.status_code, answer.json()) == (400, {"error": "invalid_grant"})
    assert sign_ins.ended == [("r0", True)]
    assert sign_ins.renewed == []


def test_a_code_from_another_client_ends_its_sign_in(
    client: TestClient, authorization: McpAuthorization, sign_ins: SignIns
) -> None:
    _, code = signed_in_code(client, authorization, sign_ins)
    other = register(client, client_name="other")["client_id"]

    answer = exchange(client, other, code)

    assert answer.json() == {"error": "invalid_grant"}
    assert sign_ins.ended == [("r0", True)]


def test_a_token_request_for_another_resource_is_refused(
    client: TestClient, authorization: McpAuthorization, sign_ins: SignIns
) -> None:
    client_id, code = signed_in_code(client, authorization, sign_ins)

    answer = exchange(client, client_id, code, resource="https://elsewhere.example/mcp")

    assert answer.json() == {"error": "invalid_target"}
    assert sign_ins.spent == set()


def test_a_refresh_token_is_renewed_for_its_client(client: TestClient, sign_ins: SignIns) -> None:
    client_id = register(client)["client_id"]

    answer = client.post(
        "/api/v1/auth/oauth/token",
        data={"grant_type": "refresh_token", "client_id": client_id, "refresh_token": "r5"},
    )

    assert answer.json()["refresh_token"] == "r1"
    assert sign_ins.renewed[0][0] == "r5"


@pytest.mark.parametrize(
    ("refusal", "status", "error"),
    [
        (SignInEnded("reused", ended_now=True), 400, "invalid_grant"),
        (RenewalUnavailable(), 503, "temporarily_unavailable"),
    ],
)
def test_a_refused_renewal_says_whether_to_sign_in_again(
    client: TestClient, sign_ins: SignIns, refusal: Exception, status: int, error: str
) -> None:
    client_id = register(client)["client_id"]
    sign_ins.refuse = refusal

    answer = client.post(
        "/api/v1/auth/oauth/token",
        data={"grant_type": "refresh_token", "client_id": client_id, "refresh_token": "r5"},
    )

    assert (answer.status_code, answer.json()) == (status, {"error": error})


def test_a_sign_in_admitted_nowhere_is_refused(client: TestClient, sign_ins: SignIns) -> None:
    client_id = register(client)["client_id"]
    sign_ins.places = ()

    answer = client.post(
        "/api/v1/auth/oauth/token",
        data={"grant_type": "refresh_token", "client_id": client_id, "refresh_token": "r5"},
    )

    assert (answer.status_code, answer.json()) == (400, {"error": "invalid_grant"})


def test_admitted_holds_every_place_in_the_communities_the_plug_in_maps() -> None:
    def community(ref: str, *places: SignInPlace) -> SignInCommunity:
        return SignInCommunity(
            member=f"uref_{ref}",
            community_ref=ref,
            community_name=ref.title(),
            community_status="active",
            plugin_install_id=1,
            page="stock",
            community_admin=True,
            places=places,
        )

    whole = SignInPlace(
        initiative_id=None, initiative_name=None, initiative_moderator=False, permissions=("use",)
    )
    castle = SignInPlace(
        initiative_id=4, initiative_name="Castle", initiative_moderator=True, permissions=("use",)
    )
    claims = IdTokenClaims(
        jti="j",
        exp=2_000_000_000,
        iat=None,
        sign_in="sign-in-1",
        nonce=None,
        auth_time=None,
        communities=(community("gref_1", whole, castle), community("gref_2", whole)),
        raw={},
    )

    admitted = Admitted.of(claims, organizations={"gref_1": 7}, renewal="r1")

    assert (admitted.sign_in, admitted.expires_at) == ("sign-in-1", 2_000_000_000)
    assert [(p.organization_id, p.initiative_id, p.initiative_name) for p in admitted.places] == [
        (7, None, None),
        (7, 4, "Castle"),
    ]
    assert admitted.places[1].member_ref == "uref_gref_1" and admitted.places[1].admin


def test_a_token_request_from_an_unregistered_client_is_refused(client: TestClient) -> None:
    answer = client.post(
        "/api/v1/auth/oauth/token",
        data={"grant_type": "refresh_token", "client_id": "x" * 5000, "refresh_token": "r5"},
    )

    assert (answer.status_code, answer.json()) == (401, {"error": "invalid_client"})


def test_revoking_ends_the_sign_in(client: TestClient, sign_ins: SignIns) -> None:
    answer = client.post("/api/v1/auth/oauth/revoke", data={"token": "r3"})

    assert answer.status_code == 200
    assert sign_ins.ended == [("r3", False)]


def test_the_gate_admits_only_an_mcp_clients_session(
    client: TestClient, sessions: Sessions
) -> None:
    def session(via: Via) -> str:
        return sessions.mint(PLACE, via=via)

    nobody = client.post("/api/v1/mcp/")
    framed = client.post("/api/v1/mcp/", headers={"Authorization": f"Bearer {session('frame')}"})
    mcp = client.post("/api/v1/mcp/", headers={"Authorization": f"Bearer {session('mcp')}"})

    metadata = (
        f'Bearer resource_metadata="{ORIGIN}/.well-known/oauth-protected-resource/api/v1/mcp"'
    )
    assert (nobody.status_code, nobody.headers["www-authenticate"]) == (401, metadata)
    assert framed.status_code == 401
    assert framed.headers["www-authenticate"] == metadata + ', error="invalid_token"'
    assert (mcp.status_code, mcp.json()) == (200, {"reached": True})


def test_nothing_answers_while_it_is_not_enabled(client: TestClient, enabled: list[bool]) -> None:
    enabled[0] = False

    for answer in (
        client.get("/.well-known/oauth-authorization-server"),
        client.post("/api/v1/auth/oauth/register", json={"redirect_uris": [REDIRECT]}),
        client.post("/api/v1/mcp/"),
    ):
        assert answer.status_code == 404


def test_a_body_nested_past_reading_is_refused(client: TestClient) -> None:
    answer = client.post(
        "/api/v1/auth/oauth/register",
        content=b"[" * 12_000,
        headers={"Content-Type": "application/json"},
    )

    assert (answer.status_code, answer.json()) == (400, {"error": "invalid_client_metadata"})


def test_a_code_with_a_redirect_uri_of_any_text_is_compared_not_crashed_on(
    client: TestClient, authorization: McpAuthorization, sign_ins: SignIns
) -> None:
    client_id, code = signed_in_code(client, authorization, sign_ins)

    answer = exchange(client, client_id, code, redirect_uri="http://127.0.0.1:33418/caf\u00e9")

    assert (answer.status_code, answer.json()) == (400, {"error": "invalid_grant"})
    assert sign_ins.ended == [("r0", True)]


def test_the_user_agent_handed_on_is_capped(client: TestClient, sign_ins: SignIns) -> None:
    client_id = register(client)["client_id"]

    client.post(
        "/api/v1/auth/oauth/token",
        data={"grant_type": "refresh_token", "client_id": client_id, "refresh_token": "r5"},
        headers={"User-Agent": "a" * 5000},
    )

    assert sign_ins.user_agents == ["a" * 512]


def test_the_gate_refuses_two_authorizations(client: TestClient, sessions: Sessions) -> None:
    bearer = ("Authorization", f"Bearer {sessions.mint(PLACE, via='mcp')}")

    answer = client.post("/api/v1/mcp/", headers=[bearer, bearer])

    assert answer.status_code == 401
    assert 'error="invalid_token"' in answer.headers["www-authenticate"]


def test_sessions_and_sealer_may_be_read_when_used(sign_ins: SignIns) -> None:
    built: list[str] = []
    sessions = Sessions(app="hoard", key=generate_key("s-2"), cookie_secure=True)
    sealer = Sealer("t" * 32, namespace="hoard")

    def current_sessions() -> Sessions:
        built.append("sessions")
        return sessions

    def current_sealer() -> Sealer:
        built.append("sealer")
        return sealer

    authorization = McpAuthorization(
        origin=ORIGIN, sessions=current_sessions, sealer=current_sealer, sign_ins=sign_ins
    )
    assert built == []
    client = TestClient(Starlette(routes=authorization.routes), base_url=ORIGIN)

    client_id = register(client)["client_id"]
    tokens = client.post(
        "/api/v1/auth/oauth/token",
        data={"grant_type": "refresh_token", "client_id": client_id, "refresh_token": "r5"},
    ).json()

    assert sealer.unseal("mcp-client", client_id)["r"] == [REDIRECT]
    assert sessions.verify_places(tokens["access_token"]).via == "mcp"
    assert {"sessions", "sealer"} <= set(built)
