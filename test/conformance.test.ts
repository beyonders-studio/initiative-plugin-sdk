/**
 * The conformance vectors in `conformance/`, answered by this edition. Every
 * edition of the SDK runs the same files and must give the same answers.
 */

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import {
  ConsentRequiredError,
  Initiative,
  InitiativeAuthError,
  InitiativeUnavailableError,
  SignInError,
} from "../src/client.js";
import { DeliveryError, readDelivery, type Delivery } from "../src/deliveries.js";
import { generatePluginKeys, loadPrivateKey } from "../src/keys.js";
import { MemorySpentTokens } from "../src/server.js";
import { EntitlementStatementError, EntitlementStatements } from "../src/statements.js";
import {
  ContextTokenError,
  JwksCache,
  spentUntil,
  verifyContextToken,
  verifyHandoffToken,
  verifyIdToken,
  verifyLifecycleToken,
  type IdTokenClaims,
  type InitiativeTokenClaims,
} from "../src/tokens.js";

const here = dirname(fileURLToPath(import.meta.url));
const vectors = (name: string) => JSON.parse(readFileSync(join(here, "..", "conformance", name), "utf-8"));
const BASE = "https://initiative.example.com/api/v1";
const pluginKey = generatePluginKeys({ kid: "plugin-1" });

type Expectation = { ok: true } | { ok: false; code: string };

describe("conformance: tokens", () => {
  const file = vectors("tokens.json");

  const verifier = (jwks: string, now: () => number) => {
    const fetchImpl = (async () => Response.json(file.jwks[jwks])) as typeof fetch;
    const options = { publicId: file.publicId, baseUrl: BASE, jwks: new JwksCache({ fetchImpl, now }), now };
    return (verify: string, token: string): Promise<InitiativeTokenClaims> => {
      if (verify === "context") return verifyContextToken(token, options);
      if (verify === "lifecycle") return verifyLifecycleToken(token, { ...options, hook: file.hook });
      if (verify === "handoff") return verifyHandoffToken(token, options);
      throw new Error(`unknown verify ${verify}`);
    };
  };

  const outcome = async (run: () => Promise<unknown>): Promise<Expectation> => {
    try {
      await run();
      return { ok: true };
    } catch (error) {
      if (error instanceof ContextTokenError) return { ok: false, code: error.code };
      throw error;
    }
  };

  for (const vector of file.cases) {
    it(vector.name, async () => {
      const verify = verifier(vector.jwks, () => file.now * 1000);
      expect(await outcome(() => verify(vector.verify, vector.token))).toEqual(vector.expect);
    });
  }

  for (const replay of file.replays) {
    it(`replay: ${replay.name}`, async () => {
      let seconds = 0;
      const now = () => seconds * 1000;
      const verify = verifier(replay.jwks, now);
      const spent = new MemorySpentTokens(now);
      for (const presented of replay.presented) {
        seconds = presented.now;
        const answer = await outcome(async () => {
          const claims = await verify(replay.verify, replay.token);
          if (!(await spent.spend(claims.jti, spentUntil(claims)))) {
            throw new ContextTokenError("this token was already used", "replayed");
          }
        });
        expect(answer).toEqual(presented.expect);
      }
    });
  }
});

