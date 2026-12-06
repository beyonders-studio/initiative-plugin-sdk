/**
 * Verifying the tokens Initiative signs when it reaches the plug-in.
 *
 * Both kinds are EdDSA JWTs (RFC 8037) signed with the deployment's Ed25519
 * key and published in its JWKS at `/api/v1/plugin-platform/jwks.json`:
 *
 * - **Context token**, on every call to the plug-in (`Authorization: Bearer …`).
 *   Scope `endpoint` is a call to one endpoint, named by `endpoint_id`; scope
 *   `lifecycle` is a call to one hook, named by `hook`. When another plug-in made
 *   the call through Initiative it also carries `act` (that plug-in), `actor`,
 *   `member` and, when the caller was confined to one, `initiative_id`. When
 *   one of the plug-in's actions made the call, it carries `viewer` (the reader
 *   who ran it) and `subject` (the item it was run on).
 * - **Handoff token**, when a member opens one of the plug-in's pages. It names
 *   the member (`sub`), the page, and the initiative it was opened in. It is
 *   for one use.
 * - **ID token**, from Sign in with Initiative ({@link verifyIdToken}): the
 *   sign-in, and every community where the person may open the plug-in, each
 *   with its places and a handoff's claims for each.
 *
 * Each is checked the same way: `alg` = `EdDSA`, the `kid` against the
 * deployment's JWKS (only its OKP/Ed25519 keys are read), the signature,
 * `iss` = `initiative`, `aud` = `initiative-plugin:<public id>`, and `exp`/`iat`
 * against the clock with a small leeway. Any other algorithm is refused.
 *
 * A deployment configured without a key id publishes its key without a `kid`
 * and signs without one: such a token is checked against every published key.
 * Each refusal carries a {@link ContextTokenErrorCode}, the same one every
 * edition of the SDK gives for the same token (`conformance/tokens.json`).
 */

import { createPublicKey, verify, type KeyObject } from "node:crypto";

import { ACTOR_KINDS, ITEM_KINDS, type ActorKind, type ItemKind } from "./contract.js";
import type { ItemRef } from "./define.js";

/**
 * What a context token authorizes.
 *
 * `endpoint` covers every call to an endpoint your plug-in declares; the id says
 * which. `lifecycle` is Initiative calling one of your hooks about an
 * installation; `hook` says which.
 */
export type ContextScope = "endpoint" | "lifecycle";

/** Where the deployment publishes its verification keys. */
export const JWKS_PATH = "/api/v1/plugin-platform/jwks.json";

/** How long a fetched key set is reused before a refetch is considered. */
export const JWKS_CACHE_SECONDS = 300;

/**
 * The least time between two fetches of a key set that a miss, a signature
 * that did not verify, or a failed fetch may start.
 */
export const JWKS_REFETCH_SECONDS = 30;

/** How long one fetch of a key set may take. */
export const JWKS_TIMEOUT_MS = 10_000;

/** The clock skew a token's `exp` and `iat` are allowed, in seconds. */
export const TOKEN_LEEWAY_SECONDS = 30;

/** The `iss` every token from Initiative carries. */
export const INITIATIVE_ISSUER = "initiative";

/** `typ` on a call to an endpoint or a hook (RFC 8725 §3.11). */
export const CONTEXT_TOKEN_TYPE = "initiative-context+jwt";
/** `typ` on a page handoff. */
export const HANDOFF_TOKEN_TYPE = "initiative-handoff+jwt";
/** `typ` on an ID token from Sign in with Initiative. */
export const ID_TOKEN_TYPE = "JWT";

/**
 * Where a community stands, as Initiative states it. Anything but `active`
 * means the community is paused: hold back work you would do on its behalf.
 */
export const COMMUNITY_STATUSES = ["active", "read_only", "suspended", "on_hold", "deleted"] as const;
export type CommunityStatus = (typeof COMMUNITY_STATUSES)[number];

/** What every token from Initiative is sent in. */
export interface TokenEnvelope {
  jti: string;
  iss: string;
  aud: string;
  iat: number;
  exp: number;
}

