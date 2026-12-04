/**
 * Verifying the tokens Initiative signs: the per-call context token and the
 * page handoff token. Each is signed here with an Ed25519 test key standing in
 * for the deployment's platform key (made with the same keygen a plug-in uses:
 * every key in the stack has one shape), and published through an injected
 * JWKS fetch.
 */

import { generateKeyPairSync, sign } from "node:crypto";

import { describe, expect, it } from "vitest";

import {
  CONTEXT_TOKEN_TYPE,
  ContextTokenError,
  HANDOFF_TOKEN_TYPE,
  JWKS_PATH,
  JwksCache,
  audienceFor,
  verifyContextToken,
  verifyHandoffToken,
  verifyLifecycleToken,
} from "../src/tokens.js";
import { generatePluginKeys, loadPrivateKey, signJwt } from "../src/keys.js";

const BASE = "https://initiative.example.com";
const PUBLIC_ID = "acme.tracker";
const NOW = 1_780_000_000;

const platform = generatePluginKeys({ kid: "platform-1" });
const signing = loadPrivateKey(platform.privateKeyPem, "platform-1");

function jwksFetch(documents: Array<{ keys: unknown[] }> = [platform.jwks]) {
  const urls: string[] = [];
  let index = 0;
  const fetchImpl = (async (input: string | URL | Request) => {
    urls.push(String(input));
    const body = documents[Math.min(index++, documents.length - 1)];
    return new Response(JSON.stringify(body), { status: 200 });
  }) as typeof fetch;
  return { urls, fetchImpl };
}

function claims(extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    jti: "j-1",
    iss: "initiative",
    aud: audienceFor(PUBLIC_ID),
    iat: NOW,
    exp: NOW + 60,
    community_ref: "gapp_abc",
    community_status: "active",
    plugin_install_id: 7,
    ...extra,
  };
}

const contextClaims = (extra: Record<string, unknown> = {}) =>
  claims({ scope: "endpoint", endpoint_id: "plugin.acme.tracker.read", ...extra });

const lifecycleClaims = (extra: Record<string, unknown> = {}) =>
  claims({ scope: "lifecycle", hook: "after_connect", ...extra });

const handoffClaims = (extra: Record<string, unknown> = {}) =>
  claims({ sub: "uapp_alice", surface_id: "panel", initiative_id: 3, ...extra });

function options(fetchImpl: typeof fetch) {
  return {
    publicId: PUBLIC_ID,
    baseUrl: BASE,
    jwks: new JwksCache({ fetchImpl, now: () => NOW * 1000 }),
    now: () => NOW * 1000,
  };
}

async function refusalCode(promise: Promise<unknown>): Promise<string> {
  const failure = await promise.then(
    () => null,
    (caught) => caught
  );
  if (!(failure instanceof ContextTokenError)) throw new Error(`expected a ContextTokenError, got ${String(failure)}`);
  return failure.code;
}

/** A token whose header names no key, as a deployment configured without a key id signs. */
function signJwtWithoutKid(key: ReturnType<typeof loadPrivateKey>, payload: Record<string, unknown>): string {
  const header = Buffer.from(JSON.stringify({ alg: "EdDSA", typ: CONTEXT_TOKEN_TYPE })).toString("base64url");
  const body = Buffer.from(JSON.stringify(payload)).toString("base64url");
  const signature = sign(null, Buffer.from(`${header}.${body}`), key.key).toString("base64url");
  return `${header}.${body}.${signature}`;
}

async function refusal(promise: Promise<unknown>): Promise<string> {
  const failure = await promise.then(
    () => null,
    (caught) => caught
  );
  expect(failure).toBeInstanceOf(ContextTokenError);
  return (failure as Error).message;
}

