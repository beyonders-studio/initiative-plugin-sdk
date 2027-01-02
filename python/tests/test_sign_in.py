"""Sign in with Initiative: a renewal is for the same sign-in, with no nonce."""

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
                "sub": "sign-in-1",
                "communities": [
                    {
                        "sub": "uref_alice",
                        "community_ref": "gref_1",
                        "community_name": "Barovia",
                        "community_status": "active",
                        "plugin_install_id": 1,
                        "surface_id": "stock",
                        "community_admin": False,
                        "places": [{"permissions": ["use"]}],
                    }
                ],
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
    signed_in = await initiative({}).sign_in.refresh("first", sign_in="sign-in-1")
    [community] = signed_in.claims.communities
    assert (signed_in.claims.sign_in, community.member, signed_in.refresh_token) == (
        "sign-in-1",
        "uref_alice",
        "next",
    )


@pytest.mark.parametrize("claims", [{"nonce": "the-sign-ins-own"}, {"sub": "sign-in-2"}])
async def test_a_renewal_with_a_nonce_or_another_sign_in_is_refused(claims: dict[str, str]) -> None:
    with pytest.raises(SignInError) as refused:
        await initiative(claims).sign_in.refresh("first", sign_in="sign-in-1")
    assert refused.value.error == "invalid_response"
