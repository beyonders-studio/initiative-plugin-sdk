"""Sign in with Initiative: the client half, for a plug-in people may open at
its own address as well as inside Initiative.

It is OpenID Connect's authorization code flow, with PKCE (``S256``) and a
nonce on every request, the plug-in authenticating at the token endpoint with
its own key as it does for every other token:

1. :meth:`SignIn.begin` gives the address to send the person to, and what to
   keep until they come back, in the plug-in's own session, never the URL.
2. Initiative signs them in. The sign-in reaches their whole account: nothing
   asks them for a place, and they switch community or initiative inside the
   plug-in.
3. :meth:`SignIn.complete` checks the address they came back to: it must name
   Initiative as its issuer (RFC 9207) and carry this sign-in's ``state``
   (``conformance/sign-in-response.json``). Then it spends the code and checks
   the ID token: the sign-in, and every community where the person may open
   the plug-in, each with its places (``conformance/id-token.json``).
4. :meth:`SignIn.refresh` renews on the server, answering the communities and
   places as they stand now. Initiative answers only while the person is still
   signed in to it and may still open the plug-in somewhere, so a refusal ends
   the plug-in's session.

People are sent to Initiative's public address; the plug-in may reach it at
another (``Initiative.base_url``), where its keys are read too.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlencode, urlsplit

from initiative_plugin_sdk.tokens import IdTokenClaims, JwksCache, TokenVerifier

if TYPE_CHECKING:
    from initiative_plugin_sdk.client import Initiative

#: Where the authorize request goes, on the deployment's own address.
AUTHORIZE_PATH = "/oauth/authorize"


@dataclass(frozen=True)
class PendingSignIn:
    """A sign-in started. Keep everything but ``url`` in the plug-in's own session."""

    url: str
    state: str
    nonce: str
    code_verifier: str
    redirect_uri: str


@dataclass(frozen=True)
class SignedIn:
    """A sign-in completed or renewed."""

    claims: IdTokenClaims
    id_token: str
    #: Keep it on the server only; it is spent with the plug-in's key.
    refresh_token: str
    #: When the ID token stops being good, in seconds since the epoch: renew before then.
    expires_at: int


class SignInError(Exception):
    """Initiative refused or abandoned the sign-in. ``error`` is the protocol's
    code: ``access_denied`` when the person cancelled, ``invalid_grant`` for a
    code or refresh token Initiative no longer honours, ``invalid_request`` for
    a response that is not this sign-in's or not Initiative's."""

    def __init__(self, error: str, description: str | None = None) -> None:
        super().__init__(f"{error}: {description}" if description else error)
        self.error = error
        self.description = description


class SignIn:
    def __init__(self, initiative: Initiative) -> None:
        self._initiative = initiative
        #: The deployment's public address: the ID token's issuer.
        self.issuer = initiative.public_base_url.removesuffix("/api/v1")
        self._verifier = TokenVerifier(
            public_id=initiative.public_id,
            base_url=initiative.base_url,
            jwks=JwksCache(initiative.http, clock=initiative.clock),
            clock=initiative.clock,
        )

    def begin(self, *, redirect_uri: str) -> PendingSignIn:
        """Start a sign-in. ``redirect_uri`` is the manifest's ``return_path``
        on the origin the plug-in's pages are served from, exactly."""
        state, nonce, verifier = _random(), _random(), _random()
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        query = urlencode(
            {
                "response_type": "code",
                "client_id": self._initiative.public_id,
                "redirect_uri": redirect_uri,
                "scope": "openid",
                "state": state,
                "nonce": nonce,
                "code_challenge": challenge.rstrip(b"=").decode("ascii"),
                "code_challenge_method": "S256",
            }
        )
        return PendingSignIn(
            url=f"{self.issuer}{AUTHORIZE_PATH}?{query}",
            state=state,
            nonce=nonce,
            code_verifier=verifier,
            redirect_uri=redirect_uri,
        )

    async def complete(self, returned: str, pending: PendingSignIn) -> SignedIn:
        """Finish a sign-in from the address the person came back to (its
        query, or the whole URL), with what :meth:`begin` gave."""
        query = (
            urlsplit(returned).query if "://" in returned or returned.startswith("/") else returned
        )
        params = {key: values[0] for key, values in parse_qs(query.lstrip("?")).items()}
        # RFC 9207: the response names who answered it, and Initiative always
        # does, so a response that does not is not Initiative's.
        issuer = params.get("iss")
        if issuer is None:
            raise SignInError("invalid_request", "the response does not name who answered it")
        if issuer != self.issuer:
            raise SignInError(
                "invalid_request", f"the response is from {issuer}, not {self.issuer}"
            )
        if params.get("state") != pending.state:
            raise SignInError("invalid_request", "the response is not for this sign-in")
        error = params.get("error")
        if error is not None:
            raise SignInError(error, params.get("error_description"))
        code = params.get("code")
        if not code:
            raise SignInError("invalid_request", "the response carries no code")
        return await self._redeem(
            [
                ("grant_type", "authorization_code"),
                ("code", code),
                ("redirect_uri", pending.redirect_uri),
                ("code_verifier", pending.code_verifier),
            ],
            nonce=pending.nonce,
        )

    async def refresh(self, refresh_token: str, *, sign_in: str) -> SignedIn:
        """Renew on the server the sign-in ``sign_in`` names (its ID token's),
        with the claims as they stand now. An ``invalid_grant`` means the
        person may no longer open the plug-in anywhere: end the plug-in's
        session."""
        renewed = await self._redeem(
            [("grant_type", "refresh_token"), ("refresh_token", refresh_token)]
        )
        # OpenID Connect Core §12.2: the same sign-in, and a fresh ID token with
        # no nonce. One that carries it is the sign-in's own, answered again.
        if renewed.claims.sign_in != sign_in:
            raise SignInError("invalid_response", "the renewal is another sign-in's")
        if renewed.claims.nonce is not None:
            raise SignInError("invalid_response", "a renewal's ID token carries no nonce")
        return renewed

    async def _redeem(self, grant: list[tuple[str, str]], *, nonce: str | None = None) -> SignedIn:
        from initiative_plugin_sdk.client import InitiativeRefused

        try:
            body: dict[str, Any] = await self._initiative.token_request(
                [*grant, *self._initiative.client_authentication()]
            )
        except InitiativeRefused as refused:
            raise SignInError(refused.error, refused.description) from None
        id_token = body.get("id_token")
        refresh_token = body.get("refresh_token")
        if not isinstance(id_token, str) or not isinstance(refresh_token, str):
            raise SignInError(
                "invalid_response", "the token response carries no ID token or refresh token"
            )
        claims = await self._verifier.id_token(id_token, issuer=self.issuer, nonce=nonce)
        return SignedIn(
            claims=claims, id_token=id_token, refresh_token=refresh_token, expires_at=claims.exp
        )


def _random() -> str:
    """32 random bytes, base64url: a state, a nonce or a PKCE verifier (RFC 7636 §4.1)."""
    return secrets.token_urlsafe(32)
