#!/usr/bin/env node
/**
 * Generate the conformance vectors in `conformance/`: the cases every edition
 * of the SDK must answer the same way, from the test keys in
 * `conformance/keys/`.
 *
 * Ed25519 signatures are deterministic and every claim here is fixed, so the
 * same keys always give the same files: CI regenerates them and fails when
 * the committed ones differ.
 *
 *   node scripts/generate-conformance.mjs           # write them
 *   node scripts/generate-conformance.mjs --check   # exit non-zero if any is stale
 */

import { createHmac, createPrivateKey, createPublicKey, sign } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const dir = join(root, "conformance");
const check = process.argv.includes("--check");

const key = (name) => createPrivateKey(readFileSync(join(dir, "keys", `${name}.pem`), "utf-8"));
const initiative = key("initiative");
const stranger = key("stranger");
const billing = key("billing");

const PUBLIC_ID = "acme.tracker";
const LISTING_UID = "K7M2QX8N4TVB9C";
/** Every case's clock, in seconds since the epoch, unless it says otherwise. */
const NOW = 1_780_000_000;
const KID = "platform-1";

const part = (value) => Buffer.from(typeof value === "string" ? value : JSON.stringify(value), "utf-8").toString("base64url");

/** A compact JWS: `header` and `payload` as given, signed by `signer` (or the signature given). */
function jws(header, payload, signer = initiative, signature) {
  const input = `${part(header)}.${part(payload)}`;
  const signed = signature ?? (signer ? sign(null, Buffer.from(input), signer).toString("base64url") : "");
  return `${input}.${signed}`;
}

function publicJwk(privateKey, kid) {
  const { kty, crv, x } = createPublicKey(privateKey).export({ format: "jwk" });
  return kid === null ? { kty, crv, x, use: "sig", alg: "EdDSA" } : { kty, crv, x, use: "sig", alg: "EdDSA", kid };
}

// ---------------------------------------------------------------------------
// tokens.json: Initiative's tokens, as a plug-in verifies them.

const CONTEXT = "initiative-context+jwt";
const HANDOFF = "initiative-handoff+jwt";

const base = (extra = {}) => ({
  jti: "jti-1",
  iss: "initiative",
  aud: `initiative-plugin:${PUBLIC_ID}`,
  iat: NOW,
  exp: NOW + 60,
  community_ref: "gref_1",
  plugin_install_id: 1,
  community_status: "active",
  ...extra,
});
const endpointClaims = (extra = {}) =>
  base({ scope: "endpoint", endpoint_id: `plugin.${PUBLIC_ID}.open-tickets`, ...extra });
const lifecycleClaims = (extra = {}) => base({ scope: "lifecycle", hook: "installed", ...extra });
const handoffClaims = (extra = {}) =>
  base({ sub: "uref_alice", surface_id: "board", initiative_id: 4, community_admin: true, permissions: ["use"], ...extra });

const header = (typ, extra = {}) => ({ alg: "EdDSA", typ, kid: KID, ...extra });
const context = (claims, head = header(CONTEXT), signer = initiative) => jws(head, claims, signer);

const ok = { ok: true };
const refused = (code) => ({ ok: false, code });
const fromPlugin = { act: { sub: "acme.github" }, actor: "member", member: "uref_alice", initiative_id: 5 };
const fromAction = { viewer: "uref_alice", subject: { type: "task", id: 7 }, initiative_id: 5 };

