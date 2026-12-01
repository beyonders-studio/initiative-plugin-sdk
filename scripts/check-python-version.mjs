#!/usr/bin/env node
/**
 * One release, both languages: the Python edition (python/pyproject.toml and
 * its package's __version__) carries the npm package's version.
 *
 *   node scripts/check-python-version.mjs
 */

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const npm = JSON.parse(readFileSync(join(root, "package.json"), "utf-8")).version;
const project = /^version = "([^"]+)"$/m.exec(readFileSync(join(root, "python", "pyproject.toml"), "utf-8"))?.[1];
const module = /^__version__ = "([^"]+)"$/m.exec(
  readFileSync(join(root, "python", "src", "initiative_plugin_sdk", "__init__.py"), "utf-8")
)?.[1];

const wrong = [
  ["python/pyproject.toml", project],
  ["python/src/initiative_plugin_sdk/__init__.py", module],
].filter(([, version]) => version !== npm);
for (const [file, version] of wrong) console.error(`${file} says ${version ?? "nothing"}, package.json says ${npm}`);
process.exit(wrong.length ? 1 : 0);
