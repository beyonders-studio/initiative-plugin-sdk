# initiative-plugin-sdk

Build a plug-in for [Initiative](https://github.com/beyonders-studio/initiative): a
service that reads and writes a community's content, answers Initiative's
calls, and draws tiles on its dashboards.

A plug-in is its logic. You write one typed definition of its endpoints, hooks,
schedules, widgets and listing; the SDK serves it, verifies Initiative's calls,
holds its tokens, and builds its manifest.

| Import | Holds |
|---|---|
| `initiative-plugin-sdk/manifest` | `definePlugin`, `defineEndpoint`, the contract's types, `validateManifest`, `pluginApiCompatible` |
| `initiative-plugin-sdk/server` | `createPlugin`, `serve`, `EndpointError` |
| `initiative-plugin-sdk/client` | `Initiative` and the `Client` it gives, acting as the community or a member; plug-in keys; a backup part's upload and restore |
| `initiative-plugin-sdk/widget` | What a widget is handed, and the scenes it returns |
| `initiative-plugin-sdk/parts` | The components a part's tree is built from: `Section`, `Stack`, `Field`, `Value`, `Text`, `Button` |
| `initiative-plugin-sdk/jsx-runtime` | JSX for a part's tree, with no React |
| `initiative-plugin-sdk/testing` | A declarative plug-in's requests, maps and writes, run against recorded vendor answers |
| `initiative-plugin-sdk/plugin-api.json` | The plug-in API contract: the OpenAPI document of every route a plug-in may call |
| bin `initiative-plugin` | `init`, `build`, `pack`, `dev`, `validate`, `keygen`, `uid`, `schema` |

Node 20 or later. Two runtime dependencies, `ajv` and `jsonata`; everything
cryptographic uses `node:crypto`. `initiative-plugin build` bundles widgets with
[esbuild](https://esbuild.github.io/), which you install beside the SDK:

```sh
npm install initiative-plugin-sdk
npm install --save-dev esbuild
```

## 1. Define the plug-in

```ts
// src/plugin.ts
import { definePlugin, defineEndpoint } from "initiative-plugin-sdk/manifest";

export const openTickets = defineEndpoint({
  direction: "read",
  label: { en: "Open tickets" },
  params: { project: { type: "string", label: { en: "Project" } } },
  returns: {
    titles: { type: "string", list: true },
    total: "int",
  },
  handler: async ({ params, installation, client }) => {
    const tickets = await lookUp(installation, params.project);
    return { result: { titles: tickets.map((ticket) => ticket.title), total: tickets.length } };
  },
});

export default definePlugin({
  publicId: "acme.tracker",
  uid: "K7M2QX8N4TVB9C", // npx initiative-plugin uid, once
  name: "Acme Tracker",
  scopes: ["projects:read", "comments:write"],
  endpoints: { "open-tickets": openTickets },
  schedules: {
    sweep: { every: "15m", run: async ({ since, installation, client }) => { /* … */ } },
  },
  widgets: {
    "open-count": {
      meta: { name: { en: "Open tickets" } },
      endpoints: ["open-tickets"],
      module: "src/widgets/open-count.ts",
      sample_data: { "open-tickets": { total: 12 } },
    },
  },
});
```

- **Types come from the definition.** An endpoint's `params` type what its
  handler is handed, and its `returns` type what the handler answers with: a
  return of the wrong type, or one the endpoint does not declare, does not
  compile. A widget or a summary naming an endpoint that is not a declared read
  does not compile either.
- **Endpoints are named by their key.** The manifest id is
  `plugin.<publicId>.<key>`, and everywhere the definition refers to an endpoint
  (a widget, a sample, a parameter's `options_from`, a bundled dashboard, an
  action) it uses the key.
- **Everything else is the contract's own shape**, from
  [`manifest.contract.json`](manifest.contract.json): `vendor`, `connections`
  (keyed by id), `webhooks`, `pages` (keyed by id),
  `dashboards`, `fields` (keyed by metadata key), `parts` and `actions` (keyed
  by id), `settings` (keyed by setting key) and `help`. The types are
  generated from the contract, so every term the contract declares has a type
  here.
- **Features follow from what is filled in.** A plug-in with widgets declares
  `widgets`, and so on.

### What a handler is handed

| | |
|---|---|
| `params` | What the caller sent, by the declared names. Initiative sends strings; an automation may send numbers and booleans as they are. |
| `installation` | The community, by the reference this plug-in knows it by. It stays the same across uninstall and reinstall, until the community erases the plug-in's data, so it is what your own rows key on. Member references hold the same way. |
| `community_status` | Where the community stands: `active`, `read_only`, `suspended`, `on_hold` or `deleted`. Anything but `active` means hold back work done on its behalf. |
| `actor` | `{ kind: "installation" }`, or `{ kind: "member", member }` when another plug-in called as one of the community's members. |
| `caller` | The plug-in that made the call through Initiative, or null for Initiative's own. |
| `initiative` | The initiative the call is confined to, or null. |
| `connections` | Connection id → the handle Initiative gives a vendor token for. |
| `viewer` | On a call one of the plug-in's actions made: the reader who ran it, by this installation's reference for them. Otherwise null. |
| `subject` | On a call one of the plug-in's actions made: the item it was run on, `{ type, id }`. Otherwise null. |
| `client` | Initiative, already acting as `actor` and narrowed to `initiative`. |
| `context` | What you gave `createPlugin` (below). |

A handler answers `{ result }`, and `actor` too when the call ran on another
credential than the call's own (a read that always uses the community's
installation, say). To refuse, throw `new EndpointError(status, code, detail)`;
anything else thrown is answered 500 and logged.

A `write` is reachable through another plug-in, as one of the actors it
declares, and only when it is `public`; or through one of the plug-in's own
actions, on an item kind the action is offered on, as the installation. The
SDK refuses anything else before the handler runs.

### Hooks

```ts
hooks: {
  after_connect: async ({ connection, actor, access_token, params, client }) => {
    const login = await vendorLogin(access_token);
    return { values: { login }, account_label: `@${login}` }; // or { refuse: true, message: { en: "…" } }
  },
  revoke: async ({ connection, access_token, refresh_token, values }) => { /* end the grant */ },
  webhook: async ({ connection, headers, body, client }) => {
    await client.emitEvent({ eventType: "plugin.acme.tracker.ticket-opened", payload: { number: 7 } });
  },
},
```

- `after_connect` runs once a connection's flow has exchanged its code, when
  the flow sets `after_connect`. When the account the person signed in with
  reaches several (an installation per organization, a site per company),
  answer `{ choices: [{ values, account_label }, …] }`: Initiative connects a
  lone choice at once, and otherwise lists the labels for the person to pick
  one, storing its values as a single answer's.
- It also runs when an admin saves a static connection without a flow that
  sets `after_connect: true` beside its `fields`, before anything is stored:
  `access_token` is null and `values` holds what they typed, secrets included.
  Check them at the vendor and answer the connection's managed values and an
  account label, or `{ refuse: true }` to store nothing. A refusal's
  `message`, by language, says what to fix, such as the permissions the
  vendor did not grant; Initiative shows it to the admin where they saved.
  This is where a plug-in makes the vendor's webhooks for the connection, with
  a secret of 32 random bytes kept in a managed `secret` field.
- A flow with an `install_url` signs the person in first, and `after_connect`
  runs with no `params.installation_id`: answer the installations they
  control as `choices`, and none sends them to the install page. Back from it,
  `after_connect` runs again with the `installation_id` the page returned.
- `revoke` runs when a connection whose flow says `revoke: "hook"` ends. A
  flow can instead have Initiative end the grant itself: `rfc7009` posts to
  `revoke_url`, and `github_grant` sends GitHub's "Delete an app authorization"
  (`DELETE` with the client's credentials and the access token) to it.
- `revoke` also runs when a connection with `after_connect: true` beside its
  `fields` is cleared or replaced, or a value it checked is not kept, with the
  `values` it held, so you can remove what you made at the vendor.
- `webhook` runs once per community for each vendor delivery Initiative
  received, checked and routed; `headers` are the vendor's `x-` headers,
  lowercased, and `body` is exactly what the vendor sent. Initiative checks a
  delivery under `webhooks.verify.secret`: one vendor value,
  `{vendor.<key>}`, or a managed `secret` field of the routed connection,
  `{<key>}`. With a connection's secret, it routes the delivery first and
  checks it under the secret of each connection its route value names. A
  delivery whose body a community already has is not handed on again.
- Each schedule's `run` is called once per community each interval, with
  `since`: when it last succeeded there, or null the first time.

A hook that throws is answered 500: a connection is then not recorded, and a
delivery or a schedule is tried again.

### The community's own hooks

Eight hooks are about the community's install rather than a connection: the
six below, and `backup` and `restore` ([Backups](#backups)). Each is
optional; a plug-in that defines none is answered 404, and Initiative stops
sending that hook.

```ts
hooks: {
  installed: async ({ installation }) => { /* a first install, or a return */ },
  uninstalled: async ({ installation }) => { /* keep what you hold: it may come back */ },
  erase: async ({ installation }) => { /* delete everything about this community */ },
  community_status: async ({ installation, status }) => { /* pause unless active */ },
  plugin_status: async ({ installation, status }) => { /* your call */ },
  entitlement: async ({ installation, version, values }) => { /* keep the newest */ },
},
```

- `installed` runs when the community installs the plug-in, and again if it
  returns after an uninstall. It comes back under the same `installation`
  and the same member references, so whatever you kept for it still fits.
- `uninstalled` runs when it removes the plug-in. Its references stand.
- `erase` runs when the community asks for the plug-in's data to be deleted,
  or is itself purged. Delete everything you hold for it. Once the hook
  answers, Initiative forgets the references, and a later install starts
  afresh under new ones. A hook that throws is asked again.
- `community_status` runs whenever the community's standing changes. The same
  value rides every call as `community_status`, so a missed hook is caught up
  on the next call.
- `plugin_status` runs whenever the plug-in's own state in the community
  changes: `active`, `read_only`, `on_hold` or `deleted`, as the deployment's
  staff or its billing service set it. What to keep, pause, archive or erase in
  each state is the plug-in's decision, and it may ignore any of them:
  Initiative manages no plug-in's data. A suspended plug-in is sent nothing at
  all, so `suspended` never arrives. Unlike `community_status`, it does not
  ride every call.
- `entitlement` carries billing's statement of what this community holds of
  the plug-in: `values`, whose keys are agreed between the plug-in and
  billing, and a `version` that rises with each statement. Statements can
  repeat or arrive out of order, so keep the highest version you have seen and
  ignore a lower one. A deployment with no billing never sends one. The SDK
  verifies each statement before your hook sees it: see
  [Entitlement statements](#entitlement-statements).

### Entitlement statements

What a community holds of a plug-in (its allowance, the packs it bought) is
decided by billing, not by Initiative. So that a compromised Initiative cannot
grant itself an entitlement, billing signs each statement with a key of its
own, Initiative stores the statement and hands it on verbatim, and your
plug-in checks billing's signature. Initiative can withhold a statement; it
cannot mint or change one.

A statement is a compact JWS. Its header is
`{"alg": "EdDSA", "typ": "initiative-entitlement+jwt", "kid": …}`, and its
claims are `{"iss": "initiative-billing", "listing_uid", "community_ref",
"version", "values", "iat"}`. It has no expiry: it holds until a higher
version replaces it. The `entitlement` hook's body, and what
`client.entitlement()` reads, are both `{"statement": "<jws>"}`.

Billing's public key reaches your plug-in from the deployment, never from
Initiative: it is the runtime fact `entitlement_issuer_key`, an SPKI PEM in
`INITIATIVE_ENTITLEMENT_ISSUER_KEY_PEM`. `initiative-plugin build` adds that
fact to the runtime of every plug-in with an `entitlement` hook, so you need
not declare it, and refuses it under any other variable name.

The SDK checks every statement, on the hook and on `client.entitlement()`, in
this order, and refuses it at the first failure:

1. the key is configured and is Ed25519; without one, every statement is
   refused, and the plug-in logs why once;
2. the header's `alg` is exactly `EdDSA` and its `typ` exactly
   `initiative-entitlement+jwt`: the header never chooses the algorithm, so
   `alg: none` or an HMAC trick goes nowhere;
3. the Ed25519 signature over the JWS signing input;
4. `iss` is `initiative-billing`, `listing_uid` is your plug-in's own `uid`,
   `version` is a whole number of one or more, and `values` is an object.

Only then is your hook called, with `version` and `values` taken from the
verified claims and nothing else in the body. A refused statement is answered
`422 {"error": "statement-refused", "detail": "<reason>"}` and never reaches
your hook; `client.entitlement()` throws `EntitlementStatementError`, whose
`reason` is one of `no-key`, `bad-key`, `malformed`, `alg`, `typ`,
`signature`, `iss`, `listing` or `claims`.

**What it does not cover.** `community_ref` is billing's own pairwise
reference for the community, which your plug-in cannot relate to the
`installation` Initiative names. Initiative still vouches for which community a
statement is for, so a compromised Initiative could at worst copy a real,
signed statement from one community onto another. That gap is accepted.

**Alerts.** The SDK counts, for the process's life:

- every statement by outcome, `applied` (verified and handed on) or
  `refused-<reason>`;
- every grant of an unlimited allowance (`monthly_allowance: null`) to a
  community whose last statement the process saw did not grant one. The memory
  is the process's own, so after a restart the first such statement counts
  again.

`entitlementMetrics()` answers them as an object, and `entitlementMetricsText()`
in the Prometheus text format, to append to what your metrics endpoint serves:
`initiative_plugin_entitlement_statements_total{outcome="…"}` and
`initiative_plugin_entitlement_unlimited_grants_total`. Alert on any
`refused-*` and on any rise in unlimited grants. Neither ever refuses a
correctly signed statement.

**If you self-host.** A deployment that runs billing mints its statement
keypair and fills `INITIATIVE_ENTITLEMENT_ISSUER_KEY_PEM` for each plug-in that
declares the fact. A deployment with no billing leaves it unset: it sends no
statements, and any that did arrive would be refused.

### Backups

A community's backup carries everything a plug-in keeps in Initiative
itself: its install's config, placements and permission rules, a tool
plug-in's rows, and the values a plug-in keeps on items. Initiative backs
those up for every plug-in, whoever publishes it. What a plug-in keeps on its
own platform, it backs up there: Initiative manages no plug-in's data.

The exception is a plug-in Initiative's publisher builds. Initiative sends
`backup` and `restore` only to those, so what they keep for a community
travels in its backup. No other plug-in is sent either hook, or told that a
backup is being made; the backup lists its own data as kept by its
publisher.

```ts
import { fetchIdMap, fetchRestorePart, reportRestore, uploadBackupPart } from "initiative-plugin-sdk/client";
import type { RestoreCall } from "initiative-plugin-sdk/manifest";

hooks: {
  backup: async ({ installation, scope, upload }) => {
    if (!(await holdsAnything(installation, scope))) return "empty";
    // Answer at once: the upload goes on after the hook has answered.
    void uploadBackupPart(upload, dump(installation, scope), { format: "tracker-rows", schemaVersion: 3 }).catch(log);
    return "upload";
  },
  restore: async (call) => {
    void restorePart(call); // accepted: the work goes on afterwards
  },
},

async function restorePart(call: RestoreCall) {
  try {
    const ids = await fetchIdMap(call);
    const part = await fetchRestorePart(call);
    await load(call.installation, part.body!, { format: call.format, schemaVersion: call.schema_version, ids });
    await reportRestore(call, { status: "done" });
  } catch (error) {
    await reportRestore(call, { status: "failed", detail: String(error) });
  }
}
```

**Backing up.**

1. While a backup runs, Initiative calls `backup` at once, rather than
   queueing it. `scope.initiative_id` is null for a backup of the whole
   community, or the id of the one initiative being backed up: hand over
   that initiative's part, or the community's.
2. The hook answers within its 5 seconds:
   - `"upload"` is answered 202: you will hand your part over;
   - `"empty"` is answered 204: you hold nothing for this backup;
   - a plug-in without the hook is answered 404, and the backup records that
     it does not take part.

   A hook that throws, or answers anything else, is answered 500, and the
   part is recorded as failed. A backup never fails because a plug-in did.
3. `uploadBackupPart(upload, body, { format, schemaVersion })` hands the
   part over before `deadline`, 30 minutes after the call. `body` is the
   part's bytes, streamed or whole; it is `PUT` to `upload.url` on
   `upload.token`, whose only right is writing this part until the deadline.
   It resolves once Initiative has stored the part, and throws
   `BackupPartError` otherwise: `status` 409 is a part already uploaded,
   since a part is taken once, and 413 a part over the backup's upload limit,
   which it counts toward. A part that has not come by the deadline is
   recorded as failed.

**Restoring.**

1. A restore installs the plug-in again where it is missing. Once `installed`
   has been delivered, Initiative queues `restore`. Accept it at once
   (answered 202) and do the work afterwards. A plug-in without the hook is
   answered 404.
2. `fetchRestorePart(call)` answers Initiative's response, whose `body`
   streams the part's bytes. `format` and `schema_version` are what you
   uploaded it with.
3. `fetchIdMap(call)` answers the map from what your part names to what the
   restore made. A restore always makes new initiatives and items, so every
   id of Initiative's that your part names goes through it:

   ```json
   {"initiatives": {"4": 12}, "members": {"uref_alice": "uref_ada", "uref_bob": null}, "items": {"task": {"30": 51}, "file": {"2": 6}}}
   ```

   Keys are old ids, as strings. `items` holds every kind of item the restore
   made, by kind (`task`, `file`, `contact`, `calendar_event`, …). Your
   plug-in knows members only by reference, so `members` maps your old
   member references to new ones, never Initiative's user ids; a member the
   restore did not bring across maps to null. A restore into another
   community reaches the plug-in under that community's `installation`.
4. `reportRestore(call, { status, detail })` says how it ended, `done` or
   `failed`; `detail` is cut to 500 characters. The restore shows the part as
   pending until then, and as failed if no report has come by `deadline`,
   24 hours after the restore.

All three take `download.token`, whose only right is reading this restore's
part and id map and making its report, until the deadline. Each throws
`BackupPartError` when Initiative refuses. A plug-in that may restart in the
meantime keeps the call's addresses and token in its own queue: they hold
until the deadline.

**What a part holds.** A part is the plug-in's own. Its format name (at most
64 characters) and its schema version are yours to choose and change, and
Initiative stores the bytes as given and hands them back unread. Put no
credentials in a part: vendor tokens, keys and secrets stay out of every
backup, and a restored plug-in's connections are made again.

### The vendor's own setup

`vendor.fields` are the values an operator gives once per deployment for the
vendor's client. When the vendor can create that client itself, `vendor.setup`
says how, and Initiative runs it from the operator's browser and writes what
the vendor answers into those fields. One kind exists, `github_app_manifest`
(GitHub's app manifest flow):

```ts
vendor: {
  fields: [
    { key: "app_id", type: "string", required: true, label: { en: "App id" } },
    { key: "private_key", type: "secret", required: true, label: { en: "Private key" } },
    // …
  ],
  setup: {
    kind: "github_app_manifest",
    app: {
      name: "Acme Tracker",
      url: "https://tracker.acme.example",
      default_permissions: { issues: "write", metadata: "read" },
      default_events: ["issues"],
    },
    values: { app_id: "id", private_key: "pem" /* , … */ },
  },
},
```

- `app` is what GitHub is asked to create: its name, its homepage (https),
  whether any account may install it (`public`, default false), and its
  permissions and events by GitHub's names. Initiative fills in the callback,
  setup, webhook and redirect URLs itself, so `app` names none.
- `values` maps each of your vendor field keys to one field of GitHub's answer:
  `id`, `slug`, `client_id`, `client_secret`, `pem` or `webhook_secret`. Each
  key must be a vendor field, each answer is written at most once, and
  `client_secret`, `pem` and `webhook_secret` go to `secret` fields.

### Checking the vendor values

An operator who types the values by hand can mix two clients' values, or
mistype a name the vendor builds addresses from, and nothing says so until a
community's connection fails. `vendor.check` is a call Initiative makes to the
vendor when the values are saved, before they are written, and the rows that
say what its answer must show:

```ts
check: {
  sign: { iss: "{vendor.app_id}", key: "{vendor.private_key}" },
  request: { method: "GET", url: "'https://api.tracker.example/app'" },
  expect: [
    {
      status: "4xx",
      holds: "false",
      fields: ["app_id", "private_key"],
      message: { en: "The vendor knows no client by this id and key." },
    },
    {
      holds: "response.body.name = vendor.app_name",
      fields: ["app_name"],
      message: { en: "The id and key belong to a client with another name." },
      shows: "response.body.name",
    },
  ],
},
```

- `request` is the call, written as a declarative plug-in's requests are:
  https, and on one of your `hosts` when you name them. Its expressions read
  `vendor`, the non-secret values being saved, by key, and `now`; secrets are
  never readable.
- `sign` has Initiative sign a JWT with one secret vendor value (`key`), issued
  by vendor values (`iss`), and put it on the request as `auth` says (default
  `Authorization: Bearer <jwt>`). Without `sign` the request carries no
  credential.
- `expect` is tried in order. A row applies to the answers its `status`
  matches (default `2xx`) and refuses one when `holds` does not answer true;
  `holds` also reads the answer as `response`. The first row that refuses
  keeps the values from being written, and the form marks its `fields`, shows
  its `message`, and shows what `shows` answers beside it. An answer no row
  refuses is accepted.
- When the vendor cannot be reached, an expression fails, or a non-2xx answer
  has no row, the values are written and the form says the check could not
  run. A check never keeps an operator from saving because the vendor is down.

The check runs when a save sets a vendor value it reads, typed on the form or
written by the vendor's setup. `validateManifest` refuses rows naming fields
the vendor block does not declare, a key that is not one secret vendor value,
an issuer naming anything but vendor values, a header that would replace the
signed JWT's, and expressions that do not parse.

### A token minted on demand

A static connection's `token` has Initiative mint its access token rather than
store one: it signs a JWT with a vendor key, posts it to the vendor's
`exchange_url`, and caches the answer until shortly before it expires.
`exchange_body` is a JSON body posted with it, such as the narrower
permissions a token is asked for:

```ts
token: {
  type: "jwt_bearer",
  exchange_url: "https://api.tracker.example/installations/{installation_id}/tokens",
  exchange_body: { permissions: { issues: "write", contents: "read" } },
  iss: "{vendor.app_id}",
  key: "{vendor.private_key}",
},
```

`exchange_url`, `iss` and every string in `exchange_body` may name a vendor
value as `{vendor.<key>}` and one of the connection's own fields as `{<key>}`;
`validateManifest` refuses a name that neither declares.

`exchange_body` may instead be an expression answering the body from
`connection` alone, the connection's own non-secret fields, managed ones
included, so the body can differ by connection: a vendor may refuse a token
request naming a permission the installation does not hold. A body that names a
vendor value stays an object. An answer that is not an object fails the token
request, so the connection cannot be used until the expression answers one.
`runExchangeBody` from `initiative-plugin-sdk/testing` answers the body
Initiative posts for a connection's `fields` and `vendor` values.

```ts
// account_type is a managed field; only an organization's installation holds "members"
exchange_body:
  '{"permissions": $merge([{"issues": "write"}, connection.account_type = "organization" ? {"members": "read"} : {}])}',
```

### Pages

A page is one of your plug-in's screens, framed by Initiative:

```ts
pages: {
  board: {
    path: "/board",
    name: { en: "Board" },
    scopes: ["initiative"],
    handler: async ({ request, handoff }) => {
      if (!handoff) return servePage(request); // the page's own files
      return startSession(handoff.viewer, handoff.initiative);
    },
  },
},
```

Initiative hands the frame a one-use handoff token. Send it from the page to
any path under the page's as `Authorization: Bearer …`: the SDK verifies it
(type, signature, audience, page, and that it was not used before) and hands the
handler `viewer`, `admin`, `initiative`, `permissions` and a `client` acting
as the installation, narrowed to that initiative.

### Sign in with Initiative

A plug-in with pages may also be opened at its own address, full-window.
People sign in there with their Initiative account and land in one of your
pages; your plug-in keeps no accounts of its own. Name the page and the path
Initiative sends them back to:

```ts
signIn: { page: "board", returnPath: "/signed-in" },
```

The return address is that path on the origin your pages are served from,
matched exactly. The flow is OpenID Connect's authorization code flow, and
`initiative.signIn` is the whole client half:

```ts
const initiative = new Initiative({ baseUrl, publicId, key });

// 1. Send the person to Initiative; keep the rest in your own session.
const { url, ...pending } = initiative.signIn.begin({ redirectUri: "https://board.example.com/signed-in" });
session.pending = pending;
return Response.redirect(url, 302);

// 2. They come back to /signed-in, having chosen where to open the page.
const signedIn = await initiative.signIn.complete(request.url, session.pending);
startSession(signedIn.claims, signedIn.refreshToken); // the handoff's claims for that place

// 3. Before signedIn.expiresAt, renew on the server.
const renewed = await initiative.signIn.refresh(refreshToken);
```

The ID token carries what a handoff carries for the place they chose (`sub`,
`community_ref`, `surface_id`, `community_admin`, `permissions`, and
`initiative_id` with `initiative_moderator` inside an initiative), and nothing
about their name, address or other communities. Its issuer is the deployment's
own address, so a
handoff is never accepted as an ID token, nor the other way round. Every
renewal asks Initiative again whether the person is still signed in there and
may still open the page in that place: an `invalid_grant` (`SignInError`) ends
your session. Another community is another sign-in.

### Where a community stands

`communitySummary` names a read whose returns say what a community has used and
is allowed. A deployment may draw them on the community's settings page, each
under its own `label`. A return with `of` is counted against another, so the two
are drawn as one measure:

```ts
returns: {
  runs_used: { type: "int", label: { en: "Runs this month" }, of: "allowance" },
  allowance: { type: "int", label: { en: "Monthly allowance" } }, // null: no ceiling
  pack_credits: { type: "int", label: { en: "Credits left" } },
  resets_on: { type: "datetime", label: { en: "Resets" } },
},
```

### Minimum age

`minimumAge` says how old somebody must be to use the plug-in, by ISO 3166-1
alpha-2 country, with `default` for every country not listed:
`{ default: 16, US: 13 }`. It is a declaration; whether a deployment enforces
it is the deployment's decision.

### Fields, parts and actions

What a plug-in adds to the views and pages of Initiative's items: tasks,
calendar events and posts
(`ITEM_KINDS`). Initiative draws all of it with its own components, so no
plug-in code runs in a reader's browser, and the community's managers place
it; a plug-in never places itself. Any plug-in may declare them, container or
declarative.

**Metadata** is what the plug-in keeps on an item or on its own install: values
by key (a lowercase letter, then lowercase letters, digits, `_` and `.`), held
by Initiative. A container writes them with its installation token
(`client.metadata`, below); for a declarative plug-in, Initiative writes them
from the plug-in's expressions ([Declarative integrations](#declarative-integrations)).
Initiative enforces its sizes: a value of at most 8192 bytes as JSON,
32 keys and 64 KiB on one item, and 256 keys and 1 MiB on the install. A
string of at most 255 characters can be found by.

**A field** says how one metadata key is shown. Initiative draws the value with
its own component for `kind` and computes its plain text itself, so a field
filters, sorts and exports with no call to the plug-in.

| `kind` | The value |
|---|---|
| `text` | a string |
| `number` | a number |
| `date` | `"YYYY-MM-DD"` |
| `datetime` | ISO 8601, with its offset |
| `link` | `{ url, text? }` |
| `badge` | `{ text, tone? }` |
| `scale` | a number from 0 to 100, or `{ value, max }` |
| `checkbox` | a boolean |
| `url` | an address, as a string |
| `currency` | a number, in the field's `currency` |
| `select` | the `value` of one of the field's `options` |
| `multi_select` | a list of them |
| `user_reference` | a person: the install's own reference for them |

A `scale` is drawn as a number, stars or a bar. Written as `{ value, max }`, it
is kept as value ÷ max × 100: `{ value: 3, max: 5 }` is 60. A
`user_reference` is the `id` Initiative gives the person wherever the plug-in
reads one, such as a task's assignees or the community's roster.

```ts
fields: {
  "demo.link": { name: { en: "Demo" }, kind: "link", on: ["task"], description: { en: "The task's demo" } },
  "demo.opened": { name: { en: "Opened" }, kind: "number", on: ["task"] },
  "demo.budget": { name: { en: "Budget" }, kind: "currency", currency: "EUR", on: ["task"] },
  "demo.stage": {
    name: { en: "Stage" },
    kind: "select",
    on: ["task"],
    options: [
      { value: "draft", label: { en: "Draft" } },
      { value: "live", label: { en: "Live" }, color: "#2f9e44" },
    ],
  },
},
```

`on` is the item kinds it is offered on; `description` is the line the view
editor's Add picker shows; `tone` is a badge's tone when its value names none
(`accent`, `positive`, `negative`, `warning`, `neutral`, `muted`). A `currency`
field names its ISO 4217 code in `currency`. A `select` or `multi_select` field
lists its `options`, up to 24, each a `value` (a letter or a digit, then up to
63 letters, digits, `_` and `-`, unique among them), a
`label` in the reader's language and an optional `color` as `#rrggbb`.

**A list field**, `list: true`, holds several values: its value is a list of
elements, each one value of the field's `kind` with a `ref` of 1 to 255
characters that tells it from the others. Any kind but `multi_select`, whose
one value is already several, may be a list. A `link` or `badge` element is the
kind's own object with its `ref`, such as `{ ref, url, text? }`; a `scale`
element is `{ ref, value, max? }`, out of 100 without `max`; every other kind's
element is `{ ref, value }`. Initiative keeps each element as a value of its
own, held to the size of one value, and finds an element by its `ref`.

**States** say what state a value is in, in the plug-in's own words: up to 4
facets, each with up to 12 keys. A value names a key of each facet it is in as
`state`, and Initiative draws one badge per facet, labelled in the reader's
language. A list element, and a `link`, `badge` or `{ value, max }` `scale`
value, carries `state` beside its other properties; any other value that
carries one is written as an element is, without the `ref`: `{ value, state }`.

```ts
fields: {
  "tracker.issues": {
    name: { en: "Issues" },
    kind: "link",
    list: true,
    on: ["task"],
    states: {
      status: {
        name: { en: "Status" },
        values: { open: { label: { en: "Open" }, tone: "positive" }, closed: { label: { en: "Closed" }, tone: "muted" } },
      },
    },
    actions: ["unlink"],
  },
},
// an element: { ref: "12", url: "https://tracker.example/issues/12", text: "#12", state: { status: "open" } }
```

A list field's `actions` are offered on each of its elements, and each is
offered on every item kind the field is. They are a declarative plug-in's: an
action run from an element reads the element's `ref` as `element`, and a
container's handler is told the item alone.

**An action** runs on one item, from a part's button, from the item's own menu
with `menu: true`, or from an element of a list field that offers it. A
container plug-in's action names one of its write endpoints: Initiative calls
it as the installation, with `viewer` and `subject` set, and the handler does
the work, usually writing metadata. A declarative plug-in's names an endpoint,
a `write`, or both, and Initiative does the work itself. Either way Initiative
then answers the reader with the item's metadata as it stands. With `confirm`,
Initiative asks first. Who may run it is a permission (see "Who may use what").

`params` names the endpoint's params Initiative asks the reader for before it
runs the action, in a form drawn from their own declarations: each one's type,
label, and `options` or `options_from`. The endpoint is sent the reader's
answers and nothing else, so every param it requires is among them.

```ts
actions: {
  "new-link": { name: { en: "New link" }, endpoint: "create-link", params: ["url"], on: ["task"], menu: true },
},
```

**A part** is a tree of Initiative's components bound to the plug-in's fields
and actions, at most 50 nodes and 4 deep. Initiative places at most 3 of a
plug-in's parts on one item.

| Component | Props | Holds nodes |
|---|---|---|
| `section` | `title?`, `collapsed?` | yes |
| `stack` | `direction?` (`row`, `column`), `gap?` (`none`, `small`, `medium`, `large`), `wrap?` | yes |
| `field` | `field`: a field's key. Its label and value. | no |
| `value` | `field`: a field's key. Its value alone. | no |
| `text` | `text`, `tone?` | no |
| `button` | `action`: an action's id; `variant?` (`primary`, `secondary`, `ghost`) | no |

Every field and action a part names must be offered on each kind in the
part's `on`. A `text` node's text may name `{item.id}`, the item's id, and
`{settings.<key>}`, one of the plug-in's [settings](#settings-and-help), which
Initiative fills in when it draws the part; `validateManifest` refuses any
other `{…}`. A tree is plain data, `{ type, props?, children? }`, or JSX
through the SDK's runtime, which the build turns into the same data:

```tsx
/** @jsxImportSource initiative-plugin-sdk */
import { Button, Field, Section, Stack, Text, Value } from "initiative-plugin-sdk/parts";

parts: {
  demo: {
    name: { en: "Demo" },
    on: ["task"],
    tree: (
      <Section title={{ en: "Demo" }}>
        <Field field="demo.link" />
        <Stack direction="row" gap="small">
          <Value field="demo.opened" />
          <Text text={{ en: "times opened" }} tone="muted" />
        </Stack>
        <Button action="new-link" />
      </Section>
    ),
  },
},
```

The pragma, or `"jsx": "react-jsx"` and `"jsxImportSource":
"initiative-plugin-sdk"` in `tsconfig.json`, selects the runtime. A fragment's
children join the node that holds it, and `null` and `false` children are left
out. `key` is JSX's own and is not passed on, which is why a field is named by
`field`.

### Settings and help

**Settings** are values the community's admins see and may change on the
install, keyed by setting key, at most 16. A part's text names one as
`{settings.<key>}`, and a declarative plug-in's expressions read them as
`settings.<key>`.

```ts
settings: {
  prefix: { type: "string", label: { en: "Reference prefix" }, unique: true, assigned: "community_name" },
},
```

A `unique` setting's value is held by no other community on the deployment for
this plug-in, and is a lowercase letter, then lowercase letters and digits, 2
to 16 characters in all (`^[a-z][a-z0-9]{1,15}$`), so a reference such as
`acme-7` reads one way. With `assigned: "community_name"`, Initiative gives it a
value when the community installs the plug-in: the letters and digits of the
community's name, in lowercase, with a short random suffix when another
community holds that value. An admin may rename it. The earlier values stay the
community's, and expressions read them as `aliases.<key>`, so a reference made
under one still resolves.

**Help** is markdown, by language tag, at most 2000 characters in each.
Initiative shows it behind a "?" on the headers of the plug-in's parts and on
its settings:

```ts
help: { en: "Links issues to tasks. Name a task's reference, such as **acme-7**, in an issue's title to link it." },
```

### Who may use what

Your plug-in never decides who uses it: the community does, with the roles it
already has. Every page, field, part, action and endpoint sits at a level and
answers to a permission there. Inside an initiative, the initiative's roles
hold it, as they hold a tool's permissions: its managers and the community's
admins always do, and its managers decide for every other role. At the
community level, the community's admins hold it, as they hold the parts of
administering the community, and a custom role on the admin rung may keep only
some.

Every plug-in has `use` at each level without declaring it. Declare more when
the community should be able to give some people a part of your plug-in and not
the rest:

```ts
permissions: [
  { id: "use", level: "initiative", name: { en: "Use the board" }, members: true },
  { id: "prices", level: "initiative", name: { en: "See prices" } },
  { id: "settings", level: "community", name: { en: "Set up the board" } },
],
fields: {
  "board.price": { name: { en: "Price" }, kind: "currency", currency: "EUR", on: ["task"], permission: "prices" },
},
```

`members` says whether a role starts with an initiative permission where nobody
in the community said otherwise; absent, only the roles the community chooses
hold it. A page names one permission for every level it renders in, so one
rendering at both names one declared at both. An endpoint naming a permission
is read only by those who hold it in the initiative it is read in. Another
plug-in calling one of your public endpoints for a member is held to that
member's permission for it, the one it names or `use`; one calling as the
community, to what the community granted it. A handoff and an ID token carry the ids the person
holds where the page was opened as `permissions`, so your pages can shape
themselves the same way.

## 2. Widgets

A widget is a module exporting `render`, typed from the endpoint it draws:

```ts
// src/widgets/open-count.ts
import type { Scene, WidgetData } from "initiative-plugin-sdk/widget";
import type { openTickets } from "../plugin.js";

export function render(data: WidgetData<typeof openTickets>): Scene {
  return { v: 1, scene: { kind: "metric", value: data.values.total ?? 0, label: "Open" } };
}
```

`data.rows` holds one entry per index across the endpoint's `list` returns,
and `data.values` its single-valued returns. `render` also receives the tile's
options and `{ locale, slots }`.

The build bundles each widget, with everything it imports, into the one script
Initiative runs in a sandbox with no network, DOM or timers, and checks the
contract's size cap. A widget imports nothing at run time.

## 3. Build

```sh
npx initiative-plugin build              # writes manifest.json
npx initiative-plugin build --check      # CI: fails if manifest.json is stale
```

`build` reads `src/plugin.ts` (`--plugin <file>` for another), bundles the widgets,
checks the result with `validateManifest`, and writes `manifest.json`. Commit
it and ship it with the plug-in: the server serves it, and refuses to start if it
no longer matches the definition.

## 4. Serve

```ts
// src/main.ts
import plugin from "./plugin.js";
import { createPlugin, serve } from "initiative-plugin-sdk/server";

serve(createPlugin(plugin));
```

`createPlugin(plugin, options)` returns a web-standard `(Request) => Promise<Response>`
handler, so the same plug-in runs on any runtime, or behind any framework, that
speaks `Request` and `Response`. `serve` runs it on `node:http`, on `PORT`
(default 8080).

| Route | |
|---|---|
| `GET /healthz`, `GET /readyz` | Answer once the process is up. |
| `GET /.well-known/jwks.json` | The plug-in's public key. |
| `GET /.well-known/initiative-plugin.json` | The manifest document: the manifest with the plug-in's id, uid and name. |
| `GET, POST /v1/endpoints` | What the plug-in declares; Initiative's endpoint calls, on a context token. |
| `POST /v1/hooks/{name}` | Initiative's hook calls, on a lifecycle token for that hook. |
| a page's path | The page's handler. |

Every call's token is an EdDSA JWT, verified against the deployment's JWKS.
The key set is cached for five minutes, and fetched again for a key it does not
know or a signature none of its keys verifies, but never sooner than 30 seconds
after the last fetch; a fetch that fails keeps the set already held. A token
naming no key, from a deployment configured without a key id, is checked
against every key published. Only the set's Ed25519 keys are read, and a token
signed any other way (RS256, ES256, `none`) is refused. Each kind carries its
own `typ` (`initiative-context+jwt` on endpoint and hook calls,
`initiative-handoff+jwt` on a page handoff), and each path takes only its own
kind. `exp` and `iat` are allowed 30 seconds of clock skew. Bodies are capped
at 5 MiB. A refusal answers `{ "error": code, "detail": sentence }`.

**Each token is taken once.** Initiative signs a fresh token for every call,
every retry and every page it opens, so the server records each token's `jti`
as it takes it, until five minutes past its expiry, and refuses one it has
seen. The record is this process's own by default; a plug-in run as more
than one replica gives them one they share as `spentTokens`, any object with
`spend(jti, until)` that records a `jti` and answers whether it was new, in
one step, such as a table with a unique `jti`.

| Option | Default | |
|---|---|---|
| `baseUrl` | `INITIATIVE_BASE_URL` | Initiative's API as the plug-in reaches it, such as `http://initiative:8173/api/v1`. |
| `publicBaseUrl` | `INITIATIVE_PUBLIC_BASE_URL`, else `baseUrl` | Initiative's API at its public address, such as `https://initiative.example.com/api/v1`, when `baseUrl` is another. Initiative takes the plug-in's assertions only when they are addressed to its public token endpoint, and Sign in with Initiative sends people there. In a listing's `runtime`, map it from the `app_api_public` fact. |
| `spentTokens` | this process's own | Where the tokens the plug-in has taken are recorded. Give replicas one they share. |
| `key` | `INITIATIVE_PLUGIN_PRIVATE_KEY`, `INITIATIVE_PLUGIN_KEY_ID` | The plug-in's key: PEM, PEM with literal `\n`, or base64 of the PEM, and the `kid` it is registered under (default: its RFC 7638 thumbprint). |
| `dataDir` | `INITIATIVE_PLUGIN_DATA_DIR`, else `data` | With no key given, one is generated on first start and kept here as `plugin-key.pem`. Replicas must share it, or be given the same key: Initiative reads the plug-in's keys from whichever replica answers. |
| `manifest` | `manifest.json` | The built manifest. |
| `context` | | Handed to every handler as `context`. |
| `fetch`, `now`, `log`, `env` | | For tests and other runtimes. |

**The plug-in's key.** With no key given, the plug-in generates an Ed25519 key the first
time it starts, keeps it, and serves its public half at
`/.well-known/jwks.json`. The deployment running it registers that JWKS with
Initiative, beside where the plug-in runs, in its `PLUGIN_SERVICES_CONFIG` entry or
under **Settings → Platform → Integrations → Plug-in services**. At every start
the plug-in logs each key it serves:

```text
plug-in key fingerprint: <thumbprint> (kid <kid>)
```

The fingerprint is the key's RFC 7638 SHA-256 thumbprint, base64url without
padding, the value Initiative shows when the operator connects the plug-in, so the
two can be compared. `jwkThumbprint` from `initiative-plugin-sdk/client` computes
it for a JWKS entry. To bring your own key:

```sh
npx initiative-plugin keygen --out ./secrets
```

`private-key.pem` (mode 0600) stays with the plug-in; `jwks.json` is its public
half. To rotate, publish a JWKS holding both keys, switch the plug-in to the new
one, then drop the old entry.

Every plug-in key is Ed25519, signing EdDSA, as is the deployment's own key. Its signatures are deterministic,
so there is no per-signature nonce whose reuse or bias would give the key away.
`loadPrivateKey` refuses any other kind of key. A deployment that runs the
plug-in from its package mints the key for it.

**Context.** Your own services reach handlers as `context`. Say what it holds
once:

```ts
declare module "initiative-plugin-sdk/manifest" {
  interface PluginContext {
    tracker: TrackerClient;
  }
}

serve(createPlugin(plugin, { context: { tracker: new TrackerClient() } }));
```

## 5. Call Initiative

A handler's `client` already acts for its call. Outside a call, make one:

```ts
import { Initiative, loadPrivateKey } from "initiative-plugin-sdk/client";

const initiative = new Initiative({
  baseUrl: "https://initiative.example.com/api/v1",
  publicId: "acme.tracker",
  key: loadPrivateKey(pem, "plugin-1"),
});

for (const { installation, active } of await initiative.installations()) {
  if (!active) continue; // paused: keep what you hold for it
  const client = initiative.asInstallation(installation);
  const { items } = await client.api.listProjects({ query: { initiative_id: 12 } });
}
```

An `Initiative` made by hand reads `client.entitlement()` only when it is given
something to check statements with: `entitlements: new EntitlementStatements({
listingUid: plugin.uid })`, which reads billing's key from
`INITIATIVE_ENTITLEMENT_ISSUER_KEY_PEM`. The server's own client has one.

- `asInstallation(installation, { initiative, scopes })` acts as the community,
  optionally narrowed to one initiative the plug-in is placed in and fewer scopes.
- `asMember(installation, member, { purpose, initiative })` acts for one
  member, within what they consented to (`client.requestConsent(…)`);
  `ConsentRequiredError` says they have not.
- `client.api` has a typed method for every route Initiative's plug-in API
  describes, named after the route's operation id in camel case. A call takes
  its arguments by where they go, and answers the route's typed response:

  ```ts
  const task = await client.api.updateTask({ path: { task_id: 7 }, body: { title: "Ship it" } });
  await client.api.archiveEntity({ path: { entity_type: "file", entity_id: 3 } });
  ```

  No call is sent unless the token holds the scope it needs: the route's own,
  the one its argument picks (`archiveEntity` on a `file` needs
  `files:write`), the scope of the tool a tool plug-in's kind names, or, where
  Initiative checks each item, at least one of them, a tool plug-in's scope
  among them. `MissingScopeError` names
  the scope instead. Writing implies reading.

  A tool plug-in's tool ([Declaring a tool](#declaring-a-tool)) is served by
  one set of routes, `/plugin-tools/{kind}`, for every tool plug-in. A kind is
  a table of the tool: the tool's key, `.`, and its plug-in's uid in lower
  case, so Counters' groups are `counter_group.tsjvtcm0s7gv2x` and the counters
  in them `counter.tsjvtcm0s7gv2x`. The tool's rows and its items' share each
  route:

  | Method | Route | Does | Needs |
  |---|---|---|---|
  | `readPluginTool` | `GET /plugin-tools/{kind}` | The tool as it declares it, by its kind or an item's: its names, the fields of its rows and of each item with their kinds and options, which item sits under which, and its actions with the fields they ask for. | `<tool kind>:read` |
  | `listPluginToolRows` | `GET /plugin-tools/{kind}/` | A page of the tool's rows in an initiative (`initiative_id`), or of an item's under the row it sits in (`parent_id`). | `<tool kind>:read` |
  | `createPluginToolRow` | `POST /plugin-tools/{kind}/` | A new row there, its `fields` by key and its `people` by reference. A field left out starts at its default. | `<tool kind>:write` |
  | `readPluginToolRow` | `GET /plugin-tools/{kind}/{row_id}` | One row. | `<tool kind>:read` |
  | `updatePluginToolRow` | `PATCH /plugin-tools/{kind}/{row_id}` | Changes what is sent. | `<tool kind>:write` |
  | `duplicatePluginToolRow` | `POST /plugin-tools/{kind}/{row_id}/duplicate` | A copy of a row with the items under it. | `<tool kind>:write` |
  | `stepPluginToolRow` | `POST /plugin-tools/{kind}/{row_id}/step` | Moves one counter field of a row, named by its key: by `by`, signed, or by the field's own step, up or `down`, held within its bounds. Two steps landing together each count. Answers the row. | `<tool kind>:write` |
  | `runPluginToolAction` | `POST /plugin-tools/{kind}/{row_id}/actions/{action_id}` | Runs one of the tool's actions, with its `params` as `fields` and `people`. | `<tool kind>:write` |

  The scope is the tool's, for its items too: `counter_group.tsjvtcm0s7gv2x:read`
  lists counters. Each value is held to its field's declaration, as a
  person's edit is. Trash, archive, comments, tags, links and sharing are the
  routes every tool shares. A change signal on `/plugin-tools/{kind}/{row_id}/ws`
  is a person's, for Initiative's own pages: it takes a person's session, not
  a plug-in's token, and is not part of the plug-in API.

  ```ts
  const kind = "counter.tsjvtcm0s7gv2x";
  const { items } = await client.api.listPluginToolRows({ path: { kind }, query: { parent_id: 9 } });
  await client.api.updatePluginToolRow({ path: { kind, row_id: items[0].id }, body: { fields: { count: 3 } } });
  await client.api.stepPluginToolRow({ path: { kind, row_id: items[0].id }, body: { field: "count", down: true } });
  ```

  A tool plug-in's rows send webhook events like any tool's, named by kind:
  `<kind>.created`, `<kind>.updated` and `<kind>.deleted`, for the tool's
  rows and each item's (`counter.tsjvtcm0s7gv2x.updated`). A subscription
  (`createSubscription`) needs the tool's read scope for each,
  `<tool kind>:read`, for its items' events too. Archiving or unarchiving a
  row arrives as `updated`, with `archived_at` in its `changed`; moving one to
  the trash arrives as `deleted`, and restoring it as `created`. An event
  names what changed, never a value: read the row back for its fields.

  `client.api` is generated from the plug-in API contract this SDK publishes
  ([The plug-in API contract](#the-plug-in-api-contract)), so it changes as
  the contract does: a minor release adds routes and fields, and only a major
  release removes or changes one.
  `PluginApiSchemas["TaskRead"]` names a schema's type.
- `client.request(method, path, { scope, body })` calls a community route (the
  path after `/c/{community}`) by hand, with the same scope check.
- `client.callPlugin(publicId, endpointId, params)` calls another plug-in's public
  endpoint through Initiative. It needs `plugins:<publicId>` among the plug-in's
  scopes, granted by the community. A plug-in that uses whichever plug-ins a
  community lets it sets `callsPlugins: true` (the manifest's
  `service.calls_plugins`) instead of naming each: a community that installs
  another plug-in is asked there whether this one may use it, which grants the
  scope.
- `client.metadata`, the plug-in's metadata, always on the installation's
  token: `get(itemKind, ids)` answers each item's values by id;
  `set(itemKind, id, values)` writes some of one item's values, a null
  removing its key, and answers them as they now stand; `find(key, value)`
  answers the items holding `value` under `key`, as `{ type, id }`.
  `metadata.install.get()` and `metadata.install.set(values)` do the same for
  the install's own values.
- The installation itself, on any installation token: `client.config()`,
  `client.connections()`, `client.connectionToken(ref)` for a usable vendor
  token, `client.reportConfigStatus({ state, detail })`, and
  `client.emitEvent({ eventType, payload, initiativeId })`.
- What the community holds of the plug-in: `client.entitlement()` reads the
  statement the `entitlement` hook delivers, verified the same way, or null
  when there is none.
- The community's credits, for a plug-in whose listing may spend them:
  `client.credits()` reads where the community stands: its `status` (work
  that spends starts only while it is `active`), whether the statement held
  for this install is active (`statementActive`), the monthly `allowance`,
  what this month has `used` of it, the `extrasLeft`, what is `remaining`, and
  the credits per unit of each meter (`rates`), so work can be counted before
  it is done. An unlimited allowance reads as a null `allowance` and
  `remaining`. `client.spendCredits({ key, units })` spends them on work
  already done, as whole units by meter, and answers the spend in `credits`
  (rounded up to a whole credit), what covered it (`fromAllowance`,
  `fromExtras`, and `uncovered` for what neither did) and what is `remaining`
  after it. The same `key` again answers the first spend and spends nothing
  more, so retrying a spend is harmless. Both refuse a plug-in whose listing
  may not spend credits with `CREDITS_NOT_ALLOWED`, and a spend refuses a
  meter its listing's terms don't name with `METER_NOT_ALLOWED`.

The plug-in authenticates with its key (`private_key_jwt`, RFC 7523), in an
assertion addressed to Initiative's public token endpoint (`publicBaseUrl`).
Tokens are opaque; the client caches each until shortly before it expires,
shares one request between concurrent callers, and sends a call answered 401
once more on a fresh token. Every request gives up after 10 seconds
(`timeoutMs`).

A refusal stays a refusal however often it is tried; Initiative not answering
may pass:

| Error | When | |
|---|---|---|
| `InitiativeAuthError` | the token endpoint refused (`invalid_grant`, `invalid_target`, `invalid_client`, …) | The plug-in was uninstalled, or removed from that initiative: stop, don't retry. `ConsentRequiredError` is the member's consent. |
| `InitiativeApiError` | the API answered with an error status, with Initiative's `detail` | `retryable` is true for 408, 429 and 5xx. |
| `InitiativeUnavailableError` | the request failed or timed out, or the token endpoint answered 408, 429 or 5xx, or an error naming no OAuth error | Try again later. `status` is null when there was no answer. |

## 6. Publish

Initiative installs plug-ins from signed registries. A listing names the plug-in, its
versions, the container image each runs (pinned by digest) and the most it may
ever be granted. It names no keys: each deployment runs its own copy of the
image and registers the key that copy signs with. Declare it in the definition:

```ts
listing: {
  publisher: "acme",
  summary: "Your tracker's tickets on a dashboard and in your automations.",
  description: "…",
  avatar: "assets/avatar.png",
  images: [{ path: "assets/board.png", alt: "Open tickets on a dashboard" }],
  version: "1.2.0",
  minAppVersion: "0.72.0",
  releaseNotes: "…",
  image: "ghcr.io/acme/tracker@sha256:…",
  compose: {
    service: `tracker:
  image: \${IMAGE}
  environment:
    INITIATIVE_URL: \${INITIATIVE_URL}
  volumes: [tracker-keys:/data]`,
    baseUrl: "http://tracker:8080",
  },
},
```

A declarative plug-in's listing names no `image`, `compose` or `runtime`, since
Initiative makes its calls itself, and a tool plug-in's names none of those and
no `scopeCeiling` either, since it runs no code: its registration is
`{"kind": "tool"}`.

`images` is optional: the screenshots on the listing page, in order, at most
12. Each is a PNG, JPEG, WebP, GIF, AVIF or SVG file with `alt` text of 1 to
300 characters for someone who cannot see it, and a file name of its own (the
avatar sits beside them in the registry source). The registry signs each one
by its digest, as it does the avatar. `pack` leaves them out: a deployment's
own listing upload takes only the avatar.

`compose` is optional: the Docker Compose service an operator copies to run
your image beside Initiative, which Initiative shows on the plug-in's settings
page. `service` is the fragment, YAML text of at most 4096 characters, with two
placeholders Initiative fills: `${IMAGE}` (`image`, pinned by its digest) and
`${INITIATIVE_URL}` (the deployment's public address). Any other `${…}` fails
the build, so a misspelt placeholder cannot ship. `baseUrl` is where the
service answers on the Compose network, an http or https URL of at most 512
characters; Initiative pre-fills the deployment's base URL with it.

`runtime` is optional too, and is for a plug-in a deployment runs for its
operator from a reviewed package. It says what the container needs, so the
deployment can run it with no code of its own:

```ts
runtime: {
  name: "tracker",
  port: 8080,
  health: { ready: "/readyz", live: "/healthz" },
  facts: { INITIATIVE_API_URL: "app_api_internal" },
  settings: [{ env: "TRACKER_MODE", required: true }],
  signingKey: { env: "TRACKER_PRIVATE_KEY_PEM" },
  database: {
    roles: [{ id: "owner", login: "tracker_owner", env: "DATABASE_URL" }],
    provisionSql: "/app/provision.sql",
  },
},
```

It holds nothing that raises a privilege. Resources, network rules, hostnames
and every key and password stay the deployment's:

- `facts` come from a fixed list: `app_url`, `app_origin`, `app_api_public`,
  `app_api_internal`, `page_origin`, `port` and `entitlement_issuer_key`
  (billing's statement key, added for you with an `entitlement` hook; see
  [Entitlement statements](#entitlement-statements)). There is no other
  channel to Initiative's own services: billing reaches a plug-in only through
  Initiative.
- `settings` are names the operator fills.
- `secrets` are generated by the deployment and kept.

The public registry refuses a listing that carries a runtime.

`minAppVersion` is the oldest Initiative release a version runs on. Beside it,
the definition's `minPluginApi` (the manifest's `min_plugin_api`) is the
oldest [plug-in API contract](#the-plug-in-api-contract) the plug-in calls, as
`"MAJOR.MINOR"`: the SDK version its `client.api` was written against.

```ts
definePlugin({ publicId: "acme.tracker", /* … */ minPluginApi: "4.1" });
```

A deployment serving contract `4.3.2` runs it; one serving `4.0.5` or `5.0.0`
does not. Leave it out and the plug-in makes no claim: it is offered on any
contract, as listings written before the field were.

`availability` says which communities may use a version:

| | |
|---|---|
| `"none"` | Every community. The default. |
| `"beta"` | Only the communities the deployment's owner picks. |
| `"operations"` | Only the deployment's operations community. |

```ts
definePlugin({ publicId: "acme.tracker", /* … */ availability: "beta" });
```

It is the plug-in's own declaration, in its manifest rather than its listing,
and like every manifest field it is per version: a release that leaves it out
declares `"none"`. While a version is `"beta"`, the deployment's owner picks
which communities may use it.

```sh
npx initiative-plugin build --registry ../registry/sources
```

writes the plug-in's registry source under `<publisher>/<uid>/`: `listing.json`,
this version's `<version>/manifest.json` and the avatar. It is written only
while `listing.version` is the package's own version: between releases the
package runs ahead of its listing, and a new version is listed at its release,
with its image's digest. The registry's CI checks and signs what is merged.

Before anything is written, `listing.json` is held to the registry's own
schema, which this package carries as `schemas/registry-listing.json`. The
build's other listing checks speak in your definition's terms (`baseUrl`,
`scopeCeiling`); this one reads the file the registry will read, so a listing
the registry would refuse when a package pins it (a scope it does not
recognise, a field it requires) fails the build instead, with each problem at
its place in the file, such as
`listing.json/registration/scope_ceiling/1: must match pattern …`, and
nothing is written. It runs between releases too, while the listing is not
written, so the plug-in's own CI finds the problem before its release does.

A plug-in written in another language builds its manifest itself and hands the
SDK a JSON file in place of `src/plugin.ts`: its `publicId`, `uid` and `name`,
its `manifest`, and its `listing` as declared above. The manifest is checked as
a definition's is, and the listing states the version it lists:

```sh
npx initiative-plugin build --manifest plugin.json --registry ../registry/sources
npx initiative-plugin pack --manifest plugin.json
```

A self-hosted deployment can also publish a plug-in that is in no registry, from
its listing file: see [A private plug-in](#a-private-plug-in).

## Declarative integrations

A plug-in that only calls a vendor's API and reshapes the answer needs no
container. Name the `hosts` it calls and give each endpoint a `request` and a
`map` in place of a handler: Initiative makes the call with the connection's
credential, and maps the answer itself. The plug-in has no `service` block, no
image and nothing to run, and its listing registers it as `declarative`. It
may still keep values on Initiative's items, which its webhook events,
schedules and actions write and its fields and parts show.

```ts
// src/plugin.ts
import { definePlugin, defineEndpoint } from "initiative-plugin-sdk/manifest";

export const openIssues = defineEndpoint({
  direction: "read",
  label: { en: "Open issues" },
  params: { repo: { type: "string", label: { en: "Repository" }, required: true } },
  requires: { all_of: ["account"] },
  returns: { titles: { type: "string", list: true }, total: "int" },
  request: {
    method: "GET",
    url: '"https://api.tracker.example/repos/" & params.repo & "/issues"',
    query: { state: '"open"' },
    connection: "account",
  },
  map: '{"titles": response.body.title[], "total": $count(response.body)}',
});

export default definePlugin({
  publicId: "acme.tracker",
  uid: "K7M2QX8N4TVB9C",
  name: "Acme Tracker",
  hosts: ["api.tracker.example"],
  connections: {
    account: {
      scope: "interactive",
      label: { en: "Your account" },
      fields: [],
      flow: {
        type: "oauth2",
        authorize_url: "https://tracker.example/oauth/authorize",
        token_url: "https://tracker.example/oauth/token",
        client_id: "{vendor.client_id}",
      },
    },
  },
  vendor: { fields: [{ key: "client_id", type: "string", required: true, label: { en: "Client id" } }] },
  endpoints: { "open-issues": openIssues },
  listing: { publisher: "acme", summary: "Your tracker's issues.", avatar: "assets/avatar.png", version: "1.0.0" },
});
```

```ts
// test/open-issues.test.ts
import { expect, it } from "vitest";
import { runEndpoint } from "initiative-plugin-sdk/testing";
import plugin from "../src/plugin.js";
import issues from "./fixtures/issues.json" with { type: "json" };

it("lists a repository's open issues", async () => {
  const run = await runEndpoint(plugin, "open-issues", {
    params: { repo: "acme/web" },
    now: "2026-10-01T12:00:00Z",
    responses: [{ status: 200, body: issues }],
  });
  expect(run.requests).toEqual([
    {
      method: "GET",
      url: "https://api.tracker.example/repos/acme/web/issues?state=open",
      headers: {},
      connection: "account",
    },
  ]);
  expect(run).toMatchObject({ result: { titles: ["Broken build"], total: 1 } });
});
```

- **Every expression is [JSONata](https://jsonata.org)**, standard, with no
  functions added: the URL, each query parameter and header, the body or a
  GraphQL request's `variables`, and the map. An expression reads `params`,
  `connection` (the non-secret fields of the connection its request names),
  `connections` (on an endpoint, each connection its `requires` names that the
  call has, by id: `connections.workspace.owner`), `now`, and once a call has
  been answered `response` (`status`, `headers`, `body`). Every expression
  also reads `settings`, the install's [settings](#settings-and-help) by key,
  and `aliases`, each unique setting's earlier values. `build` parses every
  one and fails with its place in the manifest when one does not parse.
- **Each evaluation is bounded** by the contract's `CAPS.expressionTimeMs`,
  `CAPS.expressionDepth` and `CAPS.expressionOutputBytes`; past one, or on an
  error, the call answers `unavailable: mapping-failed`. `evaluate` from
  `initiative-plugin-sdk/testing` runs an expression within the same bounds.
- **Credentials never enter an expression.** Initiative adds the one the
  request's `connection` names, as `auth` says: `Authorization: Bearer
  <token>` unless `auth: { header, prefix }` says otherwise. Every address
  must be https on one of `hosts`, exact or with one leading `*.` label. A
  request or step naming an `interactive` connection for every call names it
  in the endpoint's `requires` too, and is on no endpoint whose `actors`
  include `installation`, or `build` fails: a call made as the installation
  has no member's credential. A call made as a member carries a `static`
  connection's credential only when `requires` names it, and is refused
  otherwise.
- **A connection per actor.** A read's or write's request or step may name
  one connection for each of the endpoint's `actors` in place of one for
  every call, so a call made as the member carries the member's own
  credential and one made as the installation the community's:

  ```ts
  export const comment = defineEndpoint({
    direction: "write",
    actors: ["member", "installation"],
    params: {
      number: { type: "int", label: { en: "Issue" }, required: true },
      text: { type: "string", label: { en: "Comment" }, required: true },
    },
    returns: { id: "int" },
    request: {
      method: "POST",
      url: '"https://api.tracker.example/issues/" & params.number & "/comments"',
      body: '{"body": params.text}',
      connection: { member: "account", installation: "workspace" },
    },
    map: '{"id": response.body.id}',
  });
  ```

  `member` names an `interactive` connection and `installation` a `static`
  one, for exactly the actors the endpoint declares. The member's needs no
  `requires`: a call made as the member requires it. An expression's
  `connection` holds the fields of the one the call carries.
- **`steps`** in place of `request` makes up to three calls in order; each
  reads the earlier ones as `steps.<name>`, and so does the map.
- **`paging`** on a request reads more pages before the map runs:
  `page_number`, `link_header` or `cursor`, each with `max_pages` (at most 10)
  and `on_limit`, `truncate` or `refuse`.
- **Errors.** 401 and 403 answer `unavailable: not-authorized`, 404
  `not-found`, other 4xx `invalid`, and 429, 3xx and 5xx are transient.
  `errors` rows match a status (`404` or `"4xx"`) and an optional `when`, such
  as a GraphQL error inside a 200, to a code the endpoint declares in
  `unavailable`, or to `transient`. A map may answer
  `{"unavailable": "<code>"}` itself.
- **Connections** take a declarative `after_connect` (a request or up to
  three `steps`, a map to `{values, account_label}` or `{choices}`, and
  `refuse_when` with its `code`, which read each step as `steps.<name>`) and a
  `health` check run on an interval. **Webhooks** take `events`, each mapping
  a delivery to one of the plug-in's emissions, changes to its values, or
  both, and `status` rows that set a connection's state; a delivery may be
  routed by a `header` instead of a body `path`.
- **Scopes** are read scopes alone, at the manifest's top level, and
  `validateManifest` refuses any other: a declarative plug-in keeps its own
  values on items it can read, and does not call Initiative. Initiative keeps
  its values only on items those scopes read, such as tasks with
  `projects:read`.
- **Values** are written from a `write` expression: Initiative makes the
  changes it answers, as the install. A **change** sets values by key,
  `{"set": {"<key>": <value>}}`, the shape of `client.metadata.set`: a null
  removes its key, and every value is held to the metadata caps. A list
  field's value is its whole list of elements; its elements change by their
  `ref` with `{"upsert": {"<key>": [<element>]}}`, which adds each element or
  merges it into the one with its `ref` (the properties it gives replace that
  element's, the rest stay, and its `state` merges by facet, so a write that
  knows one fact changes that fact alone), and `{"remove": {"<key>": ["<ref>"]}}`. A
  change gives at least one of `set`, `upsert` and `remove`, and changes each
  key with only one. A **targeted change** adds its `target`:
  `{"kind": "task", "id": 7}` for one item, `{"install": true}` for the
  install, or `{"holding": {"key": "<key>", "value": "<text>"}}` for every item
  on which the install holds that value under that key (a number or a boolean
  as JSON writes it, a list element by its `ref`). A target the install cannot
  read is skipped, one `write` answers at most 100 targeted changes
  (`CAPS.writeTargets`), and a `write` answering nothing changes nothing.
  - An **event** row's `write`, beside its `emit` and `map` or in their place,
    answers targeted changes from `headers`, `payload`, `connection`, `now`,
    `settings` and `aliases`. The first row whose `when` holds applies, its
    emission and its write both.
  - An **action** names an `endpoint`, a `write`, or both. The endpoint may be
    a read, fetching what the `write` keeps, or a write that changes something
    at the vendor. Initiative makes the endpoint's call with the `params` the
    reader answered, on the credential its `actors` say, its expressions also
    reading `item` (`{kind, id, title}`) and `element` (the `ref` of the list
    element it was run from, if any), then the one change `write` answers from
    `item`, `held` (the install's values on the item), `result` (the
    endpoint's mapped answer), `params`, `element`, `settings`, `aliases` and
    `now`.
  - A **schedule** makes a read as the installation on an interval: `endpoint`
    names a read endpoint whose `actors` include `installation`, `params`
    answers its params from `since` (when the schedule last succeeded, or
    null), `now`, `connection`, `settings` and `aliases`, and `write` answers
    targeted changes from `result`, `since`, `now`, `settings` and `aliases`.
    Its id is none of the plug-in's connections': Initiative keys connection
    health checks by connection id.

  ```ts
  schedules: {
    sync: {
      every: "1h",
      endpoint: "updated-issues", // returns numbers: int list, states: string list
      params: '{"since": since}',
      write:
        '[$map(result.numbers, function($n, $i) { {"target": {"holding": {"key": "issue.number", "value": $string($n)}}, "set": {"issue.state": result.states[$i]}} })]',
    },
  },
  actions: {
    create: {
      name: { en: "Create an issue" },
      endpoint: "create-issue", // returns number: int, url: string
      on: ["task"],
      write: '{"set": {"issue.number": result.number, "issue.link": {"url": result.url, "text": "#" & result.number}}}',
    },
    link: {
      name: { en: "Link an issue" },
      endpoint: "link-issue", // takes number: int; returns number: int, url: string, state: string
      params: ["number"],
      on: ["task"],
      write: '{"upsert": {"issues.linked": [{"ref": $string(result.number), "url": result.url, "state": {"status": result.state}}]}}',
    },
    unlink: { name: { en: "Unlink" }, on: ["task"], write: '{"remove": {"issues.linked": [element]}}' }, // a list field's element action
  },
  ```

  Wrap a list a `write` answers in `[ ]`: a JSONata path matching one item
  answers it alone, and a run refuses a lone change where a list belongs.
- **One plug-in is one kind.** A declarative plug-in is a manifest Initiative
  runs, with no plug-in code: it has no handlers, hooks or pages. A container
  plug-in ships code, which Initiative calls, and uses none of the declarative
  terms. Any plug-in may keep values on items in Initiative: a container
  writes them with its installation token, and for a declarative plug-in
  Initiative writes them from the plug-in's expressions. `validateManifest`
  and `build` refuse a mix.

`runEndpoint`, `runAfterConnect`, `runHealth`, `runAction` and `runSchedule`
render each request as Initiative sends it, less the credential, answer it from
the recorded `responses` in order, and return the requests beside the result or
the code the run answered. `runEndpoint` takes each connection's fields by id
in `connections`, and the `actor` the call is made as, by default the
endpoint's first: a request naming a connection per actor carries that
actor's. It does not refuse a call the way Initiative would for who is making
it. `runAction` takes the `item`, what the install `held` on it, the `params`
the reader answered, the `element` it was run from and its endpoint's `actor`,
and answers the endpoint's `result` and the `change`; `runSchedule` takes
`since`, makes its read as the installation, and answers the endpoint's
`result` and the `writes`;
`runWebhook` answers a delivery's `event`, `writes` and `status`. Every runner
but `runExchangeBody` takes the install's `settings` and `aliases`. A run fails
when a request has no recorded answer left, when an answer is left over, when
the map's answer does not fit the declared returns, or when a `write` answers
what is not a change: one that changes a key twice, gives a list field anything
but a list of elements, or upserts or removes elements of a field that is not a
list.

## Declaring a tool

A tool plug-in adds a tool to Initiative, beside projects, files and calendars.
It runs no code: it declares the tool's rows, its items and their fields, and
Initiative creates the tables in each community that installs it. From then on
the tool works as a built-in tool does and is offered in every initiative. It
is shared, trashed, archived, commented on, tagged, linked, searched and
exported like every other tool, and has a switch and a create permission in
each initiative, none of which it declares. What it does declare is what each
of its tables draws: its lists and an item page for each, in the layout format
Initiative draws its own tools in. They are the tool's starting layouts, which
each community then changes in the layout editor.

This is Counters, declared as a tool:

```ts
import { definePlugin, type LayoutCardField } from "initiative-plugin-sdk/manifest";

const field = (key: string): LayoutCardField => ({ type: "field", props: { field: key } });

export default definePlugin({
  publicId: "beyonders.counters",
  uid: "TSJVTCM0S7GV2X",
  name: "Counters",
  tool: {
    key: "counter_group",
    name: { en: "Counters" },
    instance_name: { en: "Counter group" },
    icon: "gauge",
    fields: [{ key: "description", name: { en: "Description" }, kind: "text" }],
    layouts: {
      lists: [
        {
          kind: "grid",
          card: {
            type: "card",
            children: [
              { type: "items", props: { item: "counter", fields: ["name", "count"], limit: 4, tint: "color" } },
              field("name"),
              { type: "stack", props: { tone: "muted" }, children: [field("description")] },
            ],
          },
        },
        { kind: "table", columns: ["name", "description", "updated_at"] },
      ],
      detail: {
        header: [{ type: "stack", props: { direction: "row", gap: "sm", align: "start" }, children: [field("name"), { type: "actions" }] }],
        main: [field("description"), { type: "relations" }],
        side: [{ type: "section", children: [{ type: "properties" }] }, { type: "byline" }],
      },
    },
    items: [
      {
        key: "counter",
        name: { en: "Counter" },
        fields: [
          {
            key: "count",
            name: { en: "Count" },
            kind: "counter",
            counter: { min: "min", max: "max", step: "step", initial: "initial_count" },
          },
          { key: "min", name: { en: "Minimum" }, kind: "number" },
          { key: "max", name: { en: "Maximum" }, kind: "number" },
          { key: "step", name: { en: "Step" }, kind: "number", default: 1, required: true },
          { key: "initial_count", name: { en: "Starting count" }, kind: "number", default: 0, required: true },
          { key: "color", name: { en: "Colour" }, kind: "color", default: "random" },
          {
            key: "view_mode",
            name: { en: "Look" },
            kind: "select",
            default: "number",
            required: true,
            options: [
              { value: "number", label: { en: "Number" } },
              { value: "bar", label: { en: "Progress bar" } },
              { value: "clock", label: { en: "Segmented clock" } },
            ],
          },
        ],
        checks: [
          { field: "min", at_most: { field: "max" } },
          { field: "step", above: 0 },
        ],
        layouts: {
          lists: [
            {
              kind: "grid",
              card: { type: "card", props: { tint: "color" }, children: [field("name"), field("count")] },
              displays: { count: { from: "view_mode" } },
              presets: [
                { slug: "by-name", name: { en: "By name" }, sort: [{ field: "name" }] },
                { slug: "by-count", name: { en: "By count" }, sort: [{ field: "count", dir: "desc" }, { field: "name" }] },
              ],
            },
            { kind: "table", columns: ["name", "count", "min", "max"], displays: { count: { from: "view_mode" } } },
          ],
          detail: {
            header: [
              { type: "stack", props: { direction: "row", gap: "sm", align: "start" }, children: [field("name"), { type: "actions" }] },
            ],
            main: [field("count"), { type: "relations" }],
            side: [
              {
                type: "section",
                children: ["color", "min", "max", "step", "initial_count", "view_mode"].map(field),
              },
              { type: "section", children: [{ type: "properties" }] },
            ],
          },
        },
        open_while: { field: "count", below: { field: "max" } },
      },
    ],
    actions: [
      {
        id: "reset_all",
        name: { en: "Reset all" },
        on: "counter_group",
        confirm: { en: "Put every counter in this group back to its starting count?" },
        icon: "rotate-ccw",
        write: '{"items": {"counter": [items.counter.{"id": id, "set": {"count": initial_count}}]}}',
      },
    ],
  },
});
```

Its manifest's `plugin_kind` is `tool` and its `features` are `["tool"]`, or
`["dashboards", "tool"]` when it brings [dashboards](#a-tool-plug-ins-dashboards).
Beside the tool it carries only `dashboards`, `default_name`, `min_plugin_api`,
`minimum_age`, `availability` and `help`: no service, hosts, scopes,
connections, endpoints, widgets, pages, fields, parts, actions, settings or
permissions. Only a tool plug-in carries a `tool`.

- **Keys.** The tool's key, each item's and each field's are a lower-case
  letter, then lower-case letters, digits and `_`, at most 17 characters, so
  a kind (the key, `.`, the plug-in's uid) fits Initiative's kind columns.
  Initiative names the tables and columns after them. Two plug-ins may declare
  the same tool key: Initiative tells them apart by the plug-in.
- **Columns every row has.** `id`, `initiative_id`, `name`, `position`,
  `created_at`, `updated_at`, `created_by`, `created_by_kind`, `deleted_at`,
  `deleted_by`, `deleted_by_kind`, `purge_at`, `archived_at`, `held_at`,
  `hold_id`, `listing_uid`, `listing_version`, `comments_enabled`,
  `comments_locked_at` and `actions` (`TOOL_COLUMNS`). A field never takes one
  of those names, nor `tags`, nor one ending in `_id`, which is how Initiative
  names an item's key to the row it sits under.
- **The icon** is one name from `TOOL_ICONS`.
- **Fields.** At most 32 on the tool's rows and on each item table. A kind is
  one of `text`, `number`, `date`, `datetime`, `checkbox`, `url`, `currency`,
  `select`, `multi_select`, `user_reference`, `scale`, `counter` and `color`. A
  select or multi_select field has `options`, each value once; a currency field
  names its `currency`; only a counter field has a `counter`. A `default` is a
  value of the field's kind: an option's value for a select, a list of them for
  a multi_select, `#rrggbb` for a colour, or `random` for a colour Initiative
  picks from its palette for each new row. A counter starts at its `initial`,
  and a person is never a default.
- **`required: true`** makes a field's column NOT NULL. A required field has a
  `default`, which a row added without the field takes, and which every row
  already there takes when a version adds the field or makes it required, so
  the rule never depends on what an earlier version declared. A counter's
  default is its `initial`, so it needs none; a person is never a default, so
  a `user_reference` field is never required. Counters requires its step, its
  starting count and its look.
- **A counter's `min`, `max`, `step` and `initial`** are each a number, or the
  key of a number field of the same table, so each row holds its own bounds. A
  number step is above 0.
- **`checks`** on the tool or an item: at most 8 rules every row of the table
  holds to, in `open_while`'s comparisons. Each names a number or counter field
  of the table and one of `below`, `at_most`, `above`, `at_least`, `equals` or
  `not_equals`, against a number or `{ field }`, another such field of the
  table. Initiative makes each a CHECK, so a row where either side is empty
  passes and a change that breaks one is refused. Where both sides have a
  default, the defaults a new row starts with hold to it. Counters checks `{ field: "min", at_most:
  { field: "max" } }` and `{ field: "step", above: 0 }`.
- **Items.** At most 4 item tables. An item sits under the tool's rows, or,
  with `parent`, under another item that sits under them: two levels at most.
  An item is deleted with the row it sits under.
- **Layouts.** The tool and each item declare `layouts`: `lists`, the ways a
  group of their rows is listed, and a `detail`, how one is shown on its own
  page. Counters lists its counter groups as cards, each previewing its first
  four counters in their colours above its name and description, or as a
  table; it lists a group's counters in rows or as a grid, each card in the
  counter's colour with its name centered over its count, drawn in the
  counter's own look; and a
  counter's page puts its name and its menu across the top, its count and what
  it links to in the middle, and how it counts beside them. Each is a tree of
  parts naming the table's fields:
  - A field is one the table declares, by its key, or one every row has
    (`TOOL_LAYOUT_FIELDS`): `name`, `created_by`, `created_at`, `updated_at` and
    `tags`. A layout never names another table's field.
  - `lists` holds one to four lists, each of a different `kind`. Each person
    picks the one they see, and the first is the one they start on. A `grid`
    is a card per row, a `masonry` wall the same cards at their own heights and
    `rows` the same cards one under another, each as wide as the list, each
    drawn as its `card` says; a `table` is a column per field in `columns`.
    A card holds `field`, `stack` (with `direction`, `gap`, `wrap`, `align`
    (`start`, or `center` for its parts and their text centered) and
    `tone`), `properties` (the initiative's own properties for the row),
    `items` and further `card` parts. Initiative's other lists (a board, a
    Gantt chart, a calendar, a timeline) are drawn by a status or dates a
    declaration does not name, so a tool does not list itself in them.
  - A card's `props.tint` names a `color` field of the table, which the card is
    drawn in. A row with no colour draws plain.
  - An `items` part shows the row's first items of an item table directly under
    it, in their own order, each a small tile: `item` names the table, `fields`
    at most 4 of its fields, each once, the first the tile's caption and the
    rest large beneath it, each its value alone, `limit` how many, from 1 to 8,
    and `tint` one of its `color` fields, which each tile is drawn in.
  - `displays` draws a scale or counter field in a look, by its key: a scale as
    a `number`, `stars` or a `bar`, a counter as a `number`, a `bar` or a `clock`.
    `{ from: "<select field>" }` takes the look from a select field of the row,
    so each row keeps its own, and every option of that field is a look the
    drawn field has: Counters' `view_mode` offers `number`, `bar` and `clock`.
    A bar and a clock need the counter's bounds, so a row missing one draws a
    number.
  - `presets` are at most 20 named sorts a person picks a list in. Each has a
    `slug` (lower-case letters and digits, words joined by single `-`, at most
    64 characters, unique in its list), a `name` in each language, and `sort`,
    at most 4 `{ field, dir }`, first to last, each field once. A preset sorts
    by a `number`, `counter`, `currency`, `scale`, `date`, `datetime` or
    `checkbox` field the table declares, or by `name`, `created_at` or
    `updated_at` (`TOOL_SORT_FIELDS`); `dir` is `asc` (the default) or `desc`.
    Picking one sorts what the person sees; the rows' own order, which people
    drag, stays as it is.
  - A detail has three regions, `header`, `main` and `side`, each a list of
    parts: `field`, `stack`, `section` (with a `title` drawn as written, and
    `collapsed`), `properties`, and the parts every tool's page has
    (`TOOL_DETAIL_PARTS`): `byline`, `notice`, `actions`, `relations` and
    `comments`. A field there can be `required`, a person filling it in to add a
    row, unless it is every row's, a counter or a checkbox.
  - A layout holds at most 300 parts, a table's columns counting as parts,
    nested at most 6 deep.

  On install they become the community's layouts for each table, and from then
  on they are the community's to change.
- **`open_while`** says when an item is still open. An open item blocks what it
  is linked to until it finishes, as a task does. It names one field of the item
  and one condition on it:
  - a number or counter field `below`, `at_most`, `above`, `at_least`, `equals`
    or `not_equals` a number or `{ field }`, another such field;
  - a checkbox that `is` true or false;
  - a select whose value is `in` a list of its options;
  - a date or datetime that is `not_passed`.
- **Actions.** At most 16, each run `on` the tool's rows or an item's. Initiative
  first asks the reader for the fields `params` names, then evaluates `write`
  and makes the change it answers (`toolChange`), under the reader's own
  standing, so an action can do nothing the reader couldn't do by hand. `write`
  reads `item`, the row it runs on (its `id`, `name` and fields); `items`, the
  items directly under it, by item key; `params`; and `now`. It answers `set`,
  values for the row's own fields, `items`, values for the items under it by
  their `id`, or both. A null clears a field. An action's `icon`, one name from
  `TOOL_ICONS`, is drawn before its name.

`validateManifest` checks all of this.

### A tool plug-in's dashboards

A tool plug-in may bring dashboards over its own data, at most 8. Each is
published as a dashboard listing of its own, offered to communities that
installed the plug-in, and an initiative adds it like any other dashboard.
Each tile is one of Initiative's built-in widgets (`stat`, `progress`, `chart`
and the rest), and its binding is a query, `{ source: "query", sql }`, never an
endpoint: a tool plug-in has none. Counters brings its Counter board:

```ts
dashboards: [
  {
    uid: "8V57MMR212TEY5",
    public_id: "beyonders-studio.counter-board",
    name: "Counter board",
    description: "Your counters, front and center.",
    layout: { columns: 12 },
    widgets: [
      {
        id: "w1",
        type: "stat",
        title: "The headline number",
        grid: { x: 0, y: 0, w: 4, h: 3 },
        binding: { source: "query", sql: "SELECT name, count FROM p_tsjvtcm0s7gv2x_counter ORDER BY name" },
      },
      {
        id: "w3",
        type: "chart",
        title: "The whole group",
        grid: { x: 0, y: 3, w: 12, h: 4 },
        options: { mark: "bar" },
        binding: { source: "query", sql: "SELECT name, count FROM p_tsjvtcm0s7gv2x_counter ORDER BY count DESC" },
      },
    ],
  },
],
```

- **A query reads only the plug-in's own tables**, named `p_`, the plug-in's
  uid in lower case, `_` and the table's key (`p_tsjvtcm0s7gv2x_counter`).
  Initiative refuses a version whose query names anything else: a built-in
  tool's table, another plug-in's or a shared one. A query is at most 20,000
  characters.
- **`type`** is a built-in widget and `options` its options (a chart's `mark`),
  which Initiative checks against the widget.
- **It runs as whoever views the dashboard**, read-only and with Initiative's
  limits on time and rows, so a tile shows only rows its viewer may already
  read.

## A private plug-in

A deployment's owner can publish a plug-in of their own, which then sits on that
deployment's shelf beside the registry's. Start one from the example, a
declarative plug-in with one read and one widget:

```sh
npx initiative-plugin-sdk init my-plugin      # copies examples/minimal, with a uid of its own
cd my-plugin && npm install && npm test
```

```sh
npx initiative-plugin pack                 # writes <publicId>-<version>.json
```

`pack` builds the plug-in as `build` does, checks it the same way, and writes its
**listing file**: what the catalogue shows, this version's manifest, and the
plug-in's registration. The deployment publishes it as it is, from
`POST /api/v1/marketplace/local/upload` (the file as `{"manifest": …}`) or from
its catalog directory (`MARKETPLACE_EXTRA_CATALOG_DIR`). The listing's picture
is named by its digest, so upload it beside the file, to
`POST /api/v1/marketplace/local/media`; PNG, JPEG, GIF and WebP are kept, and
any other picture leaves the deployment's default mark. Both routes take the
owner's session or personal API key. A container plug-in packs too, and is live
once its service is registered on the deployment.

```sh
npx initiative-plugin dev --initiative https://initiative.example.com --api-key ppk_…
```

`dev` packs a declarative or tool plug-in and uploads it, with its picture, to your
deployment, then again a moment after each change in the directory holding
`src/plugin.ts`. The key may be given as `INITIATIVE_API_KEY` instead. It prints
each upload and the deployment's answer:

```text
uploaded example.gitlab-issues 1.0.0-dev.3f9a2c1b (uid ZNV2THEZGPHXXG): 201 {"uid":"ZNV2THEZGPHXXG","public_id":"example.gitlab-issues","version":"1.0.0-dev.3f9a2c1b"}
watching src for changes
```

A deployment publishes each version once, so each upload is versioned
`<listing version>-dev.<digest>`. A community that installed the plug-in moves to
it from its Update button, or on its own if it follows updates. The plug-in is
offered once the vendor values its manifest requires are set under the
deployment's plug-in services.

## Validating by hand

```sh
npx initiative-plugin validate manifest.json   # a manifest, or a served manifest document
npx initiative-plugin schema                   # the JSON Schema it checks against
```

`validateManifest` runs the bundled JSON Schema, then the checks a schema
cannot express: features against the blocks present, ids that must name
something the manifest declares, connection, vendor setup and schedule rules,
what a part's nodes, a list field's element actions and an action's `params`
name, the placeholders in a part's text, a part's size and depth, and every
term the contract does not declare (a deployment discards those without saying
so), and a tool plug-in's terms. The deployment also enforces byte-size caps.

## The contract

`manifest.contract.json` is the one hand-written statement of what a manifest
may say. `schemas/plugin-manifest.json` and `src/contract.ts` (its types) are
generated from it with `npm run generate`; `npm run check:generated` fails when
either is stale. Initiative vendors the contract from this repository's tags.

## The registry's listing schema

The registry decides what a listing may say, in
`registry/schema/listing.schema.json` in beyonders-studio/initiative-developer.
`schemas/registry-listing.json` is a copy of it, never edited here, so
`build --registry` checks a listing with the registry's rules rather than a
restatement of them that can fall behind. Take it again when the registry's
schema changes:

```sh
npm run sync:registry-schema                                  # from the registry's main
npm run sync:registry-schema -- --from ../initiative-developer/registry/schema/listing.schema.json
```

`npm run check:generated` compares the copy with the registry's main and
fails when they differ, so a change to the registry's schema shows up in this
repository's CI until the copy is taken and released.

## The plug-in API contract

A plug-in and Initiative release on their own schedules. What they share is
one file this package publishes, `schemas/plugin-api.json`, exported as
`initiative-plugin-sdk/plugin-api.json`: the OpenAPI document of every route a
plug-in may call, as Initiative describes it. A plug-in depends on an SDK
version and nothing else.

- **The contract version is this package's version.** The file's
  `info.version` is the SDK's version, and `info["x-initiative-source"]` names
  the Initiative release and commit the document was taken from. A minor
  release adds operations, fields or optional parameters; removing or changing
  anything is a major release.
- **Every client comes from the file.** `src/plugin-api.generated.ts`, behind
  `client.api`, is generated from `schemas/plugin-api.json`, never from
  Initiative directly. A plug-in in another language generates its own client
  from the same file, at the SDK version it targets.
- **A deployment serves the contract it vendors.** Initiative carries a copy of
  this file from an SDK release, serves that SDK version as its plug-in API
  version, and checks in its own CI that what it serves still holds every
  route, parameter and response field the copy has. It may serve more.
- **A plug-in names the oldest contract it needs**, as `min_plugin_api`
  (`"MAJOR.MINOR"`) in its manifest. A deployment serving contract `S` runs a
  plug-in needing `N` when they share a major version and `S`'s minor is at
  least `N`'s. A manifest without the field runs on any contract.
  Initiative, the registry and the SDK decide with the same rule, exported as
  `pluginApiCompatible`:

  ```ts
  import { pluginApiCompatible } from "initiative-plugin-sdk/manifest";

  pluginApiCompatible("4.3.2", "4.1"); // true
  pluginApiCompatible("5.0.0", "4.1"); // false: another major
  pluginApiCompatible("4.3.2", undefined); // true: no claim
  ```

The file is never edited by hand. Take it again when Initiative's plug-in API
grows, from a checkout, a release or a running deployment; this rewrites the
file at the package's version and then the client from it:

```sh
npm run generate:plugin-api -- --checkout ../initiative   # runs its export with uv
npm run generate:plugin-api -- --release v0.75.0
npm run generate:plugin-api -- --url https://initiative.example.com
```

With no source, `npm run generate:plugin-api` regenerates the client from the
file and restamps its `info.version` with the package's; the Promote workflow
does this when it bumps the version. `npm run check:generated` fails when
either the file's version or the client is stale.

## Scopes

| Scope | Grants |
|---|---|
| `projects:read`, `projects:write` | Projects and what belongs to them: tasks, statuses, task types, checklists. |
| `files:read`, `files:write` | Files: text documents, whiteboards, spreadsheets, links and uploads, and the collections they are in. |
| `calendars:read`, `calendars:write` | Calendars, events and attendees. |
| `dashboards:read`, `dashboards:write` | Dashboards. |
| `posts:read`, `posts:write` | Posts, including pinning. |
| `wikis:read`, `wikis:write` | Wikis and their pages. |
| `comments:read`, `comments:write` | Comments on what the plug-in can read. |
| `relationships:read`, `relationships:write` | Links between items the plug-in can reach. |
| `tags:read`, `tags:write` | Reading, creating and applying tags. |
| `properties:read`, `properties:write` | Reading an initiative's custom property definitions and their options, and creating, changing and removing them. Setting a value on an item takes that item's own scope instead: a task's with `projects:write`. |
| `sharing:read`, `sharing:write` | Seeing who has access to something, and changing it where the plug-in's own access allows it. |
| `members:read` | The roster, as references, display names and avatars. |
| `initiatives:read` | The initiatives the plug-in is placed in. |
| `initiatives:moderate` | Acting as a moderator in an initiative it is placed in: everything there, within the plug-in's other scopes. Only on a token that asks for it (`level=moderator`) and is narrowed to that initiative. |
| `community:admin` | Acting with a community admin's standing across the community, within the plug-in's other scopes. Only on a token that asks for it (`level=community_admin`) and is not narrowed to an initiative. |
| `plugins:<public id>` | Calling that plug-in's public endpoints through Initiative, and reading the values it shows on items the plug-in can read. One per plug-in. |
| `<kind>:read`, `<kind>:write` | A tool plug-in's tool, by its tool's kind (`counter_group.tsjvtcm0s7gv2x:read`): its rows and its items, as a built-in tool's scopes reach its own. One pair per tool plug-in, reaching a tool only in a community that installed it. |

A container plug-in's `scopes` go in its manifest's `service` block. A
declarative plug-in asks for read scopes alone, at the manifest's top level: it
keeps its own values on items those scopes read, and does not call Initiative.
A container plug-in with `callsPlugins: true` needs no `plugins:` scope in its
manifest: a community that installs another plug-in is asked there whether
this one may use it, and that grants `plugins:<public id>` for it.

A plug-in that reaches a tool plug-in's tool names its scope like any other:
the tool's key and its plug-in's uid, both fixed by that plug-in's manifest, so
the kind is the same in every deployment. The community grants it on install
with the rest, and it reaches nothing in a community without the tool. A
manifest names at most 24 `plugins:` and tool scopes together. A tool plug-in
itself is granted no scopes: it runs no code.

Writing implies reading. Within its scopes a plug-in still sees only what is open
to the initiative, shared with the plug-in, or created by it — unless a token asks
for one of the two standings above. Those are never on a token by default: ask
for one with `asInstallation(installation, { initiative, level: "moderator" })`
or `asInstallation(installation, { level: "community_admin" })`, and Initiative
refuses it unless the community granted the matching scope. A member token
takes no `level`.

## Licence

MIT