const tokenCases = [
  ["an endpoint call", "context", context(endpointClaims()), ok],
  ["another plug-in's call for a member", "context", context(endpointClaims(fromPlugin)), ok],
  ["another plug-in's call as the community", "context", context(endpointClaims({ act: { sub: "acme.github" }, actor: "installation" })), ok],
  ["an action's call", "context", context(endpointClaims(fromAction)), ok],
  ["a hook's token, as a context token", "context", context(lifecycleClaims()), ok],
  ["a token with no community status", "context", context(endpointClaims({ community_status: undefined })), refused("claims")],
  ["a community on hold", "context", context(endpointClaims({ community_status: "on_hold" })), ok],
  ["a community status added since", "context", context(endpointClaims({ community_status: "archived" })), ok],
  ["not a JWT", "context", "abc", refused("malformed")],
  ["three parts that are not JSON", "context", "a.b.c", refused("malformed")],
  ["a payload that is not an object", "context", jws(header(CONTEXT), [1, 2]), refused("malformed")],
  ["a handoff presented as a context token", "context", context(endpointClaims(), header(HANDOFF)), refused("type")],
  ["no typ", "context", context(endpointClaims(), { alg: "EdDSA", kid: KID }), refused("type")],
  ["HS256", "context", context(endpointClaims(), header(CONTEXT, { alg: "HS256" })), refused("algorithm")],
  ["alg none, unsigned", "context", jws(header(CONTEXT, { alg: "none" }), endpointClaims(), null), refused("algorithm")],
  ["a key nobody published", "context", context(endpointClaims(), header(CONTEXT, { kid: "platform-9" })), refused("key")],
  ["signed by another key under the published kid", "context", context(endpointClaims(), header(CONTEXT), stranger), refused("signature")],
  ["a signature that is not one", "context", jws(header(CONTEXT), endpointClaims(), null, "AAAA"), refused("signature")],
  ["another plug-in's audience", "context", context(endpointClaims({ aud: "initiative-plugin:acme.other" })), refused("audience")],
  ["another issuer", "context", context(endpointClaims({ iss: "elsewhere" })), refused("issuer")],
  ["expired, inside the leeway", "context", context(endpointClaims({ iat: NOW - 90, exp: NOW - 30 })), ok],
  ["expired, past the leeway", "context", context(endpointClaims({ iat: NOW - 91, exp: NOW - 31 })), refused("expired")],
  ["issued ahead of the clock, inside the leeway", "context", context(endpointClaims({ iat: NOW + 30, exp: NOW + 90 })), ok],
  ["issued ahead of the clock, past the leeway", "context", context(endpointClaims({ iat: NOW + 31, exp: NOW + 91 })), refused("not_yet_valid")],
  ["no exp", "context", context(endpointClaims({ exp: undefined })), refused("claims")],
  ["no jti", "context", context(endpointClaims({ jti: undefined })), refused("claims")],
  ["no community", "context", context(endpointClaims({ community_ref: undefined })), refused("claims")],
  ["an install that is not one", "context", context(endpointClaims({ plugin_install_id: "3" })), refused("claims")],
  ["an unknown scope", "context", context(endpointClaims({ scope: "admin" })), refused("claims")],
  ["an actor without a calling plug-in", "context", context(endpointClaims({ actor: "installation" })), refused("claims")],
  ["a member without a calling plug-in", "context", context(endpointClaims({ member: "uref_alice" })), refused("claims")],
  ["a calling plug-in with no actor", "context", context(endpointClaims({ act: { sub: "acme.github" } })), refused("claims")],
  ["a calling plug-in named by a string", "context", context(endpointClaims({ act: "acme.github", actor: "installation" })), refused("claims")],
  ["an unknown actor", "context", context(endpointClaims({ act: { sub: "acme.github" }, actor: "robot" })), refused("claims")],
  ["a member call naming no member", "context", context(endpointClaims({ act: { sub: "acme.github" }, actor: "member" })), refused("claims")],
  ["an initiative that is not one", "context", context(endpointClaims({ initiative_id: 0 })), refused("claims")],
  ["a viewer without an item", "context", context(endpointClaims({ viewer: "uref_alice" })), refused("claims")],
  ["an action's call from another plug-in", "context", context(endpointClaims({ ...fromAction, act: { sub: "acme.github" }, actor: "installation" })), refused("claims")],
  ["an item of an unknown kind", "context", context(endpointClaims({ viewer: "uref_alice", subject: { type: "planet", id: 7 } })), refused("claims")],
  ["the hook it was minted for", "lifecycle", context(lifecycleClaims()), ok],
  ["another hook's token", "lifecycle", context(lifecycleClaims({ hook: "uninstalled" })), refused("claims")],
  ["an endpoint call's token on a hook", "lifecycle", context(endpointClaims()), refused("claims")],
  ["another plug-in calling a hook", "lifecycle", context(lifecycleClaims({ act: { sub: "acme.github" }, actor: "installation" })), refused("claims")],
  ["a page handoff", "handoff", jws(header(HANDOFF), handoffClaims()), ok],
  ["a context token presented as a handoff", "handoff", context(handoffClaims()), refused("type")],
  ["a handoff naming no member", "handoff", jws(header(HANDOFF), handoffClaims({ sub: undefined })), refused("claims")],
  ["a handoff naming no page", "handoff", jws(header(HANDOFF), handoffClaims({ surface_id: undefined })), refused("claims")],
  ["a handoff opened for the whole community", "handoff", jws(header(HANDOFF), handoffClaims({ initiative_id: undefined })), ok],
  ["a handoff naming an initiative that is not one", "handoff", jws(header(HANDOFF), handoffClaims({ initiative_id: "4" })), refused("claims")],
  ["a handoff naming initiative 0", "handoff", jws(header(HANDOFF), handoffClaims({ initiative_id: 0 })), refused("claims")],
];

const tokenKeyless = [
  ["a token naming no key, against a set published without one", "context", jws({ alg: "EdDSA", typ: CONTEXT }, endpointClaims()), ok],
  ["a token naming a key, against a set published without one", "context", context(endpointClaims()), refused("key")],
  ["a token naming no key, signed by another", "context", jws({ alg: "EdDSA", typ: CONTEXT }, endpointClaims(), stranger), refused("signature")],
];

