"""Sealing what the plug-in hands out and must read back unchanged.

AES-256-GCM, under a key derived for each use from the plug-in's sealing
secret (HKDF-SHA256, ``info`` = ``<namespace>:<use>``), with the use as
associated data, so a value sealed for one use is never read as another's:
a pending sign-in, a renewal, an MCP client's id, Initiative's refresh token
at rest.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Mapping
from functools import cache
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from initiative_plugin_sdk._jws import b64url_decode, b64url_encode


class Unsealable(Exception):
    """Not sealed by this sealer for this use, or older than allowed."""


class Sealer:
    """Seals and opens values for one plug-in. ``secret`` is at least 32
    characters; ``namespace`` keeps one plug-in's keys apart from another's
    sharing a secret (``hoard``)."""

    #: The least secret the sealing key is made from.
    MIN_SECRET_LENGTH = 32

    def __init__(
        self, secret: str, *, namespace: str, clock: Callable[[], float] = time.time
    ) -> None:
        if len(secret) < self.MIN_SECRET_LENGTH:
            raise ValueError(f"the sealing secret is at least {self.MIN_SECRET_LENGTH} characters")
        if not namespace:
            raise ValueError("namespace is the plug-in's own name")
        self._secret = secret.encode("utf-8")
        self._namespace = namespace
        self._clock = clock

    @cache  # noqa: B019 - one per use, for the life of the sealer
    def _aead(self, use: str) -> AESGCM:
        key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=None,
            info=f"{self._namespace}:{use}".encode(),
        ).derive(self._secret)
        return AESGCM(key)

    def seal(self, use: str, payload: Mapping[str, Any]) -> str:
        """``payload`` sealed for ``use``, with the time it was sealed."""
        nonce = os.urandom(12)
        body = json.dumps({"p": dict(payload), "t": int(self._clock())}, separators=(",", ":"))
        return b64url_encode(nonce + self._aead(use).encrypt(nonce, body.encode(), use.encode()))

    def unseal(self, use: str, sealed: str, *, max_age: float | None = None) -> dict[str, Any]:
        """The payload sealed for ``use``, or :class:`Unsealable`. With
        ``max_age`` (seconds), one sealed longer ago is refused."""
        try:
            raw = b64url_decode(sealed)
            body = json.loads(self._aead(use).decrypt(raw[:12], raw[12:], use.encode()))
        except (ValueError, InvalidTag, TypeError, RecursionError) as exc:
            raise Unsealable(use) from exc
        if (
            not isinstance(body, dict)
            or not isinstance(body.get("p"), dict)
            or not isinstance(body.get("t"), int)
        ):
            raise Unsealable(use)
        if max_age is not None and self._clock() - body["t"] > max_age:
            raise Unsealable(f"{use}: too old")
        return body["p"]