describe("conformance: the ID token", () => {
  const file = vectors("id-token.json");
  const now = () => file.now * 1000;
  const fetchImpl = (async () => Response.json(file.jwks)) as typeof fetch;

  // What the token says, as the vectors write it.
  const said = (claims: IdTokenClaims) => ({
    sign_in: claims.sub,
    nonce: claims.nonce ?? null,
    auth_time: claims.auth_time ?? null,
    communities: claims.communities.map((community) => ({
      member: community.sub,
      community_ref: community.community_ref,
      community_name: community.community_name,
      community_status: community.community_status,
      plugin_install_id: community.plugin_install_id ?? null,
      page: community.surface_id,
      community_admin: community.community_admin === true,
      places: community.places.map((place) => ({
        initiative_id: place.initiative_id ?? null,
        initiative_name: place.initiative_name ?? null,
        initiative_moderator: place.initiative_moderator === true,
        permissions: place.permissions,
      })),
    })),
  });

  for (const vector of file.cases) {
    it(vector.name, async () => {
      const options = {
        publicId: file.publicId,
        baseUrl: BASE,
        jwks: new JwksCache({ fetchImpl, now }),
        now,
        issuer: file.issuer,
        ...(vector.nonce === null ? {} : { nonce: vector.nonce }),
      };
      const answer = await verifyIdToken(vector.token, options).then(
        (claims) => ({ ok: true, claims: said(claims) }),
        (error) => {
          if (error instanceof ContextTokenError) return { ok: false, code: error.code };
          throw error;
        }
      );
      expect(answer).toEqual(vector.expect);
    });
  }
});

describe("conformance: the token endpoint", () => {
  const file = vectors("token-endpoint.json");

  for (const vector of file.cases) {
    it(vector.name, async () => {
      const fetchImpl = (async (input: string | URL | Request, init: RequestInit = {}) => {
        if (!String(input).endsWith("/plugin-platform/oauth/token")) return Response.json([]);
        if (vector.failure === "network") throw new TypeError("fetch failed");
        if (vector.failure === "timeout") {
          return new Promise((_resolve, reject) => init.signal?.addEventListener("abort", () => reject(init.signal?.reason)));
        }
        const body = vector.text ?? (vector.body === null ? null : JSON.stringify(vector.body));
        return new Response(body, { status: vector.status });
      }) as typeof fetch;
      const initiative = new Initiative({
        baseUrl: BASE,
        publicId: "acme.tracker",
        key: loadPrivateKey(pluginKey.privateKeyPem, "plugin-1"),
        fetch: fetchImpl,
        timeoutMs: 20,
      });
      const answer = await initiative
        .asInstallation("gref_1")
        .request("GET", "/projects/", { scope: "projects:read" })
        .then(
          () => ({ expect: "token" }),
          (error) => {
            if (error instanceof ConsentRequiredError) return { expect: "consent_required" };
            if (error instanceof InitiativeAuthError) return { expect: "refused", error: error.error };
            if (error instanceof InitiativeUnavailableError) return { expect: "unavailable" };
            throw error;
          }
        );
      expect(answer).toEqual(vector.expect === "refused" ? { expect: "refused", error: vector.error } : { expect: vector.expect });
    });
  }
});

describe("conformance: the assertion", () => {
  const file = vectors("assertion.json");

  for (const vector of file.cases) {
    it(vector.name, async () => {
      const requests: Array<{ url: string; assertion: Record<string, unknown> }> = [];
      const fetchImpl = (async (input: string | URL | Request, init: RequestInit = {}) => {
        const form = new URLSearchParams(String(init.body ?? ""));
        const jwt = form.get("client_assertion");
        if (jwt) {
          requests.push({ url: String(input), assertion: JSON.parse(Buffer.from(jwt.split(".")[1]!, "base64url").toString()) });
          return Response.json({ access_token: "iat_1", token_type: "Bearer", expires_in: 600, scope: "projects:read" });
        }
        return Response.json([]);
      }) as typeof fetch;
      const initiative = new Initiative({
        baseUrl: vector.baseUrl,
        ...(vector.publicBaseUrl === null ? {} : { publicBaseUrl: vector.publicBaseUrl }),
        publicId: file.publicId,
        key: loadPrivateKey(pluginKey.privateKeyPem, "plugin-1"),
        fetch: fetchImpl,
      });
      await initiative.asInstallation("gref_1").request("GET", "/projects/", { scope: "projects:read" });
      const [sent] = requests;
      expect(sent!.url).toBe(vector.request);
      const { iss, sub, aud, iat, exp } = sent!.assertion as Record<string, number | string>;
      expect({ iss, sub, aud, lifetime: (exp as number) - (iat as number) }).toEqual({
        iss: file.publicId,
        sub: file.publicId,
        aud: vector.aud,
        lifetime: file.lifetimeSeconds,
      });
    });
  }
});

