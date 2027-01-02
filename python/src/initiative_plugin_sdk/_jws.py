"""Compact JWS pieces: base64url without padding, JSON segments, and checking a
signature.

Every token in Initiative's protocol is a compact JWS signed with Ed25519
(EdDSA, RFC 8037).
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Iterable
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    """Decode base64url with or without padding; raises ``ValueError`` on anything else."""
    if not isinstance(text, str):
        raise ValueError("not text")
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError) as exc:
        raise ValueError("not base64url") from exc


def json_segment(text: str) -> Any:
    """A segment's JSON, or ``ValueError``: nested deeper than a reader
    follows is not JSON here either."""
    try:
        return json.loads(b64url_decode(text).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("not JSON") from exc


def signed_by(keys: Iterable[Ed25519PublicKey], header: str, payload: str, signature: str) -> bool:
    """Whether one of ``keys`` signed a JWS, given as its three parts."""
    for key in keys:
        try:
            key.verify(b64url_decode(signature), f"{header}.{payload}".encode("ascii"))
            return True
        except (InvalidSignature, ValueError):
            continue
    return False


def encode_segment(value: Any) -> str:
    return b64url_encode(json.dumps(value, separators=(",", ":")).encode("utf-8"))


def whole_number(value: object) -> int | None:
    """``value`` as a whole number, as JSON readers outside Python see one
    (``60`` and ``60.0`` alike), or ``None``. A boolean is never one."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def text(value: object) -> str | None:
    """``value`` when it is a non-empty string, else ``None``."""
    return value if isinstance(value, str) and value else None