const tokens = {
  about:
    "Initiative's tokens as a plug-in verifies them. For each case: verify `token` as `verify` says (`context` takes a context or lifecycle token; `lifecycle` takes one for `hook`; `handoff` a page handoff), for `publicId`, against the key set named by `jwks`, with the clock at `now` (seconds since the epoch) and 30 seconds of leeway. `expect` is acceptance, or refusal with the code of the first check that fails. Then present each replay's token at each time in order, recording its jti as spent until exp + 330 seconds once it is accepted: a jti already spent is refused as `replayed`.",
  publicId: PUBLIC_ID,
  hook: "installed",
  now: NOW,
  jwks: {
    initiative: { keys: [publicJwk(initiative, KID)] },
    keyless: { keys: [publicJwk(initiative, null)] },
  },
  cases: [
    ...tokenCases.map(([name, verify, token, expect]) => ({ name, verify, jwks: "initiative", token, expect })),
    ...tokenKeyless.map(([name, verify, token, expect]) => ({ name, verify, jwks: "keyless", token, expect })),
  ],
  replays: [
    {
      name: "a handoff opened twice",
      verify: "handoff",
      jwks: "initiative",
      token: jws(header(HANDOFF), handoffClaims({ jti: "jti-handoff" })),
      presented: [
        { now: NOW, expect: ok },
        { now: NOW + 10, expect: refused("replayed") },
      ],
    },
    {
      name: "a handoff presented again past its exp, while the leeway still takes it",
      verify: "handoff",
      jwks: "initiative",
      token: jws(header(HANDOFF), handoffClaims({ jti: "jti-late" })),
      presented: [
        { now: NOW + 50, expect: ok },
        { now: NOW + 75, expect: refused("replayed") },
        { now: NOW + 90, expect: refused("replayed") },
      ],
    },
    {
      name: "an endpoint call's token sent twice",
      verify: "context",
      jwks: "initiative",
      token: context(endpointClaims({ jti: "jti-call" })),
      presented: [
        { now: NOW, expect: ok },
        { now: NOW + 1, expect: refused("replayed") },
      ],
    },
  ],
};

// ---------------------------------------------------------------------------
// id-token.json: Sign in with Initiative's ID token, which reaches the person's whole account.

const ISSUER = "https://initiative.example.com";
const NONCE = "nonce-1";
const wholeCommunity = { permissions: ["use"] };
const castle = { initiative_id: 4, initiative_name: "Castle", initiative_moderator: true, permissions: ["use", "edit"] };
const barovia = (extra = {}) => ({
  sub: "uref_alice",
  community_ref: "gref_1",
  community_name: "Barovia",
  community_status: "active",
  plugin_install_id: 1,
  surface_id: "board",
  community_admin: true,
  places: [wholeCommunity, castle],
  ...extra,
});
const vallaki = {
  sub: "uref_alice_v",
  community_ref: "gref_2",
  community_name: "Vallaki",
  community_status: "read_only",
  plugin_install_id: 2,
  surface_id: "board",
  community_admin: false,
  places: [{ initiative_id: 9, initiative_name: "Town", initiative_moderator: false, permissions: ["use"] }],
};
const signInClaims = (extra = {}) => ({
  jti: "jti-id",
  iss: ISSUER,
  aud: PUBLIC_ID,
  iat: NOW,
  exp: NOW + 600,
  sub: "sign-in-1",
  nonce: NONCE,
  auth_time: NOW - 60,
  communities: [barovia()],
  ...extra,
});
const idToken = (claims, head = header("JWT")) => jws(head, claims);

const parsedPlace = ({ initiative_id = null, initiative_name = null, initiative_moderator = false, permissions }) => ({
  initiative_id,
  initiative_name,
  initiative_moderator,
  permissions,
});
const parsedCommunity = ({ sub, surface_id, places, ...community }) => ({
  member: sub,
  community_ref: community.community_ref,
  community_name: community.community_name,
  community_status: community.community_status,
  plugin_install_id: community.plugin_install_id,
  page: surface_id,
  community_admin: community.community_admin,
  places: places.map(parsedPlace),
});
const signedIn = (claims) => ({
  ok: true,
  claims: {
    sign_in: claims.sub,
    nonce: claims.nonce ?? null,
    auth_time: claims.auth_time ?? null,
    communities: claims.communities.map(parsedCommunity),
  },
});
const idTokenCase = (name, claims, expect, { nonce = NONCE, token = idToken(claims) } = {}) => ({
  name,
  token,
  nonce,
  expect: expect === ok ? signedIn(claims) : expect,
});
const oldShape = signInClaims({
  sub: "uref_alice",
  communities: undefined,
  community_ref: "gref_1",
  community_status: "active",
  plugin_install_id: 1,
  surface_id: "board",
  initiative_id: 4,
  permissions: ["use"],
});

