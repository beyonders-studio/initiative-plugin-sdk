# Changelog

All notable changes to initiative-plugin-sdk will be documented in this file.
Releases up to 12.0.0 have their notes on
[GitHub Releases](https://github.com/beyonders-studio/initiative-plugin-sdk/releases).

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `automations` in a manifest: the endpoints that are automation steps, with their words, their fields, and each field's choices and limits. `definePlugin` takes it keyed by endpoint, and the build refuses a step missing English, German, Spanish or French, or naming something its endpoint doesn't have.
- A plug-in for a product people host themselves: `hosts` and a member's sign-in may name the address, client ID and client secret the community typed, as `{connections.<id>.<field>}`. The test runners take `connections`.
- `clearable` on an endpoint's param: a caller may send null, to empty what the param sets.
- `with` on `options_from`: fixed values sent to the read that fills a menu.
- `plugin_automations` on the Python client: what the community's plug-ins bring to automations, read again only when it has changed.
- `params` and `errors` on `InitiativeApiError`: the values its sentence names, and each field at fault.
- `web.framing.frame_ancestors` in Python: the `Content-Security-Policy` directive that lets Initiative alone frame a page. The Pages guide gives the header for TypeScript.
- `INITIATIVE_ENTITLEMENT_ISSUER_KEY_PEM` may hold several keys, one after another, so that the key can be changed.
- The Python package ships its types.

### Changed

- **Breaking.** The command is `initiative-plugin-sdk`, the package's own name, in place of `initiative-plugin`.
- **Breaking.** In Python, the `base_url` that `TokenVerifier` and `JwksCache` read Initiative's keys at is its API's address, such as `http://initiative:8173/api/v1`, not its origin. `JwksCache` takes no `path`.
- **Breaking.** `signIn.refresh(refreshToken, { sub })`, in Python `refresh(refresh_token, sign_in=…)`, names the sign-in it renews, and an answer for another is refused.
- **Breaking.** `validateManifest` and `validateDocument` are in `initiative-plugin-sdk/testing`, in place of `/manifest`, so a running plug-in no longer loads `ajv` or `jsonata`. `manifestSchema` is gone: import `initiative-plugin-sdk/schemas/plugin-manifest.json`.
- **Breaking.** A connection's `client_secret`, a token's `key`, a vendor check's `key` and a webhook's `secret` each name the one value that holds it, such as `{vendor.client_secret}`. Anything else is refused.
- **Breaking.** Node 22.12 or later.
- Every `build`, `pack` and `dev` holds the listing to the registry's schema, not only `build --registry`, and says each problem at its place in `listing.json`. Only `build` without `--registry` takes an image with no digest yet.
- `dev` sends your API key over https, or to this machine, and nowhere else.
- A community's or a plug-in's status that Initiative adds later reaches your handlers and hooks, in place of being refused. A community that isn't `active` is still paused.
- A call no longer waits while the keys Initiative signs with are fetched again, and a 404 leaves the ones held.
- In Python, `SameOriginOnly` covers WebSockets, and the MCP sign-in answers a request it doesn't take itself, in place of sending the browser to the client.

### Fixed

- In Python, an answer holding a value Initiative has added since the release is no longer refused.
- In Python, a call that is redirected raises `InitiativeUnavailable`. It was taken as done.
- In Python, a caller that gives up no longer fails the others waiting for the same token or keys.
- In Python, a sign-in's renewal that was cut short can be tried again after a minute, in place of 30 days. Old ones are cleared by an index: add it to a table you already have, `CREATE INDEX sign_ins_over ON sign_ins (least(revoked_at, expires_at))`.
- In Python, a delivery nested too deeply to read is refused as `malformed`.
- A call is refused before it is sent when a value in its path is empty, `.` or `..`.
- `serve` sends a long answer as fast as its caller reads it, in place of holding it in memory.
- `dev` no longer builds over and over when the plug-in's file is beside its `node_modules`.

### Removed

- **Breaking.** `entitlementMetrics`, `entitlementMetricsText` and `PLUGIN_STATUSES`, and `tokens.COMMUNITY_STATUSES` in Python.
- `initiative-plugin init` and `examples/minimal`, the sample it copied, which asked for an SDK version that was never published. The guide starts from Counters instead, a plug-in we publish.

## [13.0.0] - 2026-12-28

### Added

- `suffix` on a setting: text Initiative shows after its box, such as `.myshopify.com` after a store's name.
- `create_relationships` (`POST /relationships/bulk`) links each of up to 500 things of one kind to each of up to 100 targets: every link or none, and one already there is left as it is.
- `upload_file` takes `grants`, who the file is shared with, in JSON, as `PUT …/grants` takes them. Left out, the initiative's members may read it, as before.
- A tool's own properties: a definition made with `own` holds one value on the tool itself, not on its items, and `list_property_definitions` lists them with `own`. Contacts, dashboards, forms and posts take property definitions under their write scopes, and a tool plug-in sets values on its tool's rows with its tool's write scope.
- `folder_path` on a search suggestion: the folders it is in, the top one first.
- `recurrence_limit` on a task type's starting values: the most times a day one that repeats by the hour may be done.

### Changed

- **Breaking.** A tag holds a value and belongs to the community or one initiative, and an initiative's own fields are its tags. Every create and update takes `tags`, each `{ tag_id, value }`, in place of `tag_ids`; a read's tags carry each tag's type and value; `set_tags` (`PUT /tags/values/{target}/{entity_id}`) sets one thing's, in place of `set_tool_tags`.
- **Breaking.** A property names its owner as `owner` and `owner_id`, in place of `project_id` and `collection_id`: a project's, a collection's, a calendar's, a wiki's or a tool plug-in's tool's.
- **Breaking.** A plug-in's values are its properties, as Initiative names them: `client.metadata` is `client.properties` (in Python `properties`, `set_properties` and `find_properties`) on `/plugin-platform/installation/properties`, and the contract's caps are `propertyKey`, `propertyValueBytes` and the rest. A collection's are `file_properties`, its files' `collection_properties`, set on `/collections/{id}/files/{file_id}/properties`, and a change to them is reported under the facet `properties`.
- `upload_file` numbers a name already in the folder ("IMG_0001 (1)") in place of refusing it with `FILE_NAME_ALREADY_EXISTS`.
- `search_users` takes a tool plug-in's tool as `tool`, as well as a built-in one.

### Removed

- **Breaking.** The `properties:read` and `properties:write` scopes. A tool's properties take the tool's own scopes, and tags `tags:read` and `tags:write`.
- **Breaking.** The `tagged_with` relationship type: a tag on a thing is a value of the tag.