/** Claims every token Initiative sends a plug-in's server carries. */
export interface InitiativeTokenClaims extends TokenEnvelope {
  /**
   * The community, by the reference your plug-in knows it by. Stable for your
   * plug-in in that community, across uninstall and reinstall, until the
   * community erases your data (the `erase` hook), so it is what your own
   * rows key on. The same holds for every member reference.
   */
  community_ref: string;
  /**
   * The installation within that community. It changes when the plug-in is
   * reinstalled, so never key anything on it.
   */
  plugin_install_id: number;
  /** Where the community stands now. */
  community_status: CommunityStatus;
}

export interface ContextClaims extends InitiativeTokenClaims {
  scope: ContextScope;
  /** Which endpoint this call is for. Present when the scope is `endpoint`. */
  endpoint_id?: string;
  /** Which hook this call is for. Present when the scope is `lifecycle`. */
  hook?: string;
  /**
   * Connection id → the opaque handle you ask Initiative for an access token
   * with. Present only where the call depends on a connection. On a call from
   * another plug-in it holds only what the actor may use: the member's own
   * connections for a `member` call, the community's for an `installation`
   * one.
   */
  connection_refs?: Record<string, string>;
  /**
   * Present when another plug-in made this call through Initiative: that plug-in's
   * public id, as `act.sub` (RFC 8693 §4.1). Absent when Initiative itself
   * called, for a widget.
   */
  act?: { sub: string };
  /**
   * On a call from another plug-in: whose behalf it is on. `installation` is the
   * community; `member` is the member named in {@link ContextClaims.member}.
   */
  actor?: ActorKind;
  /**
   * On a `member` call: the member, by the reference your installation knows
   * them by. The calling plug-in never sees it.
   */
  member?: string;
  /**
   * On a call from another plug-in whose token is confined to one initiative: that
   * initiative. Your plug-in is placed there too.
   */
  initiative_id?: number;
  /**
   * On a call one of your actions made: the reader who ran it, by the
   * reference your installation knows them by.
   */
  viewer?: string;
  /** On a call one of your actions made: the item it was run on. */
  subject?: ItemRef;
}

export interface HandoffClaims extends InitiativeTokenClaims {
  /** The member, by their reference for your installation. */
  sub: string;
  /** Which of your pages was opened. */
  surface_id: string;
  /** The initiative it was opened in. Absent when opened for the whole community. */
  initiative_id?: number;
  /** Whether the member administers the community. */
  community_admin?: boolean;
  /** With `initiative_id`: whether the member's role there manages it with full access, as a moderator's does. */
  initiative_moderator?: boolean;
  /** The ids of your permissions the member holds where the page was opened, `use` among them. */
  permissions?: string[];
}

/**
 * A place in a community where the person may open the plug-in: the community
 * as a whole, or one initiative in it.
 */
export interface SignInPlace {
  /** The initiative. Absent for the whole community. */
  initiative_id?: number;
  initiative_name?: string;
  /** With `initiative_id`: whether the member's role there manages it with full access, as a moderator's does. */
  initiative_moderator?: boolean;
  /** The ids of your permissions the member holds there, `use` among them. */
  permissions: string[];
}

/**
 * A community where the person may open the plug-in. Without `places`, and
 * with one of them, it is what a handoff for that place carries.
 */
export interface SignInCommunity {
  /** The person, by the community's own reference for them. */
  sub: string;
  community_ref: string;
  community_name: string;
  community_status: CommunityStatus;
  /** The installation. It changes when the plug-in is reinstalled, so never key anything on it. */
  plugin_install_id: number;
  /** The page they land in. */
  surface_id: string;
  community_admin: boolean;
  /** Never empty. */
  places: SignInPlace[];
}

/**
 * An ID token from Sign in with Initiative, from an issuer that is the
 * deployment's own address: the sign-in, and every community where the person
 * may open the plug-in. Nothing names the person across communities.
 */