const idTokens = {
  about:
    "Sign in with Initiative's ID token, which reaches the person's whole account. For each case: verify `token` as an ID token for the client `publicId` from `issuer`, against `jwks`, with the clock at `now` and 30 seconds of leeway, and, when `nonce` is not null, requiring that nonce. `expect` is refusal with a code, as in tokens.json, or acceptance with what the token says: the sign-in (`sub`), the nonce and auth_time (null when absent), and each community in order, its member (the entry's `sub`) and page (`surface_id`), and its places in order. A place without `initiative_id` is the whole community; a missing `initiative_name` reads as null and a missing `initiative_moderator` as false.",
  publicId: PUBLIC_ID,
  issuer: ISSUER,
  now: NOW,
  jwks: { keys: [publicJwk(initiative, KID)] },
  cases: [
    idTokenCase("a sign-in to one community, as a whole and in an initiative", signInClaims(), ok),
    idTokenCase("a renewal: two communities, no nonce", signInClaims({ nonce: undefined, communities: [barovia(), vallaki] }), ok, { nonce: null }),
    idTokenCase("another sign-in's nonce", signInClaims({ nonce: "nonce-2" }), refused("claims")),
    idTokenCase("naming no sign-in", signInClaims({ sub: undefined }), refused("claims")),
    idTokenCase("no communities", signInClaims({ communities: [] }), refused("claims")),
    idTokenCase("the one-place shape of before", oldShape, refused("claims")),
    idTokenCase("a community that is not an object", signInClaims({ communities: ["gref_1"] }), refused("claims")),
    idTokenCase("a community with no places", signInClaims({ communities: [barovia({ places: [] })] }), refused("claims")),
    idTokenCase("a community naming no places", signInClaims({ communities: [barovia({ places: undefined })] }), refused("claims")),
    idTokenCase("a community with no name", signInClaims({ communities: [barovia({ community_name: undefined })] }), refused("claims")),
    idTokenCase("a community naming no community", signInClaims({ communities: [barovia({ community_ref: undefined })] }), refused("claims")),
    idTokenCase("a community naming no member", signInClaims({ communities: [barovia({ sub: undefined })] }), refused("claims")),
    idTokenCase("a community naming no page", signInClaims({ communities: [barovia({ surface_id: undefined })] }), refused("claims")),
    idTokenCase("a community status added since", signInClaims({ communities: [vallaki, barovia({ community_status: "archived" })] }), ok),
    idTokenCase("a community with no status", signInClaims({ communities: [vallaki, barovia({ community_status: undefined })] }), refused("claims")),
    idTokenCase("an install that is not one", signInClaims({ communities: [barovia({ plugin_install_id: "1" })] }), refused("claims")),
    idTokenCase("a place that is not an object", signInClaims({ communities: [barovia({ places: [4] })] }), refused("claims")),
    idTokenCase("an initiative that is not one", signInClaims({ communities: [barovia({ places: [{ ...castle, initiative_id: 0 }] })] }), refused("claims")),
    idTokenCase("a moderator of no initiative", signInClaims({ communities: [barovia({ places: [{ initiative_moderator: false, permissions: ["use"] }] })] }), refused("claims")),
    idTokenCase("a handoff's type", signInClaims(), refused("type"), { token: idToken(signInClaims(), header(HANDOFF)) }),
    idTokenCase("a handoff's audience", signInClaims({ aud: `initiative-plugin:${PUBLIC_ID}` }), refused("audience")),
    idTokenCase("a handoff's issuer", signInClaims({ iss: "initiative" }), refused("issuer")),
    idTokenCase("expired, past the leeway", signInClaims({ iat: NOW - 700, exp: NOW - 31 }), refused("expired")),
  ],
};

// ---------------------------------------------------------------------------
// token-endpoint.json: how the token endpoint's answers are told apart.

const tokenEndpoint = {
  about:
    "Answers from Initiative's token endpoint, and what each means. `token`: a token was issued. `refused`, with the OAuth `error`: Initiative said no in the protocol (RFC 6749 §5.2), and saying it again will not change that; an answer naming no OAuth error has refused nothing. `consent_required`: the member's consent is missing. `unavailable`: Initiative did not answer, or answered with a timeout, a rate limit, a server error, a redirect, or a success that carries no token (a maintenance page, say); the same request may succeed later. `body` is sent as JSON, and null as no body at all; `text` is sent as it is; `failure` is a request that got no answer (`network`) or none in time (`timeout`).",
  cases: [
    { name: "a token", status: 200, body: { access_token: "iat_1", token_type: "Bearer", expires_in: 600, scope: "projects:read" }, expect: "token" },
    { name: "a token of another type", status: 200, body: { access_token: "iat_1", token_type: "mac", expires_in: 600 }, expect: "refused", error: "invalid_response" },
    { name: "a success carrying no token", status: 200, body: { token_type: "Bearer" }, expect: "unavailable" },
    { name: "a success that is a page", status: 200, text: "<html>Back soon</html>", expect: "unavailable" },
    { name: "a redirect", status: 302, body: null, expect: "unavailable" },
    { name: "removed from that initiative", status: 400, body: { error: "invalid_target", error_description: "the installation is not placed in that initiative" }, expect: "refused", error: "invalid_target" },
    { name: "uninstalled", status: 400, body: { error: "invalid_grant", error_description: "unknown installation" }, expect: "refused", error: "invalid_grant" },
    { name: "an assertion Initiative does not take", status: 401, body: { error: "invalid_client" }, expect: "refused", error: "invalid_client" },
    { name: "a scope not granted", status: 400, body: { error: "invalid_scope" }, expect: "refused", error: "invalid_scope" },
    { name: "an error that is not JSON", status: 400, text: "Bad Request", expect: "unavailable" },
    { name: "an error that names no OAuth error", status: 400, body: { detail: "not oauth" }, expect: "unavailable" },
    { name: "the member's consent is missing", status: 400, body: { error: "consent_required", error_description: "no live consent" }, expect: "consent_required" },
    { name: "rate-limited", status: 429, body: { error: "Rate limit exceeded: 100 per 1 minute" }, expect: "unavailable" },
    { name: "a timeout", status: 408, body: null, expect: "unavailable" },
    { name: "a server error", status: 500, body: { detail: "internal" }, expect: "unavailable" },
    { name: "a proxy's error page", status: 502, text: "<html>Bad Gateway</html>", expect: "unavailable" },
    { name: "unavailable", status: 503, body: null, expect: "unavailable" },
    { name: "no answer", failure: "network", expect: "unavailable" },
    { name: "no answer in time", failure: "timeout", expect: "unavailable" },
  ],
};

