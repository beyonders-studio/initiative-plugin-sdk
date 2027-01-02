/**
 * The client: the tokens it asks for, how it caches and narrows them, and the
 * calls it makes with them, against a stand-in for Initiative's API.
 */

import { createPublicKey, verify } from "node:crypto";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { beforeEach, describe, expect, it } from "vitest";

import {
  BackupPartError,
  ConsentRequiredError,
  EntitlementStatementError,
  EntitlementStatements,
  fetchIdMap,
  fetchRestorePart,
  generatePluginKeys,
  Initiative,
  InitiativeApiError,
  InitiativeAuthError,
  InitiativeUnavailableError,
  loadPrivateKey,
  MissingScopeError,
  reportRestore,
  uploadBackupPart,
} from "../src/client.js";
import { BILLING_PUBLIC_PEM, statement, TRACKER_UID } from "./support/statement.js";

const BASE = "https://initiative.example.com/api/v1";
const TOKEN_URL = `${BASE}/plugin-platform/oauth/token`;
const keys = generatePluginKeys({ kid: "plugin-1" });
const NOW = 1_780_000_000_000;

interface Sent {
  url: string;
  method: string;
  authorization: string | null;
  contentType: string | null;
  body: string;
  form: boolean;
}

let sent: Sent[];
let issued: number;
let scope: string;
let answers: Map<string, (request: Sent) => Response>;
let clock: number;

beforeEach(() => {
  sent = [];
  issued = 0;
  scope = "projects:write plugins:acme.github";
  answers = new Map();
  clock = NOW;
});

const json = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });

const fetchImpl = (async (input: string | URL | Request, init: RequestInit = {}) => {
  const request: Sent = {
    url: String(input),
    method: init.method ?? "GET",
    authorization: new Headers(init.headers).get("authorization"),
    contentType: new Headers(init.headers).get("content-type"),
    body: String(init.body ?? ""),
    form: init.body instanceof FormData,
  };
  sent.push(request);
  if (request.url === TOKEN_URL) {
    const form = new URLSearchParams(request.body);
    if (form.get("assertion") && decode(form.get("assertion")!).sub === "uapp_nobody") {
      return json(400, { error: "consent_required", error_description: "no live consent" });
    }
    issued += 1;
    return json(200, { access_token: `token-${issued}`, token_type: "Bearer", expires_in: 600, scope });
  }
  const answer = answers.get(`${request.method} ${new URL(request.url).pathname}`);
  return answer ? answer(request) : json(404, { code: "not_found" });
}) as typeof fetch;

function decode(jwt: string): Record<string, unknown> {
  return JSON.parse(Buffer.from(jwt.split(".")[1], "base64url").toString("utf-8"));
}

const entitlements = new EntitlementStatements({ listingUid: TRACKER_UID, issuerKeyPem: BILLING_PUBLIC_PEM });

const initiative = (options: { entitlements?: EntitlementStatements } = { entitlements }) =>
  new Initiative({
    baseUrl: `${BASE}/`,
    publicId: "acme.tracker",
    key: loadPrivateKey(keys.privateKeyPem, keys.kid),
    fetch: fetchImpl,
    now: () => clock,
    ...options,
  });

const tokenForms = () => sent.filter((one) => one.url === TOKEN_URL).map((one) => new URLSearchParams(one.body));

describe("tokens", () => {
  it("asks for an installation token with an assertion the plug-in's key signed, addressed to the token endpoint", async () => {
    answers.set("GET /api/v1/plugin-platform/installation/config", () => json(200, { community_ref: "gapp_1" }));
    await initiative().asInstallation("gapp_1").config();

    const [form] = tokenForms();
    expect(form.get("grant_type")).toBe("client_credentials");
    expect(form.get("installation")).toBe("gapp_1");
    const assertion = form.get("client_assertion")!;
    expect(decode(assertion)).toMatchObject({ iss: "acme.tracker", sub: "acme.tracker", aud: TOKEN_URL });
    const [header, payload, signature] = assertion.split(".");
    const key = createPublicKey({ key: keys.jwks.keys[0] as never, format: "jwk" });
    expect(JSON.parse(Buffer.from(header, "base64url").toString())).toMatchObject({ alg: "EdDSA", kid: "plugin-1" });
    expect(verify(null, Buffer.from(`${header}.${payload}`), key, Buffer.from(signature, "base64url"))).toBe(true);
  });

  it("reuses a token until shortly before it expires, and shares one request between concurrent callers", async () => {
    answers.set("POST /api/v1/plugin-platform/installation/events", () => json(202, {}));
    const client = initiative().asInstallation("gapp_1");
    await Promise.all([client.emitEvent({ eventType: "plugin.acme.tracker.x" }), client.emitEvent({ eventType: "plugin.acme.tracker.x" })]);
    expect(issued).toBe(1);
    clock += 571_000;
    await client.emitEvent({ eventType: "plugin.acme.tracker.x" });
    expect(issued).toBe(2);
  });

  it("narrows a token to one initiative and fewer scopes", async () => {
    answers.set("GET /api/v1/c/0/projects", () => json(200, []));
    await initiative().asInstallation("gapp_1", { initiative: 42, scopes: ["projects:read"] }).request("GET", "/projects", { scope: "projects:read" });
    const [form] = tokenForms();
    expect(form.get("resource")).toBe("urn:initiative:initiative:42");
    expect(form.get("scope")).toBe("projects:read");
    expect(form.has("level")).toBe(false);
  });

  it("asks for a standing only when told to, and only where it applies", async () => {
    answers.set("GET /api/v1/c/0/projects", () => json(200, []));
    const plugin = initiative();
    await plugin.asInstallation("gapp_1", { initiative: 42, level: "moderator" }).request("GET", "/projects", { scope: "projects:read" });
    await plugin.asInstallation("gapp_1", { level: "community_admin" }).request("GET", "/projects", { scope: "projects:read" });
    expect(tokenForms().map((form) => [form.get("level"), form.get("resource")])).toEqual([
      ["moderator", "urn:initiative:initiative:42"],
      ["community_admin", null],
    ]);
    expect(() => plugin.asInstallation("gapp_1", { level: "moderator" })).toThrow("narrowed to one initiative");
    expect(() => plugin.asInstallation("gapp_1", { initiative: 42, level: "community_admin" })).toThrow("not narrowed");
  });

  it("acts for a member on the JWT-bearer grant, and says when they have not consented", async () => {
    answers.set("GET /api/v1/c/0/projects", () => json(200, []));
    await initiative().asMember("gapp_1", "uapp_alice", { purpose: "node-7" }).request("GET", "/projects", { scope: "projects:read" });
    const [form] = tokenForms();
    expect(form.get("grant_type")).toBe("urn:ietf:params:oauth:grant-type:jwt-bearer");
    expect(decode(form.get("assertion")!)).toMatchObject({ sub: "uapp_alice", installation: "gapp_1", purpose: "node-7" });

    const refused = initiative().asMember("gapp_1", "uapp_nobody").request("GET", "/projects", { scope: "projects:read" });
    await expect(refused).rejects.toBeInstanceOf(ConsentRequiredError);
  });

  it("raises the token endpoint's own error", async () => {
    const failing = (async () => json(401, { error: "invalid_client" })) as unknown as typeof fetch;
    const client = new Initiative({ baseUrl: BASE, publicId: "acme.tracker", key: loadPrivateKey(keys.privateKeyPem), fetch: failing });
    const error = await client.asInstallation("gapp_1").config().catch((caught) => caught);
    expect(error).toBeInstanceOf(InitiativeAuthError);
    expect(error).toMatchObject({ error: "invalid_client", status: 401 });
  });
});

