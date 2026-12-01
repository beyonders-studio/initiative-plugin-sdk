"""The plug-in's signing key.

A plug-in proves who it is to Initiative by signing a short JWT with its own
private key (``private_key_jwt``, RFC 7523). The deployment registers the
matching public key, as a JWKS, against the plug-in's public id; the private
key never leaves the plug-in.

Every plug-in key is Ed25519, signing EdDSA (RFC 8037): deterministic
signatures, a small key, and no other kind. Each key carries a ``kid``, by
default its RFC 7638 thumbprint, and each JWT names the ``kid`` it was signed
with, so rotating is: generate a new key, have the operator register a JWKS
holding both public keys, switch the plug-in to the new one, then drop the old.
"""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from initiative_plugin_sdk._jws import b64url_encode, encode_segment


@dataclass(frozen=True)
class SigningKey:
    """A plug-in's Ed25519 key and the ``kid`` it is registered under."""

    private_key: Ed25519PrivateKey
    kid: str

    @property
    def public_key(self) -> Ed25519PublicKey:
        return self.private_key.public_key()

    def private_pem(self) -> str:
        return self.private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode("ascii")


def pem_text(raw: str) -> str:
    """A PEM as written, with ``\\n`` typed literally, or base64 of the PEM."""
    if "-----BEGIN" in raw:
        return raw.replace("\\n", "\n")
    return base64.b64decode(raw).decode("utf-8")


def load_private_key(pem: str, kid: str | None = None) -> SigningKey:
    """A plug-in key from its PEM (as :func:`pem_text` reads it). ``kid``
    defaults to its thumbprint. Anything but an Ed25519 key is refused."""
    key = serialization.load_pem_private_key(pem_text(pem).encode("utf-8"), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("a plug-in key is Ed25519")
    return SigningKey(key, kid or thumbprint(key.public_key()))


def generate_key(kid: str | None = None) -> SigningKey:
    key = Ed25519PrivateKey.generate()
    return SigningKey(key, kid or thumbprint(key.public_key()))


def public_x(key: Ed25519PublicKey) -> str:
    return b64url_encode(
        key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    )


def public_jwk(key: SigningKey) -> dict[str, str]:
    """The key's public half as a JWK."""
    return {
        "kty": "OKP",
        "crv": "Ed25519",
        "x": public_x(key.public_key),
        "use": "sig",
        "alg": "EdDSA",
        "kid": key.kid,
    }


def public_jwks(*keys: SigningKey) -> dict[str, list[dict[str, str]]]:
    """The JWKS a deployment registers for the plug-in: every key it may sign with."""
    return {"keys": [public_jwk(key) for key in keys]}


def jwk_thumbprint(jwk: Mapping[str, Any]) -> str:
    """A public key's RFC 7638 SHA-256 thumbprint (members ``crv``, ``kty``,
    ``x``), base64url without padding: the fingerprint Initiative shows."""
    members = {"crv": jwk["crv"], "kty": jwk["kty"], "x": jwk["x"]}
    canonical = json.dumps(members, separators=(",", ":"), sort_keys=True)
    return b64url_encode(hashlib.sha256(canonical.encode("utf-8")).digest())


def thumbprint(key: Ed25519PublicKey) -> str:
    return jwk_thumbprint({"kty": "OKP", "crv": "Ed25519", "x": public_x(key)})


def sign_jwt(key: SigningKey, claims: Mapping[str, Any], typ: str = "JWT") -> str:
    """A compact JWT signed with the plug-in's key, naming its ``kid``."""
    signing_input = f"{encode_segment({'alg': 'EdDSA', 'kid': key.kid, 'typ': typ})}.{encode_segment(dict(claims))}"
    signature = key.private_key.sign(signing_input.encode("ascii"))
    return f"{signing_input}.{b64url_encode(signature)}"