export interface IdTokenClaims extends TokenEnvelope {
  /** The sign-in: fresh for each sign-in, the same on each of its renewals. */
  sub: string;
  /** The `nonce` the sign-in was started with. Absent on a renewal. */
  nonce?: string;
  /** When the member signed in to Initiative, in seconds since the epoch. */
  auth_time?: number;
  /** Never empty. */
  communities: SignInCommunity[];
}

/**
 * Why a token was refused, checked in this order, so a token that fails more
 * than one check is refused for the first:
 *
 * | Code | |
 * |---|---|
 * | `malformed` | not three base64url parts of JSON |
 * | `type` | the header's `typ` is another kind's |
 * | `algorithm` | not `EdDSA` |
 * | `keys_unavailable` | the key set could not be fetched, and none is held |
 * | `key` | no published key has the token's `kid` |
 * | `signature` | no published key verifies it |
 * | `audience` | another plug-in's |
 * | `issuer` | not Initiative's |
 * | `expired` | past `exp`, beyond the leeway |
 * | `not_yet_valid` | `iat` ahead of the clock, beyond the leeway |
 * | `claims` | a claim is missing, unknown or in a shape Initiative never sends |
 * | `replayed` | its `jti` was already spent ({@link SPENT_TOKEN_MARGIN_SECONDS}) |
 */
export type ContextTokenErrorCode =
  | "malformed"
  | "type"
  | "algorithm"
  | "keys_unavailable"
  | "key"
  | "signature"
  | "audience"
  | "issuer"
  | "expired"
  | "not_yet_valid"
  | "claims"
  | "replayed";

export class ContextTokenError extends Error {
  constructor(
    message: string,
    readonly code: ContextTokenErrorCode = "claims"
  ) {
    super(message);
    this.name = "ContextTokenError";
  }
}

/**
 * How long past its `exp` a spent token's `jti` is kept, in seconds: longer
 * than the leeway it is still accepted for, with room for clocks that disagree.
 */
export const SPENT_TOKEN_MARGIN_SECONDS = 300;

/** Until when, in seconds since the epoch, a token's `jti` is kept once spent. */
export function spentUntil(claims: Pick<InitiativeTokenClaims, "exp">): number {
  return claims.exp + TOKEN_LEEWAY_SECONDS + SPENT_TOKEN_MARGIN_SECONDS;
}

/** The audience a token for `publicId` names. */
export function audienceFor(publicId: string): string {
  return `initiative-plugin:${publicId}`;
}

interface Jwk {
  kty: string;
  crv?: string;
  kid?: string;
  x?: string;
}

interface PublishedKey {
  /** Null when the deployment publishes its key without one. */
  kid: string | null;
  key: KeyObject;
}

interface CacheEntry {
  /** The last set fetched, or null while none has been. */
  keys: PublishedKey[] | null;
  /** When `keys` was fetched. */
  fetchedAt: number;
  /** When a fetch was last started, whether or not it succeeded. */
  attemptedAt: number;
  inflight: Promise<PublishedKey[]> | null;
}

/**
 * Fetches and caches a deployment's published verification keys.
 *
 * A set is reused for {@link JWKS_CACHE_SECONDS}. A `kid` it lacks, or a
 * signature none of its keys verifies, fetches it again, so a rotation
 * resolves without a restart, but never sooner than
 * {@link JWKS_REFETCH_SECONDS} after the last fetch: a stream of tokens naming
 * keys that do not exist cannot keep the cache busy, nor keep the real key
 * out. A fetch that fails keeps the set already held and is not tried again
 * inside that window either. Callers asking at once share one fetch.
 */
export class JwksCache {
  private readonly cache = new Map<string, CacheEntry>();

  constructor(
    private readonly options: {
      /** Injectable for tests and for a runtime with its own fetch. */
      fetchImpl?: typeof fetch;
      /** Milliseconds since the epoch. */
      now?: () => number;
      cacheSeconds?: number;
      /** Which document to read. Defaults to {@link JWKS_PATH}. */
      path?: string;
      /** How long one fetch may take. Default {@link JWKS_TIMEOUT_MS}. */
      timeoutMs?: number;
    } = {}
  ) {}