describe("reaching Initiative", () => {
  const INTERNAL = "http://initiative:8173/api/v1";

  it("addresses the assertion to the public token endpoint when Initiative is reached at another address", async () => {
    const seen: string[] = [];
    const internal = (async (input: string | URL | Request, init: RequestInit = {}) => {
      seen.push(String(input));
      const form = new URLSearchParams(String(init.body));
      expect(decode(form.get("client_assertion")!).aud).toBe(TOKEN_URL);
      return json(200, { access_token: "token-1", token_type: "Bearer", expires_in: 600, scope: "projects:read" });
    }) as typeof fetch;
    const client = new Initiative({
      baseUrl: INTERNAL,
      publicBaseUrl: BASE,
      publicId: "acme.tracker",
      key: loadPrivateKey(keys.privateKeyPem, keys.kid),
      fetch: internal,
    });
    await client.asInstallation("gapp_1").request("GET", "/projects", { scope: "projects:read" }).catch(() => {});
    expect(seen[0]).toBe(`${INTERNAL}/plugin-platform/oauth/token`);
  });

  const answering = (answer: () => Response | Promise<Response>) =>
    new Initiative({
      baseUrl: BASE,
      publicId: "acme.tracker",
      key: loadPrivateKey(keys.privateKeyPem, keys.kid),
      fetch: (async () => answer()) as typeof fetch,
      timeoutMs: 50,
    });

  it("tells a rate limit, a timeout or a server error at the token endpoint from a refusal", async () => {
    for (const status of [408, 429, 500, 502, 503]) {
      const error = await answering(() => json(status, { error: "Rate limit exceeded: 100 per 1 minute" }))
        .asInstallation("gapp_1")
        .request("GET", "/projects", { scope: "projects:read" })
        .catch((caught) => caught);
      expect(error).toBeInstanceOf(InitiativeUnavailableError);
      expect(error).toMatchObject({ status });
    }
    for (const [status, code] of [
      [400, "invalid_target"],
      [400, "invalid_grant"],
      [401, "invalid_client"],
    ] as const) {
      const error = await answering(() => json(status, { error: code }))
        .asInstallation("gapp_1")
        .request("GET", "/projects", { scope: "projects:read" })
        .catch((caught) => caught);
      expect(error).toBeInstanceOf(InitiativeAuthError);
      expect(error).toMatchObject({ error: code, status });
    }
  });

  it("follows no redirect from the token endpoint: what it sends goes nowhere else", async () => {
    const elsewhere: string[] = [];
    const listen = async (server: Server) => {
      await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
      return (server.address() as AddressInfo).port;
    };
    const other = createServer((request, response) => {
      elsewhere.push(request.url ?? "");
      response.end("{}");
    });
    const otherPort = await listen(other);
    const redirecting = createServer((_request, response) => {
      response.writeHead(307, { Location: `http://127.0.0.1:${otherPort}/collect` });
      response.end();
    });
    const port = await listen(redirecting);
    try {
      const error = await new Initiative({
        baseUrl: `http://127.0.0.1:${port}/api/v1`,
        publicId: "acme.tracker",
        key: loadPrivateKey(keys.privateKeyPem, keys.kid),
      })
        .asInstallation("gapp_1")
        .request("GET", "/projects", { scope: "projects:read" })
        .catch((caught) => caught);
      expect(error).toBeInstanceOf(InitiativeUnavailableError);
      expect(elsewhere).toEqual([]);
    } finally {
      redirecting.close();
      other.close();
    }
  });

  it("reads a success or a redirect carrying no token as Initiative being unavailable", async () => {
    for (const answer of [
      () => json(200, { token_type: "Bearer" }),
      () => new Response("<html>Back soon</html>", { status: 200 }),
      () => new Response(null, { status: 302, headers: { Location: "https://elsewhere.example/" } }),
    ]) {
      const error = await answering(answer)
        .asInstallation("gapp_1")
        .request("GET", "/projects", { scope: "projects:read" })
        .catch((caught) => caught);
      expect(error).toBeInstanceOf(InitiativeUnavailableError);
    }
  });

  it("reports a request that failed or took too long as Initiative being unavailable", async () => {
    const failed = await answering(() => Promise.reject(new TypeError("fetch failed")))
      .asInstallation("gapp_1")
      .request("GET", "/projects", { scope: "projects:read" })
      .catch((caught) => caught);
    expect(failed).toBeInstanceOf(InitiativeUnavailableError);
    expect(failed).toMatchObject({ status: null });

    const hanging = new Initiative({
      baseUrl: BASE,
      publicId: "acme.tracker",
      key: loadPrivateKey(keys.privateKeyPem, keys.kid),
      timeoutMs: 20,
      fetch: ((_input: string | URL | Request, init: RequestInit = {}) =>
        new Promise((_resolve, reject) => init.signal?.addEventListener("abort", () => reject(init.signal?.reason)))) as typeof fetch,
    });
    const slow = (await hanging.asInstallation("gapp_1").request("GET", "/projects", { scope: "projects:read" }).catch((caught) => caught)) as Error;
    expect(slow).toBeInstanceOf(InitiativeUnavailableError);
    expect(String(slow.message)).toMatch(/timed out/);
  });

  it("marks an API error that may pass as retryable", () => {
    expect(new InitiativeApiError(503, undefined).retryable).toBe(true);
    expect(new InitiativeApiError(429, undefined).retryable).toBe(true);
    expect(new InitiativeApiError(404, undefined).retryable).toBe(false);
  });
});

