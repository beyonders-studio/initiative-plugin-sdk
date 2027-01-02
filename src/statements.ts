/**
 * Entitlement statements: what billing says a community holds of the plug-in,
 * signed by billing and checked here.
 *
 * Billing signs each statement with its own Ed25519 key, a compact JWS with
 * header `{alg: "EdDSA", typ: "initiative-entitlement+jwt", kid}` and claims
 * `{iss: "initiative-billing", listing_uid, community_ref, sub, version,
 * values, iat}`. `community_ref` is billing's own reference for the community;
 * `sub` is the plug-in's, the `community_ref` its own tokens carry there.
 * Initiative stores it and hands it on verbatim, on the `entitlement`
 * hook and on `client.entitlement()`; it never signs one. The public half of
 * billing's key reaches the plug-in from the deployment, as the runtime fact
 * `entitlement_issuer_key` in {@link ENTITLEMENT_ISSUER_KEY_ENV}, so Initiative
 * can withhold a statement but never mint one.
 *
 * A statement is checked in this order, and refused at the first failure:
 *
 * 1. a key is configured and every key is Ed25519 (otherwise every statement
 *    is refused, and why is logged once);
 * 2. the header's `alg` is `EdDSA` and its `typ` is
 *    `initiative-entitlement+jwt`, exactly: the header never picks the algorithm;
 * 3. the Ed25519 signature over the JWS signing input, by any of the keys:
 *    there are two while billing changes its key;
 * 4. `iss` is `initiative-billing` and `listing_uid` is the plug-in's own uid;
 * 5. `sub` is the community the statement is checked for: the hook's or the
 *    call's `community_ref`;
 * 6. `version` is a whole number of one or more and `values` an object.
 *
 * Only then are `version` and `values` handed on, taken from the verified
 * claims and nothing else, with `active` and `reason` read from the values:
 * `active` is false only when `values.active` is, and `reason` is
 * `values.reason` when it is a string.
 *
 * Billing learns the plug-in's reference for a community from Initiative the
 * first time it signs for it, and keeps it: a statement signed for one
 * community is refused in another's.
 */

import { createPublicKey, verify, type KeyObject } from "node:crypto";

import { pemText } from "./keys.js";

/** The environment variable the deployment fills with billing's statement key (SPKI PEM). */
export const ENTITLEMENT_ISSUER_KEY_ENV = "INITIATIVE_ENTITLEMENT_ISSUER_KEY_PEM";
/** The runtime fact that names billing's statement key. */
export const ENTITLEMENT_ISSUER_KEY_FACT = "entitlement_issuer_key";
/** Who signs every statement. */
export const ENTITLEMENT_ISSUER = "initiative-billing";
/** A statement's JOSE `typ`. */
export const ENTITLEMENT_STATEMENT_TYPE = "initiative-entitlement+jwt";

/** Why a statement was refused. */
export type EntitlementRefusal =
  /** No issuer key is configured: the deployment runs no billing. */
  | "no-key"
  /** What is configured is not one or more Ed25519 public keys. */
  | "bad-key"
  /** Not a compact JWS with a JSON header. */
  | "malformed"
  | "alg"
  | "typ"
  | "signature"
  | "iss"
  /** For another plug-in's listing. */
  | "listing"
  /** For another community, or naming none (`sub`). */
  | "community"
  /** `version` or `values` missing or of the wrong type. */
  | "claims";

const REASONS: Record<EntitlementRefusal, string> = {
  "no-key": `no entitlement issuer key is configured (${ENTITLEMENT_ISSUER_KEY_ENV})`,
  "bad-key": `the entitlement issuer key (${ENTITLEMENT_ISSUER_KEY_ENV}) is not an Ed25519 public key`,
  malformed: "the statement is not a compact JWS",
  alg: "the statement is not signed EdDSA",
  typ: `the statement's typ is not ${ENTITLEMENT_STATEMENT_TYPE}`,
  signature: "the statement's signature does not verify under an issuer key",
  iss: `the statement is not issued by ${ENTITLEMENT_ISSUER}`,
  listing: "the statement is for another plug-in",
  community: "the statement is for another community",
  claims: "the statement's version or values are not well formed",
};

/** A refused statement: `reason` names the first check that failed, `message` says it in words. */
export class EntitlementStatementError extends Error {
  constructor(readonly reason: EntitlementRefusal) {
    super(REASONS[reason]);
    this.name = "EntitlementStatementError";
  }
}

/** A statement that verified: what the plug-in is handed. */
export interface VerifiedEntitlement {
  /** The community it is for: the plug-in's own reference (`sub`). */
  communityRef: string;
  version: number;
  values: Record<string, unknown>;
  /** False when billing says the community holds nothing of the plug-in now. */
  active: boolean;
  /** Why, when billing says: a code of its own. */
  reason: string | null;
}

