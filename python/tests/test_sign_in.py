"""Sign in with Initiative: a renewal's ID token carries no nonce."""

from __future__ import annotations

import time
from typing import Any

import httpx2
import pytest

from initiative_plugin_sdk.client import Initiative, new_http_client
from initiative_plugin_sdk.keys import generate_key, public_jwks, sign_jwt
from initiative_plugin_sdk.sign_in import SignInError

ISSUER = "https://initiative.example.com"
PLATFORM = generate_key("platform-1")


def initiative(id_token_claims: dict[str, Any]) -> Initiative:
    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/jwks.json"):
            return httpx2.Response(200, json=public_jwks(PLATFORM))
        now = int(time.time())
        id_token = sign_jwt(
            PLATFORM,
            {
                "jti": "id-1",
                "iss": ISSUER,
                "aud": "acme.tracker",
                "iat": now,
                "exp": now + 600,
                "sub": "uref_alice",
                "surface_id": "stock",
                "community_ref": "gref_1",
                "plugin_install_id": 1,
                "community_status": "active",
                **id_token_claims,
            },
        )
        return httpx2.Response(
            200,
            json={
                "access_token": "a",
                "token_type": "Bearer",
                "id_token": id_token,
                "refresh_token": "next",
            },
        )

    return Initiative(
        base_url=f"{ISSUER}/api/v1",
        public_id="acme.tracker",
        key=generate_key("plugin-1"),
        http=new_http_client(transport=httpx2.MockTransport(answer)),
    )


async def test_a_renewal_answers_the_claims_as_they_stand() -> None:
    signed_in = await initiative({}).sign_in.refresh("first")
    assert (signed_in.claims.member, signed_in.refresh_token) == ("uref_alice", "next")


async def test_a_renewal_answered_with_a_nonce_is_refused() -> None:
    with pytest.raises(SignInError) as refused:
        await initiative({"nonce": "the-sign-ins-own"}).sign_in.refresh("first")
    assert refused.value.error == "invalid_response"