/** An RSA key and its JWK: the old shape, which a verifier must not accept. */
function rsaKey(kid: string) {
  const { privateKey, publicKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
  const { n, e } = publicKey.export({ format: "jwk" }) as Record<string, string>;
  return { privateKey, jwk: { kty: "RSA", kid, alg: "RS256", use: "sig", n, e } };
}

function signRs256(key: ReturnType<typeof rsaKey>["privateKey"], kid: string, claims: Record<string, unknown>, typ: string): string {
  const encode = (value: unknown) => Buffer.from(JSON.stringify(value)).toString("base64url");
  const input = `${encode({ alg: "RS256", kid, typ })}.${encode(claims)}`;
  return `${input}.${sign("sha256", Buffer.from(input), key).toString("base64url")}`;
}

describe("verifyContextToken", () => {
  it("returns the claims of a token Initiative signed for this plug-in", async () => {
    const { urls, fetchImpl } = jwksFetch();
    const token = signJwt(signing, contextClaims({ connection_refs: { account: "ref-1" } }), CONTEXT_TOKEN_TYPE);
    const verified = await verifyContextToken(token, options(fetchImpl));
    expect(verified).toMatchObject({
      community_ref: "gapp_abc",
      community_status: "active",
      plugin_install_id: 7,
      scope: "endpoint",
      endpoint_id: "plugin.acme.tracker.read",
      connection_refs: { account: "ref-1" },
    });
    expect(urls).toEqual([`${BASE}${JWKS_PATH}`]);
  });

  it("names the calling plug-in, the actor and the member on a call from another plug-in", async () => {
    const { fetchImpl } = jwksFetch();
    const token = signJwt(
      signing,
      contextClaims({
        act: { sub: "acme.automations" },
        actor: "member",
        member: "uapp_target_ref",
        initiative_id: 4,
        connection_refs: { account: "ref-m" },
      }),
      CONTEXT_TOKEN_TYPE
    );
    const verified = await verifyContextToken(token, options(fetchImpl));
    expect(verified.act).toEqual({ sub: "acme.automations" });
    expect(verified.actor).toBe("member");
    expect(verified.member).toBe("uapp_target_ref");
    expect(verified.initiative_id).toBe(4);
  });

  it("leaves the caller claims absent on Initiative's own call", async () => {
    const { fetchImpl } = jwksFetch();
    const verified = await verifyContextToken(signJwt(signing, contextClaims(), CONTEXT_TOKEN_TYPE), options(fetchImpl));
    expect(verified.act).toBeUndefined();
    expect(verified.actor).toBeUndefined();
    expect(verified.member).toBeUndefined();
  });

  it("refuses caller claims of the wrong shape", async () => {
    const { fetchImpl } = jwksFetch();
    for (const [extra, message] of [
      [{ act: "acme.automations" }, "act names no calling plug-in"],
      [{ act: { sub: "" } }, "act names no calling plug-in"],
      [{ act: { sub: "acme.automations" } }, "a call from another plug-in names no actor"],
      [{ actor: "installation" }, "an actor without a calling plug-in"],
      [{ member: "m-1" }, "an actor without a calling plug-in"],
      [{ act: { sub: "acme.automations" }, actor: "robot" }, "unknown actor robot"],
      [{ act: { sub: "acme.automations" }, actor: "member" }, "a member call names no member"],
      [{ initiative_id: 0 }, "initiative_id is not an initiative"],
      [{ element: "12" }, "an element names no item it is on"],
      [{ viewer: "uapp_alice", subject: { type: "task", id: 7 }, element: "" }, "element is not a list element's ref"],
      [{ viewer: "uapp_alice", subject: { type: "task", id: 7 }, element: 12 }, "element is not a list element's ref"],
    ] as const) {
      const token = signJwt(signing, contextClaims(extra), CONTEXT_TOKEN_TYPE);
      expect(await refusal(verifyContextToken(token, options(fetchImpl)))).toBe(message);
    }
  });

  it("names the reader and the item an action ran on, and the list element it ran on", async () => {
    const { fetchImpl } = jwksFetch();
    const action = { viewer: "uapp_alice", subject: { type: "task", id: 7 } };
    const onItem = await verifyContextToken(signJwt(signing, contextClaims(action), CONTEXT_TOKEN_TYPE), options(fetchImpl));
    expect(onItem).toMatchObject(action);
    expect(onItem.element).toBeUndefined();
    const onElement = signJwt(signing, contextClaims({ ...action, element: "12" }), CONTEXT_TOKEN_TYPE);
    expect((await verifyContextToken(onElement, options(fetchImpl))).element).toBe("12");
  });

  it("reads the key set only from the deployment's own address, following no redirect", async () => {
    const asked: Array<RequestInit["redirect"]> = [];
    const fetchImpl = (async (_input: string | URL | Request, init: RequestInit = {}) => {
      asked.push(init.redirect);
      return new Response(JSON.stringify(platform.jwks), { status: 200 });
    }) as typeof fetch;
    await verifyContextToken(signJwt(signing, contextClaims(), CONTEXT_TOKEN_TYPE), options(fetchImpl));
    expect(asked).toEqual(["error"]);
  });

  it("finds the JWKS from the API base too", async () => {
    const { urls, fetchImpl } = jwksFetch();
    await verifyContextToken(signJwt(signing, contextClaims(), CONTEXT_TOKEN_TYPE), {
      ...options(fetchImpl),
      baseUrl: `${BASE}/api/v1`,
    });
    expect(urls).toEqual([`${BASE}${JWKS_PATH}`]);
  });

  it("refuses a token for another plug-in", async () => {
    const { fetchImpl } = jwksFetch();
    const token = signJwt(signing, contextClaims({ aud: audienceFor("other.plugin") }), CONTEXT_TOKEN_TYPE);
    expect(await refusal(verifyContextToken(token, options(fetchImpl)))).toContain(
      "initiative-plugin:other.plugin"
    );
  });

  it("refuses another issuer", async () => {
    const { fetchImpl } = jwksFetch();
    const token = signJwt(signing, contextClaims({ iss: "someone-else" }), CONTEXT_TOKEN_TYPE);
    expect(await refusal(verifyContextToken(token, options(fetchImpl)))).toContain(
      "someone-else"
    );
  });

  it("refuses an expired token, and one not valid yet, beyond the leeway", async () => {
    const { fetchImpl } = jwksFetch();
    const expired = signJwt(signing, contextClaims({ iat: NOW - 120, exp: NOW - 31 }), CONTEXT_TOKEN_TYPE);
    expect(await refusal(verifyContextToken(expired, options(fetchImpl)))).toContain("expired");
    const early = signJwt(signing, contextClaims({ iat: NOW + 31, exp: NOW + 90 }), CONTEXT_TOKEN_TYPE);
    expect(await refusal(verifyContextToken(early, options(fetchImpl)))).toContain("not valid yet");
    const withinLeeway = signJwt(signing, contextClaims({ iat: NOW - 90, exp: NOW - 29 }), CONTEXT_TOKEN_TYPE);
    await expect(verifyContextToken(withinLeeway, options(fetchImpl))).resolves.toBeTruthy();
  });

  it("refuses a signature by a key the deployment did not publish", async () => {
    const { fetchImpl } = jwksFetch();
    const stranger = generatePluginKeys({ kid: "platform-1" });
    const token = signJwt(loadPrivateKey(stranger.privateKeyPem, "platform-1"), contextClaims(), CONTEXT_TOKEN_TYPE);
    expect(await refusal(verifyContextToken(token, options(fetchImpl)))).toContain(
      "did not verify"
    );
  });

  it("refuses an RS256 token, even under a published RSA key", async () => {
    const rsa = rsaKey("platform-1");
    const { fetchImpl } = jwksFetch([{ keys: [...platform.jwks.keys, rsa.jwk] }]);
    const token = signRs256(rsa.privateKey, "platform-1", contextClaims(), CONTEXT_TOKEN_TYPE);
    expect(await refusal(verifyContextToken(token, options(fetchImpl)))).toBe("unexpected algorithm RS256");
  });

  it("refuses an unsigned token", async () => {
    const { fetchImpl } = jwksFetch();
    const encode = (value: unknown) => Buffer.from(JSON.stringify(value)).toString("base64url");
    const token = `${encode({ alg: "none", kid: "platform-1", typ: CONTEXT_TOKEN_TYPE })}.${encode(contextClaims())}.`;
    expect(await refusal(verifyContextToken(token, options(fetchImpl)))).toBe("unexpected algorithm none");
  });

  it("reads no RSA key from the set", async () => {
    const rsa = rsaKey("platform-1");
    const { fetchImpl } = jwksFetch([{ keys: [rsa.jwk] }]);
    const token = signJwt(signing, contextClaims(), CONTEXT_TOKEN_TYPE);
    expect(await refusal(verifyContextToken(token, options(fetchImpl)))).toContain("published no keys");
  });

  it("refuses a handoff token presented as a context token", async () => {
    const { fetchImpl } = jwksFetch();
    const token = signJwt(signing, handoffClaims(), HANDOFF_TOKEN_TYPE);
    expect(await refusal(verifyContextToken(token, options(fetchImpl)))).toBe(
      `token is typed ${HANDOFF_TOKEN_TYPE}, not ${CONTEXT_TOKEN_TYPE}`
    );
  });

  it("refuses a token that is not typed as one of Initiative's", async () => {
    const { fetchImpl } = jwksFetch();
    const token = signJwt(signing, contextClaims());
    expect(await refusal(verifyContextToken(token, options(fetchImpl)))).toBe(
      `token is typed JWT, not ${CONTEXT_TOKEN_TYPE}`
    );
  });

  it("refuses a context token that names no scope", async () => {
    const { fetchImpl } = jwksFetch();
    const token = signJwt(signing, handoffClaims(), CONTEXT_TOKEN_TYPE);
    expect(await refusal(verifyContextToken(token, options(fetchImpl)))).toContain(
      "not a context token"
    );
  });

  it("refuses a token naming no community status, or one it does not know", async () => {
    const { fetchImpl } = jwksFetch();
    for (const community_status of [undefined, "archived"]) {
      const token = signJwt(signing, contextClaims({ community_status }), CONTEXT_TOKEN_TYPE);
      expect(await refusal(verifyContextToken(token, options(fetchImpl)))).toContain("unknown community status");
    }
  });

  it("refuses something that is not a JWT", async () => {
    const { fetchImpl } = jwksFetch();
    expect(await refusal(verifyContextToken("abc", options(fetchImpl)))).toBe("not a JWT");
    expect(await refusal(verifyContextToken("a.b.c", options(fetchImpl)))).toBe("not a JWT");
  });

  it("refetches for an unknown kid, so a rotation resolves, but no sooner than 30 s after the last fetch", async () => {
    const next = generatePluginKeys({ kid: "platform-2" });
    const both = { keys: [...platform.jwks.keys, ...next.jwks.keys] };
    const { urls, fetchImpl } = jwksFetch([platform.jwks, both]);
    let seconds = NOW;
    const opts = {
      ...options(fetchImpl),
      jwks: new JwksCache({ fetchImpl, now: () => seconds * 1000 }),
      now: () => seconds * 1000,
    };
    const at = (offset: number, extra: Record<string, unknown> = {}) =>
      contextClaims({ iat: NOW + offset, exp: NOW + offset + 60, ...extra });

    await verifyContextToken(signJwt(signing, at(0), CONTEXT_TOKEN_TYPE), opts);
    const rotatedKey = loadPrivateKey(next.privateKeyPem, "platform-2");

    // Inside the window the new key is not looked for yet.
    seconds = NOW + 10;
    expect(await refusal(verifyContextToken(signJwt(rotatedKey, at(10), CONTEXT_TOKEN_TYPE), opts))).toContain(
      "platform-2"
    );
    expect(urls).toHaveLength(1);

    seconds = NOW + 30;
    await verifyContextToken(signJwt(rotatedKey, at(30), CONTEXT_TOKEN_TYPE), opts);
    expect(urls).toHaveLength(2);

    // A kid nobody published cannot make the cache fetch again inside the window.
    const unknown = loadPrivateKey(next.privateKeyPem, "platform-9");
    for (const offset of [31, 40, 59]) {
      seconds = NOW + offset;
      expect(await refusal(verifyContextToken(signJwt(unknown, at(offset), CONTEXT_TOKEN_TYPE), opts))).toContain(
        "platform-9"
      );
    }
    expect(urls).toHaveLength(2);
  });

  it("checks a token naming no key against every key published without one", async () => {
    const keyless = { keys: platform.jwks.keys.map(({ kid: _kid, ...key }) => key) };
    const { fetchImpl } = jwksFetch([keyless]);
    const unnamed = loadPrivateKey(platform.privateKeyPem);
    const token = signJwtWithoutKid(unnamed, contextClaims());
    const verified = await verifyContextToken(token, options(fetchImpl));
    expect(verified.community_ref).toBeTruthy();

    const other = generatePluginKeys();
    const forged = signJwtWithoutKid(loadPrivateKey(other.privateKeyPem), contextClaims());
    expect(await refusalCode(verifyContextToken(forged, options(fetchImpl)))).toBe("signature");
  });

  it("keeps the key set it holds when a refetch fails, and does not retry inside the window", async () => {
    let seconds = NOW;
    let failing = false;
    const urls: string[] = [];
    const fetchImpl = (async (input: string | URL | Request) => {
      urls.push(String(input));
      return failing ? new Response("down", { status: 503 }) : new Response(JSON.stringify(platform.jwks));
    }) as typeof fetch;
    const opts = {
      ...options(fetchImpl),
      jwks: new JwksCache({ fetchImpl, now: () => seconds * 1000, cacheSeconds: 60 }),
      now: () => seconds * 1000,
    };
    await verifyContextToken(signJwt(signing, contextClaims({ iat: NOW, exp: NOW + 60 }), CONTEXT_TOKEN_TYPE), opts);
    failing = true;
    for (const offset of [61, 62, 80]) {
      seconds = NOW + offset;
      const token = signJwt(signing, contextClaims({ iat: NOW + offset, exp: NOW + offset + 60 }), CONTEXT_TOKEN_TYPE);
      await verifyContextToken(token, opts);
    }
    expect(urls).toHaveLength(2);
  });

  it("refuses with a code naming the first check that failed", async () => {
    const { fetchImpl } = jwksFetch();
    const opts = options(fetchImpl);
    const cases: Array<[string, string]> = [
      ["abc", "malformed"],
      [signJwt(signing, contextClaims(), HANDOFF_TOKEN_TYPE), "type"],
      [signJwt(signing, contextClaims({ aud: audienceFor("acme.other") }), CONTEXT_TOKEN_TYPE), "audience"],
      [signJwt(signing, contextClaims({ iss: "elsewhere" }), CONTEXT_TOKEN_TYPE), "issuer"],
      [signJwt(signing, contextClaims({ exp: NOW - 31 }), CONTEXT_TOKEN_TYPE), "expired"],
      [signJwt(signing, contextClaims({ iat: NOW + 31 }), CONTEXT_TOKEN_TYPE), "not_yet_valid"],
      [signJwt(signing, contextClaims({ jti: "" }), CONTEXT_TOKEN_TYPE), "claims"],
    ];
    for (const [token, code] of cases) expect(await refusalCode(verifyContextToken(token, opts))).toBe(code);
    expect(await verifyContextToken(signJwt(signing, contextClaims({ exp: NOW - 30 }), CONTEXT_TOKEN_TYPE), opts)).toBeTruthy();
    expect(await verifyContextToken(signJwt(signing, contextClaims({ iat: NOW + 30 }), CONTEXT_TOKEN_TYPE), opts)).toBeTruthy();
  });
});

describe("verifyHandoffToken", () => {
  it("refuses a context token presented as a handoff", async () => {
    const { fetchImpl } = jwksFetch();
    const token = signJwt(signing, handoffClaims(), CONTEXT_TOKEN_TYPE);
    expect(await refusal(verifyHandoffToken(token, options(fetchImpl)))).toBe(
      `token is typed ${CONTEXT_TOKEN_TYPE}, not ${HANDOFF_TOKEN_TYPE}`
    );
  });

  it("returns the member, the page and the initiative", async () => {
    const { fetchImpl } = jwksFetch();
    const verified = await verifyHandoffToken(signJwt(signing, handoffClaims(), HANDOFF_TOKEN_TYPE), options(fetchImpl));
    expect(verified).toMatchObject({
      sub: "uapp_alice",
      surface_id: "panel",
      initiative_id: 3,
      community_ref: "gapp_abc",
      community_status: "active",
      plugin_install_id: 7,
      jti: "j-1",
    });
  });

  it("takes a community-level opening with no initiative", async () => {
    const { fetchImpl } = jwksFetch();
    const token = signJwt(signing, handoffClaims({ initiative_id: undefined }), HANDOFF_TOKEN_TYPE);
    const verified = await verifyHandoffToken(token, options(fetchImpl));
    expect(verified.initiative_id).toBeUndefined();
  });

  it("refuses a token naming no member or no page", async () => {
    const { fetchImpl } = jwksFetch();
    expect(
      await refusal(
        verifyHandoffToken(signJwt(signing, handoffClaims({ sub: undefined }), HANDOFF_TOKEN_TYPE), options(fetchImpl))
      )
    ).toContain("no member");
    expect(
      await refusal(
        verifyHandoffToken(
          signJwt(signing, handoffClaims({ surface_id: undefined }), HANDOFF_TOKEN_TYPE),
          options(fetchImpl)
        )
      )
    ).toContain("no page");
  });

  it("checks the audience like a context token", async () => {
    const { fetchImpl } = jwksFetch();
    const token = signJwt(signing, handoffClaims({ aud: audienceFor("other.plugin") }), HANDOFF_TOKEN_TYPE);
    await expect(verifyHandoffToken(token, options(fetchImpl))).rejects.toThrow(
      ContextTokenError
    );
  });
});

describe("verifyLifecycleToken", () => {
  it("returns the claims of a hook call, naming the hook", async () => {
    const { fetchImpl } = jwksFetch();
    const verified = await verifyLifecycleToken(signJwt(signing, lifecycleClaims(), CONTEXT_TOKEN_TYPE), {
      ...options(fetchImpl),
      hook: "after_connect",
    });
    expect(verified).toMatchObject({
      scope: "lifecycle",
      hook: "after_connect",
      community_ref: "gapp_abc",
      community_status: "active",
      plugin_install_id: 7,
    });
  });

  it("refuses an endpoint token", async () => {
    const { fetchImpl } = jwksFetch();
    expect(
      await refusal(verifyLifecycleToken(signJwt(signing, contextClaims(), CONTEXT_TOKEN_TYPE), options(fetchImpl)))
    ).toMatch(/not a lifecycle token/);
  });

  it("refuses a token minted for another hook", async () => {
    const { fetchImpl } = jwksFetch();
    const token = signJwt(signing, lifecycleClaims({ hook: "revoke" }), CONTEXT_TOKEN_TYPE);
    expect(
      await refusal(verifyLifecycleToken(token, { ...options(fetchImpl), hook: "after_connect" }))
    ).toMatch(/for hook revoke, not after_connect/);
  });

  it("checks the audience and the clock like a context token", async () => {
    const { fetchImpl } = jwksFetch();
    const elsewhere = signJwt(signing, lifecycleClaims({ aud: audienceFor("acme.other") }), CONTEXT_TOKEN_TYPE);
    expect(await refusal(verifyLifecycleToken(elsewhere, options(fetchImpl)))).toMatch(
      /is for initiative-plugin:acme.other/
    );
    const stale = signJwt(signing, lifecycleClaims({ iat: NOW - 900, exp: NOW - 600 }), CONTEXT_TOKEN_TYPE);
    expect(await refusal(verifyLifecycleToken(stale, options(fetchImpl)))).toMatch(/expired/);
  });
});
