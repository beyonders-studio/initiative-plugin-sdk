"""Entitlement statements: what billing says a community holds of the plug-in,
signed by billing and checked here.

Billing signs each statement with its own Ed25519 key, a compact JWS with
header ``{alg: "EdDSA", typ: "initiative-entitlement+jwt", kid}`` and claims
``{iss: "initiative-billing", listing_uid, community_ref, sub, version, values,
iat}``. ``community_ref`` is billing's own reference for the community; ``sub``
is the plug-in's, the ``community_ref`` its own tokens carry there. Billing
learns it from Initiative the first time it signs for that community and keeps
it, so a statement signed for one community is refused in another's.
Initiative hands it on verbatim, on the ``entitlement`` hook and from
the plug-in API; it never signs one. Billing's public key reaches the plug-in
from the deployment, as the runtime fact ``entitlement_issuer_key`` in
:data:`ENTITLEMENT_ISSUER_KEY_ENV`, so Initiative can withhold a statement but
never mint one.

A statement is checked in this order, and refused at the first failure with a
:data:`StatementRefusal`:

1. the issuer key is configured (``no-key``) and is Ed25519 (``bad-key``);
2. it is a compact JWS with a JSON header (``malformed``), whose ``alg`` is
   ``EdDSA`` (``alg``) and ``typ`` is ``initiative-entitlement+jwt`` (``typ``);
3. the signature (``signature``);
4. ``iss`` is ``initiative-billing`` (``iss``) and ``listing_uid`` is the
   plug-in's own (``listing``);
5. ``sub`` is the community the statement is checked for, the hook's or the
   call's ``community_ref`` (``community``);
6. ``version`` is a whole number from 1 to 2^53 − 1 and ``values`` an object
   (``claims``).

Billing numbers versions by the microsecond, so a version needs 64 bits
wherever it is stored. A statement holds until one with a higher version
replaces it: keeping only the highest is the plug-in's, where it stores them.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from initiative_plugin_sdk._jws import b64url_decode, json_segment, whole_number
from initiative_plugin_sdk.keys import pem_text

logger = logging.getLogger(__name__)

#: The environment variable the deployment fills with billing's statement key (SPKI PEM).
ENTITLEMENT_ISSUER_KEY_ENV = "INITIATIVE_ENTITLEMENT_ISSUER_KEY_PEM"
#: Who signs every statement.
ENTITLEMENT_ISSUER = "initiative-billing"
#: A statement's JOSE ``typ``.
ENTITLEMENT_STATEMENT_TYPE = "initiative-entitlement+jwt"
#: The highest version a statement may carry: a JSON number every reader holds exactly.
MAX_STATEMENT_VERSION = 2**53 - 1

StatementRefusal = Literal[
    "no-key",
    "bad-key",
    "malformed",
    "alg",
    "typ",
    "signature",
    "iss",
    "listing",
    "community",
    "claims",
]

_SEGMENT = re.compile(r"^[A-Za-z0-9_-]+$")
_SIGNATURE = re.compile(r"^[A-Za-z0-9_-]*$")


class StatementRefused(Exception):
    """A statement was refused; ``reason`` names the first check that failed."""

    def __init__(self, reason: StatementRefusal) -> None:
        super().__init__(reason)
        self.reason: StatementRefusal = reason


@dataclass(frozen=True)
class Statement:
    """A verified statement."""

    #: The community it is for: the plug-in's own reference (``sub``).
    community_ref: str
    #: Rises with every new statement for the community.
    version: int
    #: The statement's values, whole. Their keys are agreed with billing.
    values: Mapping[str, Any] = field(repr=False)
    #: False when billing says the community holds nothing of the plug-in now.
    active: bool
    #: Why, when billing says: ``term_full`` is a community billing gives no seat.
    reason: str | None


class EntitlementStatements:
    """Checks billing's statements for one plug-in's listing.

    ``issuer_key_pem`` is billing's SPKI PEM (a PEM with literal ``\\n`` or
    base64 of the PEM also do); by default :data:`ENTITLEMENT_ISSUER_KEY_ENV`.
    Without a usable key every statement is refused, and why is logged once."""

    def __init__(self, *, listing_uid: str, issuer_key_pem: str | None = None) -> None:
        if not listing_uid:
            raise ValueError("listing_uid is the plug-in's own listing uid")
        self.listing_uid = listing_uid
        pem = (
            issuer_key_pem
            if issuer_key_pem is not None
            else os.environ.get(ENTITLEMENT_ISSUER_KEY_ENV)
        )
        key = _issuer_key(pem)
        self._key: Ed25519PublicKey | None = key if isinstance(key, Ed25519PublicKey) else None
        self._unusable: StatementRefusal | None = None if isinstance(key, Ed25519PublicKey) else key
        self._warned = False

    def verify(self, statement: object, *, community_ref: str) -> Statement:
        """The statement, once it verifies for ``community_ref`` (the community
        the hook's or the call's token names, which its ``sub`` must be), or
        :class:`StatementRefused`."""
        if self._key is None:
            reason = self._unusable or "no-key"
            if not self._warned:
                self._warned = True
                logger.warning("entitlement statements are all refused: %s", reason)
            raise StatementRefused(reason)
        parts = statement.split(".") if isinstance(statement, str) else []
        # An unsigned token's signature is empty: the alg check refuses it by name.
        if (
            len(parts) != 3
            or not _SEGMENT.match(parts[0])
            or not _SEGMENT.match(parts[1])
            or not _SIGNATURE.match(parts[2])
        ):
            raise StatementRefused("malformed")
        try:
            header = json_segment(parts[0])
        except ValueError:
            raise StatementRefused("malformed") from None
        if not isinstance(header, dict):
            raise StatementRefused("malformed")
        if header.get("alg") != "EdDSA":
            raise StatementRefused("alg")
        if header.get("typ") != ENTITLEMENT_STATEMENT_TYPE:
            raise StatementRefused("typ")
        try:
            self._key.verify(b64url_decode(parts[2]), f"{parts[0]}.{parts[1]}".encode("ascii"))
        except (InvalidSignature, ValueError):
            raise StatementRefused("signature") from None
        try:
            claims = json_segment(parts[1])
        except ValueError:
            raise StatementRefused("claims") from None
        if not isinstance(claims, dict):
            raise StatementRefused("claims")
        if claims.get("iss") != ENTITLEMENT_ISSUER:
            raise StatementRefused("iss")
        if claims.get("listing_uid") != self.listing_uid:
            raise StatementRefused("listing")
        subject = claims.get("sub")
        if not isinstance(subject, str) or not community_ref or subject != community_ref:
            raise StatementRefused("community")
        version = whole_number(claims.get("version"))
        values = claims.get("values")
        if (
            version is None
            or not 1 <= version <= MAX_STATEMENT_VERSION
            or not isinstance(values, dict)
        ):
            raise StatementRefused("claims")
        reason = values.get("reason")
        return Statement(
            community_ref=subject,
            version=version,
            values=values,
            active=values.get("active") is not False,
            reason=reason if isinstance(reason, str) else None,
        )


def _issuer_key(pem: str | None) -> Ed25519PublicKey | StatementRefusal:
    if not pem:
        return "no-key"
    try:
        key = serialization.load_pem_public_key(pem_text(pem).encode("utf-8"))
    except (ValueError, TypeError, UnicodeDecodeError):
        return "bad-key"
    return key if isinstance(key, Ed25519PublicKey) else "bad-key"