// ---------------------------------------------------------------------------
// assertion.json: where an assertion is addressed.

const assertion = {
  about:
    "The assertion a plug-in signs to authenticate at the token endpoint. Initiative takes it only when `aud` is its public token endpoint exactly, while the request may go to an address only the deployment reaches. For each case: the token request goes to `request`, and the assertion carries `iss` and `sub` = the public id, `aud` as given, and a lifetime of 60 seconds.",
  publicId: PUBLIC_ID,
  lifetimeSeconds: 60,
  cases: [
    { name: "reached at its public address", baseUrl: "https://initiative.example.com/api/v1", publicBaseUrl: null, request: "https://initiative.example.com/api/v1/plugin-platform/oauth/token", aud: "https://initiative.example.com/api/v1/plugin-platform/oauth/token" },
    { name: "reached at a private address", baseUrl: "http://initiative:8173/api/v1", publicBaseUrl: "https://initiative.example.com/api/v1", request: "http://initiative:8173/api/v1/plugin-platform/oauth/token", aud: "https://initiative.example.com/api/v1/plugin-platform/oauth/token" },
    { name: "addresses written with a trailing slash", baseUrl: "http://initiative:8173/api/v1/", publicBaseUrl: "https://initiative.example.com/api/v1/", request: "http://initiative:8173/api/v1/plugin-platform/oauth/token", aud: "https://initiative.example.com/api/v1/plugin-platform/oauth/token" },
  ],
};

// ---------------------------------------------------------------------------
// sign-in-response.json: the address a person comes back to from Sign in with Initiative.

const signInResponse = {
  about:
    "The address Initiative sends a person back to after Sign in with Initiative, checked before the code is spent. The sign-in was started with `state`, against the deployment at `issuer`. `expect` is `code` (spend it) or the error the sign-in fails with: `invalid_request` for a response that is not this sign-in's or not Initiative's, or the protocol's own error, which Initiative sends with its issuer and the state.",
  issuer: ISSUER,
  state: "state-1",
  cases: [
    { name: "a code", query: `code=icd_1&state=state-1&iss=${encodeURIComponent(ISSUER)}`, expect: "code" },
    { name: "a code from a response naming no issuer", query: "code=icd_1&state=state-1", expect: "invalid_request" },
    { name: "a code from another issuer", query: `code=icd_1&state=state-1&iss=${encodeURIComponent("https://elsewhere.example")}`, expect: "invalid_request" },
    { name: "another sign-in's code", query: `code=icd_1&state=state-2&iss=${encodeURIComponent(ISSUER)}`, expect: "invalid_request" },
    { name: "no code", query: `state=state-1&iss=${encodeURIComponent(ISSUER)}`, expect: "invalid_request" },
    { name: "the person cancelled", query: `error=access_denied&state=state-1&iss=${encodeURIComponent(ISSUER)}`, expect: "access_denied" },
    { name: "an error naming no issuer", query: "error=access_denied&state=state-1", expect: "invalid_request" },
  ],
};

// ---------------------------------------------------------------------------
// statements.json: billing's entitlement statements.

// The community the statement is checked for: the plug-in's own reference,
// as the hook's or the call's token names it.
const STATEMENT_COMMUNITY = "gref_1";
const statementClaims = (extra = {}) => ({
  iss: "initiative-billing",
  listing_uid: LISTING_UID,
  community_ref: "bref_1",
  sub: STATEMENT_COMMUNITY,
  version: 4,
  values: { monthly_allowance: 30000, packs_purchased: 0 },
  iat: NOW,
  ...extra,
});
const statementHeader = (extra = {}) => ({ alg: "EdDSA", typ: "initiative-entitlement+jwt", kid: "billing-1", ...extra });
const statementOf = (claims = {}, head = {}, signer = billing) => jws(statementHeader(head), statementClaims(claims), signer);
const accepted = (version, active = true, reason = null) => ({ ok: true, version, active, reason });

