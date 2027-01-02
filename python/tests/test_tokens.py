"""Key fetching: a rotation resolves, a stream of unknown keys cannot keep the
cache busy, a failed fetch keeps the keys held."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx2
import pytest

from initiative_plugin_sdk.keys import generate_key, public_jwks, sign_jwt
from initiative_plugin_sdk.tokens import (
    CONTEXT_TOKEN_TYPE,
    JwksCache,
    MemorySpentTokens,
    TokenRefused,
    TokenVerifier,
    audience_for,
)

BASE = "https://initiative.example.com/api/v1"
NOW = 1_780_000_000
PLATFORM = generate_key("platform-1")


def claims(at: int, **extra: Any) -> dict[str, Any]:
    return {
        "jti": f"jti-{at}",
        "iss": "initiative",
        "aud": audience_for("acme.tracker"),
        "iat": at,
        "exp": at + 60,
        "community_ref": "gref_1",
        "plugin_install_id": 1,
        "community_status": "active",
        "scope": "endpoint",
        "endpoint_id": "plugin.acme.tracker.open",
        **extra,
    }


class Keys:
    def __init__(self, *documents: Any) -> None:
        self.documents = list(documents)
        self.fetches = 0
        self.now = NOW

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        self.fetches += 1
        document = self.documents[min(self.fetches, len(self.documents)) - 1]
        return (
            document
            if isinstance(document, httpx2.Response)
            else httpx2.Response(200, json=document)
        )

    def verifier(self, **options: Any) -> TokenVerifier:
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(self.answer))
        clock = lambda: self.now  # noqa: E731
        return TokenVerifier(
            public_id="acme.tracker",
            base_url=BASE,
            jwks=JwksCache(http, clock=clock, **options),
            clock=clock,
        )


async def test_a_rotation_resolves_but_no_sooner_than_30_s_after_the_last_fetch() -> None:
    rotated = generate_key("platform-2")
    keys = Keys(public_jwks(PLATFORM), public_jwks(PLATFORM, rotated))
    verifier = keys.verifier()
    await verifier.context(sign_jwt(PLATFORM, claims(NOW), CONTEXT_TOKEN_TYPE))

    keys.now = NOW + 10
    with pytest.raises(TokenRefused) as refused:
        await verifier.context(sign_jwt(rotated, claims(NOW + 10), CONTEXT_TOKEN_TYPE))
    assert refused.value.code == "key"
    assert keys.fetches == 1

    keys.now = NOW + 30
    await verifier.context(sign_jwt(rotated, claims(NOW + 30), CONTEXT_TOKEN_TYPE))
    assert keys.fetches == 2

    unknown = generate_key("platform-9")
    for offset in (31, 40, 59):
        keys.now = NOW + offset
        with pytest.raises(TokenRefused):
            await verifier.context(sign_jwt(unknown, claims(NOW + offset), CONTEXT_TOKEN_TYPE))
    assert keys.fetches == 2


async def test_past_half_its_life_the_set_is_fetched_again_and_the_call_does_not_wait() -> None:
    keys = Keys(public_jwks(PLATFORM))
    jwks = keys.verifier().jwks
    await jwks.keys_for(BASE, "platform-1")
    for offset in (150, 151):
        keys.now = NOW + offset
        await jwks.keys_for(BASE, "platform-1")
        assert keys.fetches == 1
    await asyncio.gather(*jwks._inflight.values())
    assert keys.fetches == 2


@pytest.mark.parametrize("status", [302, 404, 503])
async def test_a_failed_fetch_keeps_the_keys_held_and_is_not_retried_inside_the_window(
    status: int,
) -> None:
    keys = Keys(public_jwks(PLATFORM), httpx2.Response(status, headers={"Location": "/elsewhere"}))
    verifier = keys.verifier(cache_seconds=60)
    await verifier.context(sign_jwt(PLATFORM, claims(NOW), CONTEXT_TOKEN_TYPE))
    for offset in (61, 62, 80):
        keys.now = NOW + offset
        await verifier.context(sign_jwt(PLATFORM, claims(NOW + offset), CONTEXT_TOKEN_TYPE))
    assert keys.fetches == 2


async def test_with_no_keys_held_a_failed_fetch_is_keys_unavailable() -> None:
    keys = Keys(httpx2.Response(503))
    with pytest.raises(TokenRefused) as refused:
        await keys.verifier().context(sign_jwt(PLATFORM, claims(NOW), CONTEXT_TOKEN_TYPE))
    assert refused.value.code == "keys_unavailable"


async def test_a_key_rotated_without_an_id_is_fetched_after_a_signature_fails() -> None:
    def keyless(key: Any) -> dict[str, Any]:
        return {"keys": [{k: v for k, v in public_jwks(key)["keys"][0].items() if k != "kid"}]}

    rotated = generate_key("unnamed")
    keys = Keys(keyless(PLATFORM), keyless(rotated))
    verifier = keys.verifier()

    def unnamed(key: Any, at: int) -> str:
        token = sign_jwt(key, claims(at), CONTEXT_TOKEN_TYPE)
        # Re-sign with a header naming no key, as a deployment without a key id does.
        from initiative_plugin_sdk._jws import b64url_encode, encode_segment

        signing_input = (
            f"{encode_segment({'alg': 'EdDSA', 'typ': CONTEXT_TOKEN_TYPE})}.{token.split('.')[1]}"
        )
        return f"{signing_input}.{b64url_encode(key.private_key.sign(signing_input.encode()))}"

    await verifier.context(unnamed(PLATFORM, NOW))
    keys.now = NOW + 31
    await verifier.context(unnamed(rotated, NOW + 31))
    assert keys.fetches == 2


async def test_memory_spent_tokens_keep_a_jti_until_it_is_let_go() -> None:
    now = {"seconds": 1_000}
    spent = MemorySpentTokens(lambda: now["seconds"])
    assert await spent.spend("j", 1_400)
    assert not await spent.spend("j", 1_400)
    now["seconds"] = 1_400
    assert not await spent.spend("j", 1_800)
    now["seconds"] = 1_401
    assert await spent.spend("j", 1_800)