describe("calls", () => {
  it("addresses a community route under /c/0 and answers its JSON", async () => {
    answers.set("POST /api/v1/c/0/projects/7/comments", (request) => json(201, { echoed: JSON.parse(request.body) }));
    const answer = await initiative().asInstallation("gapp_1").request("POST", "/projects/7/comments", {
      scope: "projects:write",
      body: { text: "hi" },
    });
    expect(answer).toEqual({ echoed: { text: "hi" } });
  });

  it("sends nothing a token's scopes do not cover, and names the scope; writing implies reading", async () => {
    answers.set("GET /api/v1/c/0/projects", () => json(200, []));
    const client = initiative().asInstallation("gapp_1");
    await expect(client.request("GET", "/projects", { scope: "projects:read" })).resolves.toEqual([]);
    const error = (await client.request("GET", "/files", { scope: "files:read" }).catch((caught) => caught)) as MissingScopeError;
    expect(error).toBeInstanceOf(MissingScopeError);
    expect(error.scope).toBe("files:read");
    expect(sent.filter((one) => one.url.includes("/files"))).toHaveLength(0);
  });

  it("sends a call answered 401 once more, on a fresh token", async () => {
    let calls = 0;
    answers.set("GET /api/v1/c/0/projects", () => (++calls === 1 ? json(401, { code: "expired" }) : json(200, [])));
    await initiative().asInstallation("gapp_1").request("GET", "/projects", { scope: "projects:read" });
    const projects = sent.filter((one) => one.url.endsWith("/projects"));
    expect(projects.map((one) => one.authorization)).toEqual(["Bearer token-1", "Bearer token-2"]);
  });

  it("raises Initiative's refusal: its code, its sentence with the values in it, and the fields at fault", async () => {
    const refusal = {
      code: "REQUEST_INVALID",
      detail: "1 field is wrong",
      params: { count: 1 },
      errors: [{ detail: "Too long", pointer: "#/title", code: "too_long" }],
    };
    answers.set("PATCH /api/v1/c/0/tasks/7", () => json(422, { title: "Unprocessable Content", status: 422, ...refusal }));
    const call = initiative().asInstallation("gapp_1").api.updateTask({ path: { task_id: 7 }, body: { title: "x" } });
    const error = await call.catch((caught) => caught);
    expect(error).toBeInstanceOf(InitiativeApiError);
    expect(error).toMatchObject({ status: 422, ...refusal });
  });

  it("sends nothing for a value that would take the call to another route", async () => {
    const client = initiative().asInstallation("gapp_1");
    for (const value of ["", ".", ".."]) {
      await expect(client.callPlugin("acme.github", value)).rejects.toThrow(`endpointId can't be "${value}"`);
      await expect(client.connectionToken(value)).rejects.toThrow(TypeError);
      await expect(client.api.updateTask({ path: { task_id: value as never }, body: {} })).rejects.toThrow("task_id can't be");
    }
    expect(sent).toHaveLength(0);
  });

  it("calls another plug-in through Initiative, needing plugins:<its public id>", async () => {
    answers.set("POST /api/v1/plugin-platform/plugins/acme.github/endpoints/plugin.acme.github.open-issue", () =>
      json(200, { endpoint: "plugin.acme.github.open-issue", actor: "member", result: { number: 7 } })
    );
    const client = initiative().asMember("gapp_1", "uapp_alice");
    const outcome = await client.callPlugin("acme.github", "plugin.acme.github.open-issue", { title: "x" });
    expect(outcome.result).toEqual({ number: 7 });
    expect(JSON.parse(sent.at(-1)!.body)).toEqual({ params: { title: "x" } });
    await expect(client.callPlugin("acme.slack", "plugin.acme.slack.post")).rejects.toBeInstanceOf(MissingScopeError);
  });
});