export interface EntitlementStatementsOptions {
  /** The plug-in's own listing uid; a statement for any other is refused. */
  listingUid: string;
  /**
   * Billing's statement keys, SPKI PEMs one after another (a PEM with literal
   * `\n` or base64 of the PEM also do). Default:
   * {@link ENTITLEMENT_ISSUER_KEY_ENV}. Absent, every statement is refused.
   */
  issuerKeyPem?: string | null;
  /** Where the one warning about a missing or unusable key goes. Default: `console.warn`. */
  warn?: (message: string) => void;
}

/**
 * Checks billing's entitlement statements for one plug-in. The server makes one
 * for its hook and its client; give one to an `Initiative` made by hand to read
 * `client.entitlement()`.
 */
export class EntitlementStatements {
  private readonly keys: KeyObject[] | EntitlementRefusal;
  private readonly listingUid: string;
  private readonly warn: (message: string) => void;
  private warned = false;

  constructor(options: EntitlementStatementsOptions) {
    if (!options.listingUid) throw new TypeError("listingUid is the plug-in's own listing uid");
    this.listingUid = options.listingUid;
    this.warn = options.warn ?? ((message) => console.warn(message));
    const pem = options.issuerKeyPem === undefined ? process.env[ENTITLEMENT_ISSUER_KEY_ENV] : options.issuerKeyPem;
    this.keys = issuerKeys(pem);
  }

  /**
   * The statement's `version` and `values`, once it verifies, for
   * `communityRef`: the community the hook's or the call's token names, which
   * the statement's `sub` must be. Throws {@link EntitlementStatementError}
   * when it is refused.
   */
  verify(statement: unknown, communityRef: string): VerifiedEntitlement {
    if (typeof this.keys === "string") {
      if (!this.warned) {
        this.warned = true;
        this.warn(`entitlement statements are all refused: ${REASONS[this.keys]}`);
      }
      throw new EntitlementStatementError(this.keys);
    }
    const parts = typeof statement === "string" ? statement.split(".") : [];
    // The signature may be empty here, as an unsigned (`alg: none`) token's is: the alg check refuses it by name.
    if (parts.length !== 3 || !/^[A-Za-z0-9_-]+$/.test(parts[0]) || !/^[A-Za-z0-9_-]+$/.test(parts[1]) || !/^[A-Za-z0-9_-]*$/.test(parts[2])) {
      throw new EntitlementStatementError("malformed");
    }
    const header = jsonOf(parts[0]);
    if (!isRecord(header)) throw new EntitlementStatementError("malformed");
    if (header.alg !== "EdDSA") throw new EntitlementStatementError("alg");
    if (header.typ !== ENTITLEMENT_STATEMENT_TYPE) throw new EntitlementStatementError("typ");
    const input = Buffer.from(`${parts[0]}.${parts[1]}`);
    const signature = Buffer.from(parts[2], "base64url");
    if (!this.keys.some((key) => verify(null, input, key, signature))) {
      throw new EntitlementStatementError("signature");
    }
    const claims = jsonOf(parts[1]);
    if (!isRecord(claims)) throw new EntitlementStatementError("claims");
    if (claims.iss !== ENTITLEMENT_ISSUER) throw new EntitlementStatementError("iss");
    if (claims.listing_uid !== this.listingUid) throw new EntitlementStatementError("listing");
    if (typeof claims.sub !== "string" || !communityRef || claims.sub !== communityRef) {
      throw new EntitlementStatementError("community");
    }
    const { version, values } = claims;
    if (typeof version !== "number" || !Number.isSafeInteger(version) || version < 1 || !isRecord(values)) {
      throw new EntitlementStatementError("claims");
    }
    return {
      communityRef: claims.sub,
      version,
      values,
      active: values.active !== false,
      reason: typeof values.reason === "string" ? values.reason : null,
    };
  }
}

/** Every key configured. One that cannot be read refuses them all: skipped, nobody would know until billing signed with it. */
function issuerKeys(pem: string | null | undefined): KeyObject[] | EntitlementRefusal {
  if (!pem) return "no-key";
  try {
    const [, ...blocks] = pemText(pem).split("-----BEGIN ");
    const keys = blocks.map((block) => createPublicKey(`-----BEGIN ${block}`));
    return keys.length && keys.every((key) => key.asymmetricKeyType === "ed25519") ? keys : "bad-key";
  } catch {
    return "bad-key";
  }
}

function jsonOf(part: string): unknown {
  try {
    return JSON.parse(Buffer.from(part, "base64url").toString("utf-8"));
  } catch {
    return undefined;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