const statements = {
  about:
    "Billing's signed entitlement statements, verified with billing's public keys (`issuerKey`, SPKI PEMs one after another, as while billing changes its key) for the listing `listingUid` and the community `communityRef`, the plug-in's own reference that the statement's `sub` must name. `expect` is acceptance, with the version and whether the community holds the plug-in, or refusal with the reason of the first check that fails. Billing numbers versions by the microsecond, so a version is a whole number from 1 to 2^53 − 1: a store must hold 64 bits.",
  listingUid: LISTING_UID,
  communityRef: STATEMENT_COMMUNITY,
  // Every statement is signed with the second.
  issuerKey: [initiative, billing].map((one) => createPublicKey(one).export({ type: "spki", format: "pem" })).join(""),
  cases: [
    { name: "a statement", statement: statementOf(), expect: accepted(4) },
    { name: "a version in microseconds", statement: statementOf({ version: 1_780_000_000_123_456 }), expect: accepted(1_780_000_000_123_456) },
    { name: "the highest version", statement: statementOf({ version: 2 ** 53 - 1 }), expect: accepted(2 ** 53 - 1) },
    { name: "a version past 2^53 − 1", statement: statementOf({ version: 2 ** 53 }), expect: { ok: false, reason: "claims" } },
    { name: "version 0", statement: statementOf({ version: 0 }), expect: { ok: false, reason: "claims" } },
    { name: "a fractional version", statement: statementOf({ version: 4.5 }), expect: { ok: false, reason: "claims" } },
    { name: "a version written as text", statement: statementOf({ version: "4" }), expect: { ok: false, reason: "claims" } },
    { name: "values that are not an object", statement: statementOf({ values: [1] }), expect: { ok: false, reason: "claims" } },
    { name: "a community given no seat", statement: statementOf({ version: 5, values: { active: false, reason: "term_full" } }), expect: accepted(5, false, "term_full") },
    { name: "another plug-in's statement", statement: statementOf({ listing_uid: "ZZZZZZZZZZZZZZ" }), expect: { ok: false, reason: "listing" } },
    { name: "another community's statement", statement: statementOf({ sub: "gref_2" }), expect: { ok: false, reason: "community" } },
    { name: "a statement naming no community", statement: statementOf({ sub: undefined }), expect: { ok: false, reason: "community" } },
    { name: "a community named by a number", statement: statementOf({ sub: 1 }), expect: { ok: false, reason: "community" } },
    { name: "billing's own reference as the community", statement: statementOf({ sub: "bref_1" }), expect: { ok: false, reason: "community" } },
    { name: "another issuer", statement: statementOf({ iss: "initiative" }), expect: { ok: false, reason: "iss" } },
    { name: "signed by another key", statement: statementOf({}, {}, stranger), expect: { ok: false, reason: "signature" } },
    { name: "another type", statement: statementOf({}, { typ: "JWT" }), expect: { ok: false, reason: "typ" } },
    { name: "another algorithm", statement: statementOf({}, { alg: "ES256" }), expect: { ok: false, reason: "alg" } },
    { name: "not a statement", statement: "abc", expect: { ok: false, reason: "malformed" } },
  ],
};

// ---------------------------------------------------------------------------
// cookies.json: the cookies a request carries.

const cookie = (name, headers, value) => ({ name, headers, value });
const cookies = {
  about:
    "The plug-in's session cookie, as a request carries it: read from every `Cookie` header, joined with `; `, each cookie `name=value` split on its first `=`, a value in double quotes unquoted, and a name repeated taking its last value. The session and the CSRF check read cookies the same way, so the check can never see fewer of the plug-in's cookies than the session does. `value` is what `cookie` reads as, or null when the request does not carry it.",
  cookie: "hoard_session",
  cases: [
    cookie("one cookie", ["hoard_session=abc"], "abc"),
    cookie("several in one header", ["theme=dark; hoard_session=abc; lang=en"], "abc"),
    cookie("a malformed cookie before the session", ['x="a"b; hoard_session=abc'], "abc"),
    cookie("an unclosed quote before the session", ['x="a; hoard_session=abc'], "abc"),
    cookie("split across headers", ["theme=dark", "hoard_session=abc"], "abc"),
    cookie("no space after the separator", ["theme=dark;hoard_session=abc"], "abc"),
    cookie("a name repeated", ["hoard_session=old; hoard_session=new"], "new"),
    cookie("a cookie with no value before the session", ["flag; hoard_session=abc"], "abc"),
    cookie("a quoted value", ['hoard_session="abc"'], "abc"),
    cookie("an empty header", [""], null),
    cookie("no cookie of the plug-in's", ["theme=dark"], null),
    cookie("names that only look like it", ["hoard_session_old=abc; xhoard_session=abc"], null),
    cookie("a value left encoded", ["hoard_session=a%3Db"], "a%3Db"),
  ],
};

// ---------------------------------------------------------------------------
// deliveries.json: what a webhook subscription delivers.

const DELIVERY_COMMUNITY = "gref_1";
const DELIVERY_SECRET = "whsec_conformance_gref_1_7";
const EVENT_ID = "0b8f3c52-6d1e-5a47-9c2b-3e4f5a6b7c8d";
const MAX_BYTES = 1024 * 1024;

const calendarChange = (extra = {}) => ({
  event_type: "calendar_events.updated",
  initiative_id: 12,
  resource: { type: "calendar_events", id: 77 },
  parents: [{ type: "calendars", id: 5 }],
  action: "updated",
  changed: ["start_at", "end_at"],
  ...extra,
});
const envelope = (extra = {}) => ({
  event_id: EVENT_ID,
  subscription_id: 7,
  community_ref: DELIVERY_COMMUNITY,
  actor_ref: "uref_3",
  actor_plugin: null,
  occurred_at: "2026-05-28T20:26:40+00:00",
  changes: [calendarChange()],
  ...extra,
});
const hmacOf = (secret, timestamp, body) =>
  `sha256=${createHmac("sha256", secret).update(`${timestamp}.`).update(body).digest("hex")}`;

/**
 * One case: `body` is the envelope, an exact string, or bytes; the headers are
 * Initiative's, signed over the body as sent, unless `headers` replaces them.
 */