  /** The key for `kid`, fetching the set if it is unknown or stale. */
  async keyFor(baseUrl: string, kid: string): Promise<KeyObject> {
    const [key] = await this.keysFor(baseUrl, kid);
    return key!;
  }

  /**
   * The keys a token naming `kid` may be signed with: the one published under
   * it, or, for a token naming none, every key published. Never empty.
   */
  async keysFor(baseUrl: string, kid: string | undefined): Promise<KeyObject[]> {
    const document = this.document(baseUrl);
    const entry = this.cache.get(document);
    const now = this.now();
    const ttl = (this.options.cacheSeconds ?? JWKS_CACHE_SECONDS) * 1000;
    if (entry?.keys && now - entry.fetchedAt < ttl) {
      const held = select(entry.keys, kid);
      if (held.length) return held;
    }
    const keys = await this.fetchSoon(document);
    const found = select(keys ?? [], kid);
    if (found.length) return found;
    if (keys === null) throw new ContextTokenError(`${document} could not be fetched`, "keys_unavailable");
    throw new ContextTokenError(
      keys.length === 0
        ? `${document} published no keys`
        : `no verification key published for kid ${kid ?? "(none)"}`,
      "key"
    );
  }

  /**
   * Fetch the set again if the last fetch was at least
   * {@link JWKS_REFETCH_SECONDS} ago, answering whether a newer set is held:
   * for a signature the held keys did not verify.
   */
  async refresh(baseUrl: string): Promise<boolean> {
    const document = this.document(baseUrl);
    const before = this.cache.get(document)?.fetchedAt;
    await this.fetchSoon(document);
    return this.cache.get(document)?.fetchedAt !== before;
  }

  private document(baseUrl: string): string {
    return new URL(this.options.path ?? JWKS_PATH, baseUrl).toString();
  }

  private now(): number {
    return this.options.now?.() ?? Date.now();
  }

  /** The set held after a fetch, unless one was started too recently; null while none is held. */
  private async fetchSoon(document: string): Promise<PublishedKey[] | null> {
    let entry = this.cache.get(document);
    if (entry?.inflight) return entry.inflight.catch(() => entry!.keys);
    const now = this.now();
    if (entry && now - entry.attemptedAt < JWKS_REFETCH_SECONDS * 1000) return entry.keys;
    entry ??= { keys: null, fetchedAt: 0, attemptedAt: now, inflight: null };
    entry.attemptedAt = now;
    this.cache.set(document, entry);
    const held = entry;
    held.inflight = this.load(document);
    try {
      held.keys = await held.inflight;
      held.fetchedAt = now;
    } catch {
      // Keep what is held: the deployment's key rarely changes, and refusing
      // every call while its key set is briefly unreachable helps nobody.
    } finally {
      held.inflight = null;
    }
    return held.keys;
  }

  private async load(document: string): Promise<PublishedKey[]> {
    const doFetch = this.options.fetchImpl ?? fetch;
    const response = await doFetch(document, {
      // Keys are read only from the deployment's own address.
      redirect: "error",
      signal: AbortSignal.timeout(this.options.timeoutMs ?? JWKS_TIMEOUT_MS),
    });
    if (response.status === 404) return [];
    if (!response.ok) {
      throw new ContextTokenError(`jwks fetch failed with ${response.status}`, "keys_unavailable");
    }
    const parsed = (await response.json()) as { keys?: Jwk[] };
    const keys: PublishedKey[] = [];
    for (const jwk of parsed.keys ?? []) {
      if (jwk.kty !== "OKP" || jwk.crv !== "Ed25519" || !jwk.x) continue;
      const { kty, crv, x } = jwk;
      keys.push({ kid: jwk.kid || null, key: createPublicKey({ key: { kty, crv, x } as never, format: "jwk" }) });
    }
    return keys;
  }
}

/** The keys published under `kid`, or every key for a token that names none. */
function select(keys: PublishedKey[], kid: string | undefined): KeyObject[] {
  return keys.filter((published) => kid === undefined || published.kid === kid).map((published) => published.key);
}