describe("conformance: the sign-in response", () => {
  const file = vectors("sign-in-response.json");

  for (const vector of file.cases) {
    it(vector.name, async () => {
      let spent = 0;
      const fetchImpl = (async () => {
        spent += 1;
        return Response.json({ error: "invalid_grant" }, { status: 400 });
      }) as typeof fetch;
      const signIn = new Initiative({
        baseUrl: `${file.issuer}/api/v1`,
        publicId: "acme.tracker",
        key: loadPrivateKey(pluginKey.privateKeyPem, "plugin-1"),
        fetch: fetchImpl,
      }).signIn;
      const pending = { state: file.state, nonce: "nonce-1", codeVerifier: "verifier-1", redirectUri: "https://plugin.example/return" };
      const error = await signIn.complete(new URLSearchParams(vector.query), pending).catch((caught) => caught);
      expect(error).toBeInstanceOf(SignInError);
      if (vector.expect === "code") {
        expect(spent).toBe(1);
      } else {
        expect(spent).toBe(0);
        expect(error.error).toBe(vector.expect);
      }
    });
  }
});

describe("conformance: statements", () => {
  const file = vectors("statements.json");
  const statements = new EntitlementStatements({ listingUid: file.listingUid, issuerKeyPem: file.issuerKey });

  for (const vector of file.cases) {
    it(vector.name, () => {
      let answer: Record<string, unknown>;
      try {
        const { version, active, reason } = statements.verify(vector.statement, file.communityRef);
        answer = { ok: true, version, active, reason };
      } catch (error) {
        if (!(error instanceof EntitlementStatementError)) throw error;
        answer = { ok: false, reason: error.reason };
      }
      expect(answer).toEqual(vector.expect);
    });
  }
});

describe("conformance: deliveries", () => {
  const file = vectors("deliveries.json");
  const kept = new Map<string, string>(
    file.kept.map((entry: { communityRef: string; subscriptionId: number; secret: string }) => [
      `${entry.communityRef}/${entry.subscriptionId}`,
      entry.secret,
    ]),
  );
  // A delivery in the wire's terms, as the vectors say it.
  const wire = (delivery: Delivery) => ({
    event_id: delivery.eventId,
    subscription_id: delivery.subscriptionId,
    community_ref: delivery.communityRef,
    actor_ref: delivery.actorRef,
    actor_plugin: delivery.actorPlugin,
    occurred_at: delivery.occurredAt,
    changes: delivery.changes.map((change) =>
      change.kind === "resource"
        ? {
            kind: change.kind,
            event_type: change.eventType,
            action: change.action,
            initiative_id: change.initiativeId,
            resource: change.resource,
            parents: change.parents,
            changed: change.changed,
            person_ref: change.personRef,
          }
        : {
            kind: change.kind,
            event_type: change.eventType,
            initiative_id: change.initiativeId,
            plugin: change.plugin,
            payload: change.payload,
          },
    ),
  });

  for (const vector of file.cases) {
    it(vector.name, () => {
      const body =
        vector.bodyBase64 !== undefined
          ? Buffer.from(vector.bodyBase64, "base64")
          : Buffer.concat([Buffer.from(vector.body, "utf-8"), Buffer.alloc(vector.pad ?? 0, " ")]);
      const answers = [vector.headers, new Headers(vector.headers)].map((headers) => {
        try {
          const received = readDelivery(headers, body, { now: vector.now });
          const delivery = received.verify(kept.get(`${received.communityRef}/${received.subscriptionId}`));
          return { ok: true, delivery: wire(delivery) };
        } catch (error) {
          if (!(error instanceof DeliveryError)) throw error;
          return { ok: false, reason: error.reason, status: error.status };
        }
      });
      // Node's headers and a fetch Headers answer alike.
      expect(answers[0]).toEqual(vector.expect);
      expect(answers[1]).toEqual(vector.expect);
    });
  }
});