describe("the plug-in API", () => {
  const routes = () => sent.filter((one) => one.url !== TOKEN_URL).map((one) => `${one.method} ${one.url.slice(BASE.length)}`);

  it("sends a typed call's method, path, query and body under /c/0, and answers its body", async () => {
    answers.set("PATCH /api/v1/c/0/tasks/7", (request) => json(200, { id: 7, ...JSON.parse(request.body) }));
    answers.set("GET /api/v1/c/0/projects", () => json(200, { items: [] }));
    const client = initiative().asInstallation("gapp_1");

    const task = await client.api.updateTask({ path: { task_id: 7 }, body: { title: "Ship it" } });
    expect(task).toMatchObject({ id: 7, title: "Ship it" });
    await client.api.listProjects({ query: { tag_ids: [1, 2], initiative_id: null, search: undefined } });
    expect(routes()).toEqual(["PATCH /c/0/tasks/7", "GET /c/0/projects?tag_ids=1&tag_ids=2"]);
    // @ts-expect-error update_task needs its task_id
    void (() => client.api.updateTask({ body: {} }));
  });

  it("sends each query parameter the operation takes as JSON as one JSON string", async () => {
    answers.set("GET /api/v1/c/0/tasks", () => json(200, { items: [] }));
    const conditions = [{ field: "priority", op: "eq" as const, value: "high" }];

    await initiative().asInstallation("gapp_1").api.listTasks({ query: { conditions, sort: "-due_date", page: 2 } });
    const query = new URL(sent.at(-1)!.url).searchParams;
    expect(query.getAll("conditions")).toEqual([JSON.stringify(conditions)]);
    expect(query.get("sort")).toBe("-due_date");
    expect(query.get("page")).toBe("2");
  });

  it("answers a picture as a Blob", async () => {
    scope = "members:read";
    answers.set("GET /api/v1/c/0/members/uapp_alice/avatar/abc", () =>
      new Response(new Uint8Array([137, 80, 78, 71]), { headers: { "Content-Type": "image/png" } })
    );
    const picture = await initiative().asInstallation("gapp_1").api.readMemberAvatar({ path: { person: "uapp_alice", digest: "abc" } });
    expect(picture).toBeInstanceOf(Blob);
    expect(picture.type).toBe("image/png");
  });

  it("sends a form as it is, for fetch to write its boundary", async () => {
    scope = "files:write";
    answers.set("POST /api/v1/c/0/files/upload", () => json(201, { id: 1 }));
    const body = new FormData();
    body.append("file", new Blob([new Uint8Array([137, 80, 78, 71])], { type: "image/png" }), "map.png");
    await initiative().asInstallation("gapp_1").api.uploadFile({ body });
    expect(sent.at(-1)).toMatchObject({ form: true, contentType: null });
  });

  it("checks the scope an operation names, before sending", async () => {
    const error = await initiative().asInstallation("gapp_1").api.listFiles().catch((caught) => caught);
    expect(error).toBeInstanceOf(MissingScopeError);
    expect(error.scope).toBe("files:read");
    expect(routes()).toEqual([]);
  });

  it("checks the scope an argument picks, and sends nothing for a value with none", async () => {
    answers.set("POST /api/v1/c/0/archive/task/3", () => json(200, {}));
    const api = initiative().asInstallation("gapp_1").api;
    await api.archiveEntity({ path: { entity_type: "task", entity_id: 3 } });
    const error = await api.archiveEntity({ path: { entity_type: "file", entity_id: 3 } }).catch((caught) => caught);
    expect(error).toBeInstanceOf(MissingScopeError);
    expect(error.scope).toBe("files:write");
    // Initiative takes a tool plug-in's kind here from a person, not from an installation.
    await expect(
      api.archiveEntity({ path: { entity_type: "counter_group.tsjvtcm0s7gv2x", entity_id: 3 } })
    ).rejects.toThrow("entity_type is one of");
    expect(routes()).toEqual(["POST /c/0/archive/task/3"]);
  });

  it("checks the scope of each event type a subscription names before sending", async () => {
    answers.set("POST /api/v1/c/0/webhooks/subscriptions", () => json(201, { id: 1 }));
    const subscribe = (event_types: string[]) =>
      initiative()
        .asInstallation("gapp_1")
        .api.createSubscription({ body: { target_url: "https://acme.example.com/hook", event_types } });
    // projects:write reads tasks; another plug-in's event is Initiative's to decide.
    await subscribe(["tasks.updated", "plugin.acme.github.pushed"]);
    expect(routes()).toEqual(["POST /c/0/webhooks/subscriptions"]);

    const error = await subscribe(["tasks.updated", "calendar_events.created"]).catch((caught) => caught);
    expect(error).toBeInstanceOf(MissingScopeError);
    expect(error.scope).toBe("calendars:read");
    expect(routes()).toHaveLength(1);
  });

  it("checks the tool's scope for a tool plug-in's events", async () => {
    scope = "counter_group.tsjvtcm0s7gv2x:read";
    answers.set("POST /api/v1/c/0/webhooks/subscriptions", () => json(201, { id: 1 }));
    const body = { target_url: "https://acme.example.com/hook", event_types: ["counter.tsjvtcm0s7gv2x.updated"] };
    await initiative().asInstallation("gapp_1").api.createSubscription({ body });
    expect(routes()).toEqual(["POST /c/0/webhooks/subscriptions"]);

    scope = "projects:read";
    const error = await initiative().asInstallation("gapp_1").api.createSubscription({ body }).catch((caught) => caught);
    expect(error).toBeInstanceOf(MissingScopeError);
    expect(error.scope).toBe("<tool key>.tsjvtcm0s7gv2x:read");
    expect(routes()).toHaveLength(1);
  });

  it("checks the token holds one of the scopes Initiative checks per item when a call names none", async () => {
    answers.set("PATCH /api/v1/c/0/webhooks/subscriptions/1", () => json(200, { id: 1 }));
    const args = { path: { subscription_id: 1 }, body: { target_url: "https://acme.example.com/moved" } };
    await initiative().asInstallation("gapp_1").api.updateSubscription(args);
    expect(routes()).toEqual(["PATCH /c/0/webhooks/subscriptions/1"]);

    scope = "sharing:write";
    const error = await initiative().asInstallation("gapp_1").api.updateSubscription(args).catch((caught) => caught);
    expect(error).toBeInstanceOf(MissingScopeError);
    expect(error.scope.split(" ")).toContain("projects:read");
    expect(error.message).toContain("one of");
    expect(routes()).toHaveLength(1);
  });

  it("checks the scope of the tool a tool plug-in's kind is or sits in", async () => {
    scope = "counter_group.tsjvtcm0s7gv2x:write";
    answers.set("GET /api/v1/c/0/plugin-tools/counter_group.tsjvtcm0s7gv2x", () => json(200, { items: [] }));
    answers.set("POST /api/v1/c/0/plugin-tools/counter.tsjvtcm0s7gv2x", (request) => json(201, JSON.parse(request.body)));
    const api = initiative().asInstallation("gapp_1").api;
    await api.listPluginToolRows({ path: { kind: "counter_group.tsjvtcm0s7gv2x" }, query: { initiative_id: 4 } });
    await api.createPluginToolRow({ path: { kind: "counter.tsjvtcm0s7gv2x" }, body: { name: "Torches", parent_id: 9 } });
    expect(routes()).toEqual([
      "GET /c/0/plugin-tools/counter_group.tsjvtcm0s7gv2x?initiative_id=4",
      "POST /c/0/plugin-tools/counter.tsjvtcm0s7gv2x",
    ]);

    const other = await api.readPluginToolRow({ path: { kind: "deck.a7m2qx8n4tvb9c", row_id: 1 } }).catch((caught) => caught);
    expect(other).toBeInstanceOf(MissingScopeError);
    expect(other.scope).toBe("<tool key>.a7m2qx8n4tvb9c:read");

    scope = "counter_group.tsjvtcm0s7gv2x:read";
    const reading = initiative().asInstallation("gapp_1").api;
    const write = await reading
      .updatePluginToolRow({ path: { kind: "counter.tsjvtcm0s7gv2x", row_id: 2 }, body: {} })
      .catch((caught) => caught);
    expect(write).toBeInstanceOf(MissingScopeError);
    expect(write.scope).toBe("counter_group.tsjvtcm0s7gv2x:write");
    expect(routes()).toHaveLength(2);
  });

  it("takes a tool plug-in's scope for a kind the scope an argument picks has none for", async () => {
    scope = "counter_group.tsjvtcm0s7gv2x:write";
    answers.set("POST /api/v1/c/0/edit/counter.tsjvtcm0s7gv2x/bulk", () => json(200, { updated_count: 2 }));
    const body = { entity_ids: [1, 2], changes: { name: "Spent" } };
    const api = initiative().asInstallation("gapp_1").api;
    await api.editEntities({ path: { entity_type: "counter.tsjvtcm0s7gv2x" }, body });
    expect(routes()).toEqual(["POST /c/0/edit/counter.tsjvtcm0s7gv2x/bulk"]);

    const other = await api.editEntities({ path: { entity_type: "deck.a7m2qx8n4tvb9c" }, body }).catch((caught) => caught);
    expect(other).toBeInstanceOf(MissingScopeError);
    expect(other.scope).toBe("<tool key>.a7m2qx8n4tvb9c:write");
    await expect(api.editEntities({ path: { entity_type: "tag" }, body })).rejects.toThrow("entity_type is one of");

    scope = "counter_group.tsjvtcm0s7gv2x:read";
    const reading = await initiative()
      .asInstallation("gapp_1")
      .api.editEntities({ path: { entity_type: "counter.tsjvtcm0s7gv2x" }, body })
      .catch((caught) => caught);
    expect(reading).toBeInstanceOf(MissingScopeError);
    expect(reading.scope).toBe("counter_group.tsjvtcm0s7gv2x:write");
    expect(routes()).toHaveLength(1);
  });

  it("reads a tool under its read scope and steps a row under its write scope", async () => {
    scope = "counter_group.tsjvtcm0s7gv2x:read";
    answers.set("GET /api/v1/c/0/plugin-tools/counter_group.tsjvtcm0s7gv2x/declaration", () =>
      json(200, { kind: "counter_group.tsjvtcm0s7gv2x", key: "counter_group", fields: [], items: [], actions: [] })
    );
    answers.set("POST /api/v1/c/0/plugin-tools/counter.tsjvtcm0s7gv2x/2/step", (request) =>
      json(200, { id: 2, sent: JSON.parse(request.body) })
    );
    const reading = initiative().asInstallation("gapp_1").api;
    const tool = await reading.readPluginTool({ path: { kind: "counter_group.tsjvtcm0s7gv2x" } });
    expect(tool.key).toBe("counter_group");

    const refused = await reading
      .stepPluginToolRow({ path: { kind: "counter.tsjvtcm0s7gv2x", row_id: 2 }, body: { field: "count" } })
      .catch((caught) => caught);
    expect(refused).toBeInstanceOf(MissingScopeError);
    expect(refused.scope).toBe("counter_group.tsjvtcm0s7gv2x:write");
    const unheld = await reading.readPluginTool({ path: { kind: "deck.a7m2qx8n4tvb9c" } }).catch((caught) => caught);
    expect(unheld).toBeInstanceOf(MissingScopeError);
    expect(unheld.scope).toBe("<tool key>.a7m2qx8n4tvb9c:read");
    expect(routes()).toEqual(["GET /c/0/plugin-tools/counter_group.tsjvtcm0s7gv2x/declaration"]);

    scope = "counter_group.tsjvtcm0s7gv2x:write";
    const stepped = await initiative()
      .asInstallation("gapp_1")
      .api.stepPluginToolRow({ path: { kind: "counter.tsjvtcm0s7gv2x", row_id: 2 }, body: { field: "count", by: -3 } });
    expect(stepped).toMatchObject({ sent: { field: "count", by: -3 } });
    expect(routes()).toEqual([
      "GET /c/0/plugin-tools/counter_group.tsjvtcm0s7gv2x/declaration",
      "POST /c/0/plugin-tools/counter.tsjvtcm0s7gv2x/2/step",
    ]);
  });
});