function delivery(name, expect, options = {}) {
  const {
    body = envelope(),
    pad = 0,
    timestamp = String(NOW),
    secret = DELIVERY_SECRET,
    signedBody,
    signedTimestamp = timestamp,
    headers = {},
    now = NOW,
  } = options;
  const text = typeof body === "string" || Buffer.isBuffer(body) ? body : JSON.stringify(body);
  const bytes = Buffer.concat([Buffer.isBuffer(text) ? text : Buffer.from(text, "utf-8"), Buffer.alloc(pad, " ")]);
  const sent = {
    "X-Initiative-Event-ID": EVENT_ID,
    "X-Initiative-Timestamp": timestamp,
    "X-Initiative-Signature": hmacOf(secret, signedTimestamp, signedBody ?? bytes),
    ...headers,
  };
  for (const [key, value] of Object.entries(sent)) if (value === undefined) delete sent[key];
  const shown = pad > 0 ? { body: text.toString("utf-8"), pad } : Buffer.from(bytes.toString("utf-8"), "utf-8").equals(bytes) ? { body: bytes.toString("utf-8") } : { bodyBase64: bytes.toString("base64") };
  return { name, now, headers: sent, ...shown, expect };
}

const turnedAway = (reason, status) => ({ ok: false, reason, status });
/** What a delivery of `sent` verifies as, in the wire's terms. */
function verifiedAs(sent = envelope()) {
  return {
    ok: true,
    delivery: {
      event_id: sent.event_id,
      subscription_id: sent.subscription_id,
      community_ref: sent.community_ref,
      actor_ref: sent.actor_ref ?? null,
      actor_plugin: sent.actor_plugin ?? null,
      occurred_at: sent.occurred_at ?? null,
      changes: sent.changes.map((change) =>
        "resource" in change
          ? {
              kind: "resource",
              event_type: change.event_type,
              action: change.action,
              initiative_id: change.initiative_id ?? null,
              resource: change.resource,
              parents: change.parents ?? [],
              changed: change.changed ?? [],
              person_ref: change.person_ref ?? null,
            }
          : {
              kind: "plugin",
              event_type: change.event_type,
              initiative_id: change.initiative_id ?? null,
              plugin: change.plugin ?? null,
              payload: change.payload,
            },
      ),
    },
  };
}

const batch = envelope({
  actor_ref: null,
  actor_plugin: "acme.tracker",
  changes: [
    calendarChange({ event_type: "calendar_events.created", action: "created", changed: [] }),
    calendarChange({ event_type: "calendar_events.deleted", action: "deleted", resource: { type: "calendar_events", id: 78 }, changed: ["deleted_at"] }),
    { event_type: "tasks.updated", initiative_id: null, resource: { type: "tasks", id: 41 }, action: "updated", changed: ["assignee_ids"], person_ref: "uref_9" },
  ],
});
const pluginEvent = envelope({
  changes: [{ event_type: "acme.tracker.ticket_opened", initiative_id: 12, plugin: "acme.tracker", payload: { ticket: 4 } }],
});
const ownEvent = envelope({ changes: [{ event_type: "demo.link_opened", initiative_id: null, plugin: null, payload: { link: "lref_1" } }] });
const joined = envelope({
  changes: [{ event_type: "communities.updated", initiative_id: null, resource: { type: "communities", id: DELIVERY_COMMUNITY }, action: "updated", changed: ["members"] }],
});
const pretty = JSON.stringify(envelope(), null, 2);

