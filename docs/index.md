# Building a plug-in

Build a plug-in for [Initiative](https://github.com/beyonders-studio/initiative): a
service that reads and writes a community's content, answers Initiative's
calls, and draws tiles on its dashboards.

A plug-in is its logic. You write one typed definition of its endpoints, hooks,
schedules, widgets and listing; the SDK serves it, verifies Initiative's calls,
holds its tokens, and builds its manifest.

| Import | Holds |
|---|---|
| `initiative-plugin-sdk/manifest` | `definePlugin`, `defineEndpoint`, the contract's types, `pluginApiCompatible` |
| `initiative-plugin-sdk/server` | `createPlugin`, `serve`, `EndpointError`; `readDelivery`, which checks a webhook subscription's deliveries |
| `initiative-plugin-sdk/client` | `Initiative` and the `Client` it gives, acting as the community or a member; plug-in keys; a backup part's upload and restore |
| `initiative-plugin-sdk/widget` | What a widget is handed, and the scenes it returns |
| `initiative-plugin-sdk/parts` | The components a part's tree is built from: `Section`, `Stack`, `Field`, `Value`, `Text`, `Button` |
| `initiative-plugin-sdk/jsx-runtime` | JSX for a part's tree, with no React |
| `initiative-plugin-sdk/testing` | `validateManifest`; a declarative plug-in's requests, maps and writes, run against recorded vendor answers |
| `initiative-plugin-sdk/plugin-api.json` | The plug-in API contract: the OpenAPI document of every route a plug-in may call |
| bin `initiative-plugin-sdk` | `build`, `pack`, `dev`, `validate`, `keygen`, `uid`, `schema` |

Node 22.12 or later. Two dependencies, `ajv` and `jsonata`, which only the command
and `/testing` load; everything cryptographic uses `node:crypto`.
`initiative-plugin-sdk build` bundles widgets with
[esbuild](https://esbuild.github.io/), which you install beside the SDK:

```sh
npm install initiative-plugin-sdk
npm install --save-dev esbuild
```

## Start from a plug-in we publish

Ours are in [initiative-developer](https://github.com/beyonders-studio/initiative-developer/tree/main/plugins).
Counters is the smallest, and works on its own once copied out:

```sh
git clone --depth 1 https://github.com/beyonders-studio/initiative-developer
cp -R initiative-developer/plugins/counters my-plugin
cd my-plugin && npm install && npm test
```

In `src/plugin.ts`, give the copy its own `uid` (`npx initiative-plugin-sdk uid`),
`publicId`, `name` and `listing`, and take out its `dashboards`, whose queries
read Counters' tables.

| Plug-in | Kind |
|---|---|
| [Counters](https://github.com/beyonders-studio/initiative-developer/tree/main/plugins/counters) | [A tool](tool-plugins.md), declared in one file |
| [GitHub](https://github.com/beyonders-studio/initiative-developer/tree/main/plugins/github), [Shopify](https://github.com/beyonders-studio/initiative-developer/tree/main/plugins/shopify) | [Declarative](declarative-integrations.md): reads, writes, webhooks, widgets and what they add to tasks. Their tests need the repository around them |

## The guide

Read these in order the first time; each step builds on the one before.

1. [Define the plug-in](define.md): its endpoints, schedules, widgets and listing, in one typed definition.
2. [Widgets](widgets.md): the tiles it draws on a dashboard.
3. [Build and serve](build-and-serve.md): the manifest, and the server Initiative calls.
4. [Call Initiative](call-initiative.md): reading and writing a community's content.
5. [Publish](publish.md): getting it into a registry, so communities can install it.

The rest is there when you need it:

| Page | For |
|---|---|
| [Hooks](hooks.md) | Code that runs when somebody connects or revokes an account, a vendor sends a webhook, a member sends an email, or a community installs or removes the plug-in |
| [Hearing Initiative's changes](deliveries.md) | Changes to a community's content as they happen, from a webhook subscription |
| [Entitlement statements](entitlements.md) | What a community holds of the plug-in |
| [Backups](backups.md) | What a community's backup carries of the plug-in, and restoring it |
| [The vendor's own setup](vendor-setup.md) | The values an operator gives once for a vendor's client, and checking them |
| [Pages](pages.md) | Screens of its own, framed by Initiative or full-window with Sign in with Initiative |
| [Fields, parts and actions](fields-parts-and-actions.md) | What it adds to tasks, calendar events and posts |
| [Automation steps](automation-steps.md) | What it adds to automations: triggers, conditions and actions |
| [Settings and access](settings-and-access.md) | Settings an admin may change, who may use what, and minimum age |
| [Declarative integrations](declarative-integrations.md) | A plug-in that calls a vendor's API and reshapes the answer, with no container |
| [Declaring a tool](tool-plugins.md) | A tool of its own, beside projects, files and calendars |
| [A private plug-in](private-plugins.md) | One a deployment publishes for itself |
| [Contracts and validation](contracts.md) | The manifest contract, the listing schema and the plug-in API contract |
| [Scopes](scopes.md) | What each scope grants |