describe("the installation itself", () => {
  it("reads its configuration, connections and connection tokens, reports status and emits events", async () => {
    answers.set("GET /api/v1/plugin-platform/installation/config", () =>
      json(200, {
        community_ref: "gapp_1",
        install_id: 3,
        listing_uid: "K7M2QX8N4TVB9C",
        listing_version: "1.0.0",
        enabled: true,
        config_state: "ok",
        config_state_detail: null,
        needs_config: false,
        connections: { workspace: { owner: "acme" } },
        connection_refs: { workspace: "cref_ws" },
        member_connections: [{ connection_id: "account", connection_ref: "cref_a", status: "connected", values: {} }],
      })
    );
    answers.set("GET /api/v1/plugin-platform/installation/connections", () =>
      json(200, { items: [{ connection_id: "account", connection_ref: "cref_a", status: "connected", blocked: false, account_label: "@a" }] })
    );
    answers.set("POST /api/v1/plugin-platform/installation/connections/cref_ws/token", () =>
      json(200, { access_token: "vendor-token", expires_at: 1_780_000_600 })
    );
    answers.set("POST /api/v1/plugin-platform/installation/config-status", (request) =>
      json(200, { community_ref: "gapp_1", install_id: 3, config_state: JSON.parse(request.body).state, config_state_detail: null })
    );
    answers.set("POST /api/v1/plugin-platform/installation/events", () => json(202, { status: "accepted" }));

    // A member's client reaches the installation on the installation's token.
    const client = initiative().asMember("gapp_1", "uapp_alice", { initiative: 5 });
    expect(await client.config()).toMatchObject({
      communityRef: "gapp_1",
      configState: "ok",
      connections: { workspace: { owner: "acme" } },
      connectionRefs: { workspace: "cref_ws" },
      memberConnections: [{ connectionId: "account", connectionRef: "cref_a", status: "connected" }],
    });
    expect(await client.connections()).toMatchObject([{ connectionRef: "cref_a", accountLabel: "@a" }]);
    expect(await client.connectionToken("cref_ws")).toEqual({ accessToken: "vendor-token", expiresAt: 1_780_000_600_000 });
    expect(await client.reportConfigStatus({ state: "invalid", detail: "missing_scope" })).toMatchObject({ configState: "invalid" });
    await client.emitEvent({ eventType: "plugin.acme.tracker.ticket-opened", payload: { number: 1 }, initiativeId: 5 });
    expect(JSON.parse(sent.at(-1)!.body)).toEqual({
      event_type: "plugin.acme.tracker.ticket-opened",
      payload: { number: 1 },
      initiative_id: 5,
    });

    const [form] = tokenForms();
    expect(form.get("grant_type")).toBe("client_credentials");
    expect(form.get("resource")).toBe("urn:initiative:initiative:5");
    expect(tokenForms()).toHaveLength(1);
  });

  it("reads the community's statement, verified, and null when billing has made none", async () => {
    answers.set("GET /api/v1/plugin-platform/installation/entitlement", () =>
      json(200, { statement: statement({ version: 5, values: { monthly_allowance: 30000 } }) })
    );
    const client = initiative().asInstallation("gapp_1");
    expect(await client.entitlement()).toEqual({
      communityRef: "gapp_1",
      version: 5,
      values: { monthly_allowance: 30000 },
      active: true,
      reason: null,
    });
    answers.set("GET /api/v1/plugin-platform/installation/entitlement", () => json(404, { code: "NO_ENTITLEMENT" }));
    expect(await client.entitlement()).toBeNull();
  });

  it("passes on a community billing gives no seat as inactive, with the reason", async () => {
    const client = initiative().asInstallation("gapp_1");
    answers.set("GET /api/v1/plugin-platform/installation/entitlement", () =>
      json(200, { statement: statement({ values: { active: false, reason: "term_full" } }) })
    );
    expect(await client.entitlement()).toMatchObject({ active: false, reason: "term_full" });
  });

  it("refuses a statement that does not verify, and one that is not a statement", async () => {
    const client = initiative().asInstallation("gapp_1");
    answers.set("GET /api/v1/plugin-platform/installation/entitlement", () =>
      json(200, { statement: statement({ listing_uid: "M3N4P5Q6R7S8T9" }) })
    );
    await expect(client.entitlement()).rejects.toMatchObject({ name: "EntitlementStatementError", reason: "listing" });
    answers.set("GET /api/v1/plugin-platform/installation/entitlement", () =>
      json(200, { statement: statement({ sub: "gapp_2" }) })
    );
    await expect(client.entitlement()).rejects.toMatchObject({ name: "EntitlementStatementError", reason: "community" });
    answers.set("GET /api/v1/plugin-platform/installation/entitlement", () => json(200, { version: 4, values: {} }));
    await expect(client.entitlement()).rejects.toBeInstanceOf(EntitlementStatementError);
  });

  it("refuses every statement under no issuer key, and cannot read one without a checker", async () => {
    answers.set("GET /api/v1/plugin-platform/installation/entitlement", () => json(200, { statement: statement() }));
    const keyless = new EntitlementStatements({ listingUid: TRACKER_UID, issuerKeyPem: null, warn: () => {} });
    await expect(initiative({ entitlements: keyless }).asInstallation("gapp_1").entitlement()).rejects.toMatchObject({
      reason: "no-key",
    });
    await expect(initiative({}).asInstallation("gapp_1").entitlement()).rejects.toBeInstanceOf(TypeError);
  });

  it("reads, writes and finds the plug-in's properties on items and on its install, on the installation's token", async () => {
    answers.set("GET /api/v1/plugin-platform/installation/properties", (request) =>
      new URL(request.url).searchParams.get("entity_type") === "plugin"
        ? json(200, { items: [{ entity_type: "plugin", values: { synced: true } }] })
        : json(200, { items: [{ entity_type: "task", entity_id: 7, values: { "demo.opened": 3 } }] })
    );
    answers.set("PUT /api/v1/plugin-platform/installation/properties", (request) => json(200, { values: { "demo.opened": 4 }, echoed: JSON.parse(request.body) }));
    answers.set("GET /api/v1/plugin-platform/installation/properties/lookup", () => json(200, { items: [{ entity_type: "task", entity_id: 7 }] }));
    const { properties } = initiative().asMember("gapp_1", "uapp_alice", { initiative: 5 });

    expect(await properties.get("task", [7, 8])).toEqual({ 7: { "demo.opened": 3 } });
    expect(await properties.set("task", 7, { "demo.opened": 4, "demo.link": null })).toEqual({ "demo.opened": 4 });
    expect(await properties.find("demo.ref", "abc 1")).toEqual([{ type: "task", id: 7 }]);
    expect(await properties.install.get()).toEqual({ synced: true });
    await properties.install.set({ synced: null });
    expect(await properties.get("task", [])).toEqual({});

    const calls = sent.filter((one) => one.url !== TOKEN_URL);
    expect(calls.map((one) => `${one.method} ${one.url.slice(BASE.length)}`)).toEqual([
      "GET /plugin-platform/installation/properties?entity_type=task&entity_ids=7&entity_ids=8",
      "PUT /plugin-platform/installation/properties",
      "GET /plugin-platform/installation/properties/lookup?key=demo.ref&value=abc+1",
      "GET /plugin-platform/installation/properties?entity_type=plugin",
      "PUT /plugin-platform/installation/properties",
    ]);
    expect(JSON.parse(calls[1].body)).toEqual({ entity_type: "task", entity_id: 7, values: { "demo.opened": 4, "demo.link": null } });
    expect(JSON.parse(calls[4].body)).toEqual({ entity_type: "plugin", values: { synced: null } });
    const [form] = tokenForms();
    expect(form.get("grant_type")).toBe("client_credentials");
    expect(form.get("resource")).toBe("urn:initiative:initiative:5");
    expect(tokenForms()).toHaveLength(1);
  });

  it("asks a member for consent on the installation's token", async () => {
    answers.set("POST /api/v1/plugin-platform/consent-requests", (request) => json(201, JSON.parse(request.body)));
    const answer = await initiative()
      .asInstallation("gapp_1")
      .requestConsent({ member: "uapp_alice", purpose: "node-7", label: "Comment as you", access: "read_write" });
    expect(answer).toEqual({ member: "uapp_alice", label: "Comment as you", access: "read_write", purpose: "node-7" });
  });

  it("lists every installation, following the pages to the end", async () => {
    answers.set("GET /api/v1/plugin-platform/installations", (request) =>
      new URL(request.url).searchParams.get("page") === "2"
        ? json(200, { items: [{ installation: "gapp_2", active: false }] })
        : json(200, { items: [{ installation: "gapp_1", active: true }] }, { Link: '</api/v1/plugin-platform/installations?page=2>; rel="next"' })
    );
    expect(await initiative().installations()).toEqual([
      { installation: "gapp_1", active: true },
      { installation: "gapp_2", active: false },
    ]);
    const [form] = tokenForms();
    expect(form.get("installation")).toBeNull();
  });

  it("does not follow a next page to another origin", async () => {
    answers.set("GET /api/v1/plugin-platform/installations", () =>
      json(200, { items: [{ installation: "gapp_1", active: true }] }, {
        Link: '<https://elsewhere.example/api/v1/plugin-platform/installations?page=2>; rel="next"',
      })
    );
    const error = await initiative().installations().catch((caught) => caught);
    expect(error).toBeInstanceOf(InitiativeApiError);
    expect(sent.some((one) => one.url.startsWith("https://elsewhere.example"))).toBe(false);
  });
});