const deliveries = {
  about:
    "Deliveries from a webhook subscription. A plug-in keeps a secret for each subscription, by the community (its own reference) and the subscription's id: `kept` lists them. For each case: read the delivery from `headers` and the body (`body` as UTF-8, followed by `pad` spaces when given, or `bodyBase64`) with the clock at `now`; then verify it with the secret kept for the community and subscription the read answers, or none. `expect` is acceptance with the delivery in the wire's terms, each change marked `resource` or `plugin`, or refusal with the reason of the first check that fails and the status to answer.",
  kept: [
    { communityRef: DELIVERY_COMMUNITY, subscriptionId: 7, secret: DELIVERY_SECRET },
    { communityRef: "gref_2", subscriptionId: 7, secret: "whsec_conformance_gref_2_7" },
  ],
  cases: [
    delivery("a change to a calendar event", verifiedAs()),
    delivery("a batch of changes", verifiedAs(batch), { body: batch }),
    delivery("a plug-in's event", verifiedAs(pluginEvent), { body: pluginEvent }),
    delivery("one of Initiative's own events, from no plug-in", verifiedAs(ownEvent), { body: ownEvent }),
    delivery("someone joined the community", verifiedAs(joined), { body: joined }),
    delivery("a change naming another community", turnedAway("changes", 400), {
      body: envelope({ changes: [{ ...joined.changes[0], resource: { type: "communities", id: "gref_2" } }] }),
    }),
    delivery("headers in another case", verifiedAs(), {
      headers: {
        "X-Initiative-Event-ID": undefined,
        "X-Initiative-Timestamp": undefined,
        "X-Initiative-Signature": undefined,
        "x-initiative-event-id": EVENT_ID,
        "X-INITIATIVE-TIMESTAMP": String(NOW),
        "x-Initiative-Signature": hmacOf(DELIVERY_SECRET, String(NOW), JSON.stringify(envelope())),
      },
    }),
    delivery("signed five minutes ago", verifiedAs(), { now: NOW + 300 }),
    delivery("signed five minutes ahead", verifiedAs(), { now: NOW - 300 }),
    delivery("signed a second more than five minutes ago", turnedAway("stale", 401), { now: NOW + 301 }),
    delivery("signed a second more than five minutes ahead", turnedAway("stale", 401), { now: NOW - 301 }),
    delivery("a timestamp in fractions of a second", turnedAway("headers", 400), { timestamp: `${NOW}.5` }),
    delivery("no timestamp", turnedAway("headers", 400), { headers: { "X-Initiative-Timestamp": undefined } }),
    delivery("no signature", turnedAway("headers", 400), { headers: { "X-Initiative-Signature": undefined } }),
    delivery("no event id", turnedAway("headers", 400), { headers: { "X-Initiative-Event-ID": undefined } }),
    delivery("a body of exactly 1 MiB", verifiedAs(), { pad: MAX_BYTES - Buffer.byteLength(JSON.stringify(envelope())) }),
    delivery("a body past 1 MiB", turnedAway("too-large", 413), { pad: MAX_BYTES + 1 - Buffer.byteLength(JSON.stringify(envelope())) }),
    delivery("not JSON", turnedAway("malformed", 400), { body: "event_id=1" }),
    delivery("a JSON array", turnedAway("malformed", 400), { body: "[]" }),
    delivery("not UTF-8", turnedAway("malformed", 400), { body: Buffer.from([0x7b, 0xff, 0x7d]) }),
    delivery("a byte-order mark", turnedAway("malformed", 400), { body: `﻿${JSON.stringify(envelope())}` }),
    delivery("NaN", turnedAway("malformed", 400), { body: JSON.stringify(envelope()).replace('"subscription_id":7', '"subscription_id":NaN') }),
    delivery("no community", turnedAway("malformed", 400), { body: envelope({ community_ref: undefined }) }),
    delivery("a subscription id written as text", turnedAway("malformed", 400), { body: envelope({ subscription_id: "7" }) }),
    delivery("subscription 0", turnedAway("malformed", 400), { body: envelope({ subscription_id: 0 }) }),
    delivery("an event id header for another batch", turnedAway("event-id", 400), {
      headers: { "X-Initiative-Event-ID": "9a7e1d40-0000-5000-8000-000000000000" },
    }),
    delivery("a subscription the plug-in keeps none of", turnedAway("subscription", 404), { body: envelope({ subscription_id: 8 }) }),
    delivery("another community's subscription of the same number", turnedAway("signature", 401), {
      body: envelope({ community_ref: "gref_2" }),
    }),
    delivery("signed with another secret", turnedAway("signature", 401), { secret: "whsec_conformance_other" }),
    delivery("a body changed after it was signed", turnedAway("signature", 401), {
      body: envelope({ changes: [calendarChange({ resource: { type: "calendar_events", id: 78 } })] }),
      signedBody: JSON.stringify(envelope()),
    }),
    delivery("the same envelope written out again", turnedAway("signature", 401), { body: pretty, signedBody: JSON.stringify(envelope()) }),
    delivery("signed for another timestamp", turnedAway("signature", 401), { signedTimestamp: String(NOW - 10) }),
    delivery("a signature without its prefix", turnedAway("signature", 401), {
      headers: { "X-Initiative-Signature": hmacOf(DELIVERY_SECRET, String(NOW), JSON.stringify(envelope())).slice("sha256=".length) },
    }),
    delivery("a signature in capitals", turnedAway("signature", 401), {
      headers: { "X-Initiative-Signature": `sha256=${hmacOf(DELIVERY_SECRET, String(NOW), JSON.stringify(envelope())).slice("sha256=".length).toUpperCase()}` },
    }),
    delivery("no changes", turnedAway("changes", 400), { body: envelope({ changes: [] }) }),
    delivery("a change with no event type", turnedAway("changes", 400), { body: envelope({ changes: [calendarChange({ event_type: undefined })] }) }),
    delivery("a row named by text", turnedAway("changes", 400), { body: envelope({ changes: [calendarChange({ resource: { type: "calendar_events", id: "77" } })] }) }),
    delivery("an initiative named by text", turnedAway("changes", 400), { body: envelope({ changes: [calendarChange({ initiative_id: "12" })] }) }),
    delivery("a changed column that is not a name", turnedAway("changes", 400), { body: envelope({ changes: [calendarChange({ changed: [1] })] }) }),
    delivery("a change with no action", turnedAway("changes", 400), { body: envelope({ changes: [calendarChange({ action: undefined })] }) }),
    delivery("a plug-in's event with no payload", turnedAway("changes", 400), {
      body: envelope({ changes: [{ event_type: "acme.tracker.ticket_opened", initiative_id: 12, plugin: "acme.tracker" }] }),
    }),
  ],
};

// ---------------------------------------------------------------------------

const files = {
  "tokens.json": tokens,
  "id-token.json": idTokens,
  "token-endpoint.json": tokenEndpoint,
  "assertion.json": assertion,
  "sign-in-response.json": signInResponse,
  "statements.json": statements,
  "cookies.json": cookies,
  "deliveries.json": deliveries,
};

let stale = 0;
for (const [name, value] of Object.entries(files)) {
  const text = `${JSON.stringify(value, null, 2)}\n`;
  const path = join(dir, name);
  if (check) {
    let current = "";
    try {
      current = readFileSync(path, "utf-8");
    } catch {}
    if (current !== text) {
      console.error(`conformance/${name} is stale: run node scripts/generate-conformance.mjs`);
      stale += 1;
    }
  } else {
    writeFileSync(path, text);
  }
}
process.exit(stale ? 1 : 0);