export interface VerifyOptions {
  /** Your plug-in's public id. The audience must name it. */
  publicId: string;
  /** The deployment, for key lookup: its origin or its API base. */
  baseUrl: string;
  jwks: JwksCache;
  /** Defaults to {@link INITIATIVE_ISSUER}. */
  issuer?: string;
  /** Milliseconds since the epoch. */
  now?: () => number;
  /** Tolerance for clock skew, in seconds. Default {@link TOKEN_LEEWAY_SECONDS}. */
  leewaySeconds?: number;
}

/** Verify a context token and return its claims. */
export async function verifyContextToken(
  token: string,
  options: VerifyOptions
): Promise<ContextClaims> {
  const claims = (await verifyInitiativeToken(token, options, CONTEXT_TOKEN_TYPE)) as ContextClaims;
  if (claims.scope !== "endpoint" && claims.scope !== "lifecycle") {
    throw new ContextTokenError(`not a context token (scope ${String(claims.scope)})`, "claims");
  }
  checkCaller(claims);
  return claims;
}

/**
 * The claims naming who a call is for, checked for shape: an `act` names the
 * caller, an `actor` is one of the two kinds, a `member` call names its
 * member, and an action's call names both its viewer and its item.
 */
function checkCaller(claims: ContextClaims): void {
  if (claims.act !== undefined) {
    const act = claims.act as unknown;
    if (
      typeof act !== "object" ||
      act === null ||
      typeof (act as { sub?: unknown }).sub !== "string" ||
      !(act as { sub: string }).sub
    ) {
      throw new ContextTokenError("act names no calling plug-in");
    }
  }
  if (claims.act === undefined && (claims.actor !== undefined || claims.member !== undefined)) {
    throw new ContextTokenError("an actor without a calling plug-in");
  }
  if (claims.act !== undefined && claims.actor === undefined) {
    throw new ContextTokenError("a call from another plug-in names no actor");
  }
  if (claims.actor !== undefined && !ACTOR_KINDS.includes(claims.actor)) {
    throw new ContextTokenError(`unknown actor ${String(claims.actor)}`);
  }
  if (claims.actor === "member" && (typeof claims.member !== "string" || !claims.member)) {
    throw new ContextTokenError("a member call names no member");
  }
  if (
    claims.initiative_id !== undefined &&
    (!Number.isInteger(claims.initiative_id) || claims.initiative_id <= 0)
  ) {
    throw new ContextTokenError("initiative_id is not an initiative");
  }
  if ((claims.viewer === undefined) !== (claims.subject === undefined)) {
    throw new ContextTokenError("an action call names both its viewer and its item");
  }
  if (claims.act !== undefined && claims.viewer !== undefined) {
    throw new ContextTokenError("an action call is Initiative's own, not another plug-in's");
  }
  if (claims.viewer !== undefined && (typeof claims.viewer !== "string" || !claims.viewer)) {
    throw new ContextTokenError("viewer names no member");
  }
  if (claims.subject !== undefined) {
    const subject = claims.subject as unknown as Record<string, unknown> | null;
    if (
      typeof subject !== "object" ||
      subject === null ||
      !ITEM_KINDS.includes(subject.type as ItemKind) ||
      !Number.isInteger(subject.id) ||
      (subject.id as number) <= 0
    ) {
      throw new ContextTokenError("subject is not an item");
    }
  }
}

/**
 * Verify a handoff token and return its claims.
 *
 * Single use is yours to enforce: record `jti` until {@link spentUntil} and
 * refuse a token whose `jti` you have already seen. The plug-in's server does
 * this for you.
 */
export async function verifyHandoffToken(
  token: string,
  options: VerifyOptions
): Promise<HandoffClaims> {
  const claims = (await verifyInitiativeToken(token, options, HANDOFF_TOKEN_TYPE)) as HandoffClaims;
  checkMemberAndPage(claims, "handoff token");
  checkInitiative(claims);
  return claims;
}

/** A handoff, or an ID token's community, names the member and the page. */
function checkMemberAndPage(claims: Pick<HandoffClaims, "sub" | "surface_id">, kind: string): void {
  if (typeof claims.sub !== "string" || !claims.sub) {
    throw new ContextTokenError(`${kind} names no member`);
  }
  if (typeof claims.surface_id !== "string" || !claims.surface_id) {
    throw new ContextTokenError(`${kind} names no page`);
  }
}