describe("backup parts", () => {
  const PART = `${BASE}/plugin-api/backup-parts/bpart_1`;
  const restore = {
    download: { url: PART, token: "download-token" },
    id_map: { url: `${PART}/id-map` },
    report: { url: `${PART}/report` },
  };
  const map = {
    initiatives: { "4": 12 },
    members: { uref_alice: "uref_ada", uref_bob: null },
    items: { task: { "30": 51 }, file: { "2": 6 } },
  };
  let calls: Request[];
  let answer: (request: Request) => Response;

  beforeEach(() => {
    calls = [];
    answer = () => new Response(null, { status: 204 });
  });

  const partFetch = (async (input: string | URL | Request, init?: RequestInit) => {
    const request = new Request(input, init);
    calls.push(request);
    return answer(request);
  }) as typeof fetch;

  const bytes = (text: string) =>
    new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(text));
        controller.close();
      },
    });

  it("streams a part to its address on its own token, with its format and schema version", async () => {
    await uploadBackupPart({ url: PART, token: "upload-token" }, bytes("rows"), { format: "hoard-rows", schemaVersion: 3, fetch: partFetch });
    const [request] = calls;
    // A part's bytes go only to the address the hook gave.
    expect([request.method, request.url, request.redirect]).toEqual(["PUT", PART, "error"]);
    expect(Object.fromEntries(request.headers)).toMatchObject({
      authorization: "Bearer upload-token",
      "content-type": "application/octet-stream",
      "initiative-part-format": "hoard-rows",
      "initiative-part-schema-version": "3",
    });
    expect(await request.text()).toBe("rows");
  });

  const refusals: Array<[number, unknown, string]> = [
    [409, { code: "PART_CLOSED", detail: "Already uploaded" }, "the part was already uploaded (409) PART_CLOSED: Already uploaded"],
    [413, null, "the part is over the backup's upload limit (413)"],
    [401, { code: "PART_TOKEN_EXPIRED" }, "Initiative answered 401 PART_TOKEN_EXPIRED"],
    [200, {}, "Initiative answered 200"],
  ];
  for (const [status, body, says] of refusals) {
    it(`says why an upload answered ${status} was not stored`, async () => {
      answer = () => (body === null ? new Response(null, { status }) : json(status, body));
      const upload = uploadBackupPart({ url: PART, token: "t" }, "rows", { format: "hoard-rows", schemaVersion: 1, fetch: partFetch });
      await expect(upload).rejects.toThrow(BackupPartError);
      await expect(upload).rejects.toMatchObject({ status, message: says });
      await expect(upload).rejects.toBeInstanceOf(InitiativeApiError);
    });
  }

  it("refuses a format or schema version Initiative would not take, before sending", async () => {
    for (const [format, schemaVersion] of [["", 1], ["x".repeat(65), 1], ["hoard-rows", 1.5]] as const) {
      await expect(uploadBackupPart({ url: PART, token: "t" }, "rows", { format, schemaVersion, fetch: partFetch })).rejects.toThrow(TypeError);
    }
    expect(calls).toHaveLength(0);
  });

  it("reads a restored part and its id map, and reports, all on the restore's token", async () => {
    answer = (request) => {
      if (request.url === PART) return new Response("rows", { headers: { "Content-Type": "application/octet-stream" } });
      if (request.url === restore.id_map.url) return json(200, map);
      return new Response(null, { status: 204 });
    };
    expect(await (await fetchRestorePart(restore, { fetch: partFetch })).text()).toBe("rows");
    expect(await fetchIdMap(restore, { fetch: partFetch })).toEqual(map);
    await reportRestore(restore, { status: "done" }, { fetch: partFetch });
    await reportRestore(restore, { status: "failed", detail: "\u{1D538}".repeat(600) }, { fetch: partFetch });
    expect(calls.map((request) => [request.method, request.url, request.headers.get("authorization")])).toEqual([
      ["GET", PART, "Bearer download-token"],
      ["GET", restore.id_map.url, "Bearer download-token"],
      ["POST", restore.report.url, "Bearer download-token"],
      ["POST", restore.report.url, "Bearer download-token"],
    ]);
    expect(calls[2].headers.get("content-type")).toBe("application/json");
    expect(await calls[2].json()).toEqual({ status: "done" });
    // Cut to 500 characters, never through one.
    expect(await calls[3].json()).toEqual({ status: "failed", detail: "\u{1D538}".repeat(500) });
  });

  it("says why a download, an id map or a report was refused, and refuses an id map that is not one, user ids among them", async () => {
    answer = () => json(401, { code: "PART_TOKEN_EXPIRED" });
    await expect(fetchRestorePart(restore, { fetch: partFetch })).rejects.toMatchObject({ name: "BackupPartError", status: 401 });
    await expect(fetchIdMap(restore, { fetch: partFetch })).rejects.toMatchObject({ status: 401 });
    await expect(reportRestore(restore, { status: "done" }, { fetch: partFetch })).rejects.toMatchObject({ status: 401 });
    for (const notOne of [{ initiatives: {} }, { ...map, members: { uref_alice: 9 } }]) {
      answer = () => json(200, notOne);
      await expect(fetchIdMap(restore, { fetch: partFetch })).rejects.toThrow(BackupPartError);
    }
  });
});
