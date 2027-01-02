# initiative-plugin-sdk

Build a plug-in for [Initiative](https://github.com/beyonders-studio/initiative): a
service that reads and writes a community's content, answers Initiative's
calls, and draws tiles on its dashboards.

A plug-in is its logic. You write one typed definition of its endpoints, hooks,
schedules, widgets and listing; the SDK serves it, verifies Initiative's calls,
holds its tokens, and builds its manifest.

```sh
npm install initiative-plugin-sdk
npm install --save-dev esbuild
```

Node 22.12 or later. `initiative-plugin-sdk build` bundles widgets with
[esbuild](https://esbuild.github.io/), which you install beside the SDK.

```sh
npx initiative-plugin-sdk build   # write its manifest
```

## The guide

The guide is on Initiative's developer site, at
[beyonders-studio.github.io/initiative/developers/plugins](https://beyonders-studio.github.io/initiative/developers/plugins/),
beside the REST API, webhooks and MCP. Its pages are written in [`docs/`](docs/index.md),
and the site shows them as they stand in the SDK release Initiative serves.

To begin, [start from a plug-in we publish](docs/index.md#start-from-a-plug-in-we-publish).
The Python package has its own [README](python/README.md).

## Licence

MIT