/** An initiative a handoff or an ID token's place names is one, or the page opens for the whole community. */
function checkInitiative(claims: { initiative_id?: number }): void {
  if (claims.initiative_id !== undefined && (!Number.isInteger(claims.initiative_id) || claims.initiative_id <= 0)) {
    throw new ContextTokenError("initiative_id is not an initiative");
  }
}

/**
 * Verify an ID token from Sign in with Initiative and return its claims.
 *
 * `issuer` is the deployment's own address (the authorize request's), never
 * `initiative`, and the audience is the plug-in's public id, its `client_id`,
 * not `initiative-plugin:<public id>`: a handoff is not an ID token, nor an ID
 * token a handoff. When `nonce` is given the token must carry it. Each
 * community, with each of its places, is checked as a handoff for that place
 * is (`conformance/id-token.json`).
 */
export async function verifyIdToken(
  token: string,
  options: VerifyOptions & { issuer: string; nonce?: string }
): Promise<IdTokenClaims> {
  // OpenID Connect Core §2: the audience is the client_id, the bare public id.
  const claims = (await verifyEnvelope(token, options, ID_TOKEN_TYPE, options.publicId)) as IdTokenClaims;
  if (typeof claims.sub !== "string" || !claims.sub) {
    throw new ContextTokenError("ID token names no sign-in");
  }
  if (!Array.isArray(claims.communities) || claims.communities.length === 0) {
    throw new ContextTokenError("ID token names no community");
  }
  for (const community of claims.communities as unknown[]) {
    if (!isObject(community)) throw new ContextTokenError("a community in the ID token is not one");
    const entry = community as unknown as SignInCommunity;
    if (typeof entry.community_name !== "string" || !entry.community_name) {
      throw new ContextTokenError("a community in the ID token has no name");
    }
    if (!Array.isArray(entry.places) || entry.places.length === 0) {
      throw new ContextTokenError("a community in the ID token names no place");
    }
    checkCommunity(entry);
    checkMemberAndPage(entry, "ID token");
    for (const place of entry.places as unknown[]) {
      if (!isObject(place)) throw new ContextTokenError("a place in the ID token is not one");
      if ("initiative_moderator" in place && !("initiative_id" in place)) {
        throw new ContextTokenError("a place for the whole community names an initiative's moderator");
      }
      checkInitiative(place);
    }
  }
  if (options.nonce !== undefined && claims.nonce !== options.nonce) {
    throw new ContextTokenError("ID token does not carry this sign-in's nonce");
  }
  return claims;
}

/**
 * Verify the token on a call to one of your hooks, and return its claims.
 *
 * Refuses anything but a `lifecycle` token, and, when `hook` is given, one
 * minted for another hook: a token for `revoke` cannot be spent on
 * `after_connect`.
 */
export async function verifyLifecycleToken(
  token: string,
  options: VerifyOptions & { hook?: string }
): Promise<ContextClaims> {
  const claims = await verifyContextToken(token, options);
  if (claims.scope !== "lifecycle") {
    throw new ContextTokenError(`not a lifecycle token (scope ${String(claims.scope)})`);
  }
  if (options.hook !== undefined && claims.hook !== options.hook) {
    throw new ContextTokenError(
      `token is for hook ${String(claims.hook)}, not ${options.hook}`
    );
  }
  if (claims.act !== undefined || claims.viewer !== undefined) {
    throw new ContextTokenError("a hook is Initiative's own call, not another plug-in's or an action's");
  }
  return claims;
}

/** A context token's or a handoff's envelope, and the community it is for. */
async function verifyInitiativeToken(
  token: string,
  options: VerifyOptions,
  typ: string
): Promise<InitiativeTokenClaims> {
  const claims = (await verifyEnvelope(token, options, typ, audienceFor(options.publicId))) as InitiativeTokenClaims;
  checkCommunity(claims);
  return claims;
}

/** The community a token, or an ID token's entry, names, and where it stands. */
function checkCommunity(claims: Pick<InitiativeTokenClaims, "community_ref" | "plugin_install_id" | "community_status">): void {
  if (typeof claims.community_ref !== "string" || !claims.community_ref) {
    throw new ContextTokenError("token names no community", "claims");
  }
  if (claims.plugin_install_id !== undefined && !Number.isInteger(claims.plugin_install_id)) {
    throw new ContextTokenError("plugin_install_id is not an install", "claims");
  }
  if (!COMMUNITY_STATUSES.includes(claims.community_status)) {
    throw new ContextTokenError(`unknown community status ${String(claims.community_status)}`, "claims");
  }
}

/** Type, signature, issuer, audience and time: everything the kinds share. */
async function verifyEnvelope(
  token: string,
  options: VerifyOptions,
  typ: string,
  audience: string
): Promise<TokenEnvelope> {
  const parts = token.split(".");
  if (parts.length !== 3) {
    throw new ContextTokenError("not a JWT", "malformed");
  }
  const [rawHeader, rawPayload, rawSignature] = parts as [string, string, string];

  const header = decodeJson(rawHeader) as { alg?: unknown; kid?: unknown; typ?: unknown };
  const claims = decodeJson(rawPayload) as TokenEnvelope;
  if (!isObject(header) || !isObject(claims)) {
    throw new ContextTokenError("not a JWT", "malformed");
  }
  if (header.typ !== typ) {
    throw new ContextTokenError(`token is typed ${String(header.typ)}, not ${typ}`, "type");
  }
  if (header.alg !== "EdDSA") {
    throw new ContextTokenError(`unexpected algorithm ${String(header.alg)}`, "algorithm");
  }
  if (header.kid !== undefined && (typeof header.kid !== "string" || !header.kid)) {
    throw new ContextTokenError("token names no key", "malformed");
  }

  const kid = header.kid as string | undefined;
  const input = Buffer.from(`${rawHeader}.${rawPayload}`);
  const signature = Buffer.from(rawSignature, "base64url");
  const verifies = (keys: KeyObject[]) => keys.some((key) => verify(null, input, key, signature));
  if (!verifies(await options.jwks.keysFor(options.baseUrl, kid))) {
    // A deployment that rotated its key without a key id signs with a key the
    // held set lacks: look once more, no sooner than a refetch is allowed.
    const fetched = await options.jwks.refresh(options.baseUrl);
    if (!fetched || !verifies(await options.jwks.keysFor(options.baseUrl, kid))) {
      throw new ContextTokenError("signature did not verify", "signature");
    }
  }

  if (claims.aud !== audience) {
    throw new ContextTokenError(`token is for ${String(claims.aud)}, not ${audience}`, "audience");
  }
  const issuer = options.issuer ?? INITIATIVE_ISSUER;
  if (claims.iss !== issuer) {
    throw new ContextTokenError(`token is from ${String(claims.iss)}, not ${issuer}`, "issuer");
  }

  const seconds = Math.floor((options.now?.() ?? Date.now()) / 1000);
  const leeway = options.leewaySeconds ?? TOKEN_LEEWAY_SECONDS;
  if (!Number.isInteger(claims.exp)) {
    throw new ContextTokenError("token carries no exp", "claims");
  }
  if (claims.exp + leeway < seconds) {
    throw new ContextTokenError("token has expired", "expired");
  }
  if (claims.iat !== undefined && !Number.isInteger(claims.iat)) {
    throw new ContextTokenError("iat is not a time", "claims");
  }
  if (claims.iat !== undefined && claims.iat - leeway > seconds) {
    throw new ContextTokenError("token is not valid yet", "not_yet_valid");
  }
  if (typeof claims.jti !== "string" || !claims.jti) {
    throw new ContextTokenError("token carries no jti", "claims");
  }
  return claims;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function decodeJson(segment: string): unknown {
  try {
    return JSON.parse(Buffer.from(segment, "base64url").toString("utf-8"));
  } catch {
    throw new ContextTokenError("not a JWT", "malformed");
  }
}
