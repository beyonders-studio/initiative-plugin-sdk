#!/usr/bin/env python
"""Generate the Python edition's typed client for Initiative's plug-in API.

The contract is ``schemas/plugin-api.json`` at the repository root, the
document Initiative emits for what an installed plug-in may call (every
operation, its scope as ``x-plugin-scope``, and its shapes), which the
TypeScript edition is generated from too. This script writes three modules
under ``src/initiative_plugin_sdk/api/``, never edited by hand:

* ``models.py``: one ``TypedDict`` per schema, by ``datamodel-code-generator``
  (a dev dependency only);
* ``operations.py``: the operations table (method, path, scope, response type,
  the query parameters that go as JSON) and :class:`PluginApi`, one method per
  operation; ``runtime.py`` beside them is what every method calls;
* ``resources.py``: the field tree of each resource a plug-in reads by its id,
  and of the changes ``edit_entities`` takes for each kind.

    uv run python scripts/generate_plugin_api.py           # write them
    uv run python scripts/generate_plugin_api.py --check   # CI: are they stale?

Ported from Automations' generator, which this replaces.
"""

from __future__ import annotations

import argparse
import json
import keyword
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

PYTHON = Path(__file__).resolve().parent.parent
SPEC = PYTHON.parent / "schemas" / "plugin-api.json"
PACKAGE = PYTHON / "src" / "initiative_plugin_sdk" / "api"
MODELS = PACKAGE / "models.py"
OPERATIONS = PACKAGE / "operations.py"
RESOURCES = PACKAGE / "resources.py"
MODELS_IMPORT = "initiative_plugin_sdk.api.models"

#: What every method takes besides the operation's own parameters.
RESERVED = frozenset({"self", "body"})


# ── Types ───────────────────────────────────────────────────────────────────


def ref_name(ref: str, models: set[str]) -> str:
    """The model a reference names: ``ItemList_TagRead_`` is ``ItemListTagRead``
    in models.py."""
    name = "".join(part[:1].upper() + part[1:] for part in ref.rsplit("/", 1)[-1].split("_"))
    if name not in models:
        raise SystemExit(f"{ref} has no model of that name in models.py")
    return name


def py_type(schema: dict[str, Any], models: set[str]) -> str:
    """The annotation for a parameter, body or response schema."""
    if "$ref" in schema:
        return ref_name(schema["$ref"], models)
    if "anyOf" in schema:
        parts = [py_type(part, models) for part in schema["anyOf"]]
        return " | ".join(dict.fromkeys(parts))
    if "enum" in schema:
        return "Literal[" + ", ".join(repr(value) for value in schema["enum"]) + "]"
    kind = schema.get("type")
    if kind == "array":
        return f"list[{py_type(schema.get('items', {}), models)}]"
    if kind == "object":
        values = schema.get("additionalProperties")
        inner = py_type(values, models) if isinstance(values, dict) else "Any"
        return f"dict[str, {inner}]"
    return {
        "string": "str",
        "integer": "int",
        "number": "float",
        "boolean": "bool",
        "null": "None",
    }.get(kind, "Any")


def optional(annotation: str) -> str:
    return annotation if annotation.split(" | ").count("None") else f"{annotation} | None"


def response_type(operation: dict[str, Any], models: set[str]) -> str:
    """What a 2xx answer is: a model, ``bytes`` for a file, ``None`` for no body."""
    for status, answer in operation["responses"].items():
        if not status.startswith("2"):
            continue
        content = answer.get("content") or {}
        if "application/json" in content:
            return py_type(content["application/json"].get("schema") or {}, models)
        return "bytes" if content else "None"
    return "None"


def scope_expr(scope: Any, operation_id: str) -> str:
    if isinstance(scope, str):
        return repr(scope)
    if isinstance(scope, dict) and "by" in scope:
        tools = f", tools={scope['tools']!r}" if scope.get("tools") else ""
        return f"ScopeBy({scope['by']!r}, {dict(sorted(scope['scopes'].items()))!r}{tools})"
    if isinstance(scope, dict) and "per" in scope:
        each = (
            f", each={scope['each']!r}, scopes={dict(sorted(scope['scopes'].items()))!r}"
            if scope.get("each")
            else ""
        )
        tools = f", tools={scope['tools']!r}" if scope.get("tools") else ""
        return f"ScopeAnyOf({scope['per']!r}, {tuple(scope['any_of'])!r}{each}{tools})"
    if isinstance(scope, dict) and "tool" in scope:
        return f"ScopeOfTool({scope['tool']!r}, {scope['access']!r})"
    raise SystemExit(f"{operation_id}: x-plugin-scope {scope!r} is not a shape this client knows")


# ── Emitter ─────────────────────────────────────────────────────────────────


def identifier(name: str, operation_id: str) -> str:
    if not name.isidentifier() or keyword.iskeyword(name) or name in RESERVED:
        raise SystemExit(f"{operation_id}: parameter {name!r} cannot be a keyword argument")
    return name


def parameter_schema(parameter: dict[str, Any], operation_id: str) -> tuple[dict[str, Any], bool]:
    """A parameter's schema, and whether it travels as one JSON string: OpenAPI
    publishes that as ``content: application/json`` in place of ``schema``."""
    if "schema" in parameter:
        return parameter["schema"], False
    content = (parameter.get("content") or {}).get("application/json")
    if content is not None and "schema" in content:
        return content["schema"], True
    raise SystemExit(
        f"{operation_id}: parameter {parameter['name']!r} has neither a schema "
        "nor an application/json content"
    )


def json_query(operation: dict[str, Any]) -> list[str]:
    """The query parameters an operation takes as JSON."""
    return [
        parameter["name"]
        for parameter in operation.get("parameters", [])
        if parameter["in"] == "query" and parameter_schema(parameter, operation["operationId"])[1]
    ]


def method_source(path: str, verb: str, operation: dict[str, Any], models: set[str]) -> str:
    operation_id = operation["operationId"]
    if not operation_id.isidentifier() or keyword.iskeyword(operation_id):
        raise SystemExit(f"operation id {operation_id!r} cannot be a method name")
    parameters = [p for p in operation.get("parameters", []) if p["in"] in ("path", "query")]
    path_names = [identifier(p["name"], operation_id) for p in parameters if p["in"] == "path"]
    query = [p for p in parameters if p["in"] == "query"]

    required: list[str] = []
    defaulted: list[str] = []
    for parameter in parameters:
        name = identifier(parameter["name"], operation_id)
        annotation = py_type(parameter_schema(parameter, operation_id)[0], models)
        if parameter["in"] == "path" or parameter.get("required"):
            required.append(f"{name}: {annotation}")
        else:
            defaulted.append(f"{name}: {optional(annotation)} = None")
    body = (operation.get("requestBody") or {}).get("content", {}).get("application/json")
    if body is not None:
        annotation = py_type(body["schema"], models)
        if operation["requestBody"].get("required"):
            required.append(f"body: {annotation}")
        else:
            defaulted.append(f"body: {optional(annotation)} = None")

    returns = response_type(operation, models)
    scope = operation["x-plugin-scope"]
    needs = (
        f"``{scope}``"
        if isinstance(scope, str)
        else f"the scope for ``{scope['by']}``"
        + (f", or a tool plug-in's ``<kind>:{scope['tools']}``" if scope.get("tools") else "")
        if "by" in scope
        else f"the tool plug-in's ``<kind>:{scope['access']}`` for ``{scope['tool']}``"
        if "tool" in scope
        else f"for each of its ``{scope['each']}``, the scope its resource names"
        + (f", or a tool plug-in's ``<kind>:{scope['tools']}``" if scope.get("tools") else "")
        if scope.get("each")
        else f"any of its tools' scopes (checked per ``{scope['per']}``)"
    )
    arguments = [
        f'OPERATIONS["{operation_id}"]',
        "path={" + ", ".join(f'"{n}": {n}' for n in path_names) + "}",
    ]
    if query:
        names = [p["name"] for p in query]
        arguments.append("params={" + ", ".join(f'"{n}": {n}' for n in names) + "}")
    if body is not None:
        arguments.append("body=body")
    return (
        f"    async def {operation_id}(\n"
        f"        self{', *, ' if required + defaulted else ''}{', '.join(required + defaulted)}\n"
        f"    ) -> {returns}:\n"
        f'        """{verb.upper()} ``{path}``: {operation.get("summary", operation_id)}. '
        f'Needs {needs}."""\n'
        f"        return await self._call({', '.join(arguments)})\n"
    )


def operations_source(spec: dict[str, Any], header: str, models: set[str]) -> str:
    entries: list[tuple[str, str]] = []
    methods: list[tuple[str, str]] = []
    for path, item in spec["paths"].items():
        for verb, operation in item.items():
            if verb not in ("get", "post", "put", "patch", "delete"):
                continue
            operation_id = operation["operationId"]
            encoded = json_query(operation)
            entries.append(
                (
                    operation_id,
                    f'    "{operation_id}": Operation(\n'
                    f'        "{operation_id}", "{verb.upper()}", "{path}",\n'
                    f"        {scope_expr(operation.get('x-plugin-scope'), operation_id)},\n"
                    f"        {response_type(operation, models)},\n"
                    + (f"        json_query=frozenset({sorted(encoded)!r}),\n" if encoded else "")
                    + "    ),\n",
                )
            )
            methods.append((operation_id, method_source(path, verb, operation, models)))
    ids = [operation_id for operation_id, _ in entries]
    if len(set(ids)) != len(ids):
        raise SystemExit(f"duplicate operation ids: {sorted({i for i in ids if ids.count(i) > 1})}")
    entries.sort()
    methods.sort()

    source = "".join(text for _, text in entries) + "".join(text for _, text in methods)
    used = sorted(name for name in models if re.search(rf"\b{name}\b", source))
    return (
        f"{header}\n"
        '"""Every operation an installed plug-in may call, and one method for each."""\n\n'
        "from __future__ import annotations\n\n"
        "from typing import Any, Literal\n\n"
        f"from {MODELS_IMPORT} import (\n" + "".join(f"    {name},\n" for name in used) + ")\n"
        "from initiative_plugin_sdk.api.runtime import (\n"
        "    Calls,\n    Operation,\n    ScopeAnyOf,\n    ScopeBy,\n    ScopeOfTool,\n)\n\n"
        "OPERATIONS: dict[str, Operation] = {\n" + "".join(text for _, text in entries) + "}\n\n\n"
        "class PluginApi(Calls):\n"
        '    """Initiative\'s plug-in API, as one client\'s actor. Each method checks\n'
        "    its scope, sends one request and validates the answer\n"
        '    (``runtime.py``)."""\n\n' + "\n".join(text for _, text in methods)
    )


def models_source(spec: dict[str, Any], header: str) -> str:
    with tempfile.TemporaryDirectory() as scratch:
        document = Path(scratch) / "plugin-api.json"
        document.write_text(json.dumps(spec), encoding="utf-8")
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "datamodel_code_generator",
                "--input",
                str(document),
                "--input-file-type",
                "openapi",
                "--output-model-type",
                "typing.TypedDict",
                "--target-python-version",
                "3.12",
                "--use-standard-collections",
                "--use-union-operator",
                "--enum-field-as-literal",
                "all",
                "--use-schema-description",
                "--use-field-description",
                "--disable-timestamp",
                "--formatters",
                "builtin",
            ],
            capture_output=True,
            text=True,
        )
    if result.returncode != 0:
        raise SystemExit(f"datamodel-codegen failed:\n{result.stderr.strip()}")
    # Its own header names a temporary file; ours names the source.
    body = re.sub(r"\A(#[^\n]*\n)+\n?", "", result.stdout)
    return f'{header}\n"""The shapes of Initiative\'s plug-in API, one TypedDict per schema."""\n\n{body}'


# ── Resource shapes ─────────────────────────────────────────────────────────

#: A read by id: ``GET /<resource>/{<id>}``, ``calendar-events`` read as
#: ``calendar_events``.
DETAIL_PATH = re.compile(r"/([a-z][a-z-]*)/\{\w+\}")

#: How deep a tree goes. Enough for a task's status's fields; past this a
#: nested object is an opaque ``object``, which also breaks any cycle.
MAX_DEPTH = 4

SCALARS = {"string": "string", "integer": "int", "number": "float", "boolean": "bool"}


def detail_reads(spec: dict[str, Any]) -> dict[str, str]:
    """Each resource a plug-in reads by its id, and the schema its read answers."""
    reads: dict[str, str] = {}
    for path, item in spec["paths"].items():
        match = DETAIL_PATH.fullmatch(path)
        if match is None or "get" not in item:
            continue
        answer = item["get"]["responses"].get("200", {}).get("content", {})
        ref = answer.get("application/json", {}).get("schema", {}).get("$ref")
        if isinstance(ref, str):
            reads[match.group(1).replace("-", "_")] = ref.rsplit("/", 1)[-1]
    return reads


def shape(schema: dict[str, Any], defs: dict[str, Any], depth: int) -> dict[str, Any]:
    """One schema as a tree node: ``type``, and ``enum``, ``nullable``,
    ``fields`` (an object's) or ``item`` (an array's) where they apply."""
    if "$ref" in schema:
        schema = defs.get(schema["$ref"].rsplit("/", 1)[-1], {})
    if "anyOf" in schema:
        arms = [arm for arm in schema["anyOf"] if arm.get("type") != "null"]
        if len(arms) != 1:
            return {"type": "unknown"}  # a union the tree cannot type
        node = shape(arms[0], defs, depth)
        if len(arms) != len(schema["anyOf"]):
            node["nullable"] = True
        return node
    kind = schema.get("type")
    if kind == "string":
        node = {"type": "datetime" if schema.get("format") in ("date-time", "date") else "string"}
        enum = schema.get("enum")
        if isinstance(enum, list) and all(isinstance(value, str) for value in enum):
            node["enum"] = enum
        return node
    if kind in SCALARS:
        return {"type": SCALARS[kind]}
    if kind == "array":
        node: dict[str, Any] = {"type": "array"}
        if isinstance(schema.get("items"), dict) and depth < MAX_DEPTH:
            node["item"] = shape(schema["items"], defs, depth + 1)
        return node
    if kind == "object" or "properties" in schema:
        node = {"type": "object"}
        if isinstance(schema.get("properties"), dict) and depth < MAX_DEPTH:
            node["fields"] = fields(schema["properties"], defs, depth + 1)
        return node
    return {"type": "unknown"}


def fields(properties: dict[str, Any], defs: dict[str, Any], depth: int) -> dict[str, Any]:
    tree: dict[str, Any] = {}
    for name, schema in sorted(properties.items()):
        tree[name] = shape(schema, defs, depth)
        if isinstance(schema.get("description"), str):
            tree[name]["description"] = schema["description"]
    return tree


def edit_changes(spec: dict[str, Any]) -> dict[str, str]:
    """Each kind ``edit_entities`` changes, and the schema its ``changes`` is
    held to: the body of the kind's own ``PATCH``, ``update_<kind>``."""
    operations = {
        operation.get("operationId"): (verb, operation)
        for item in spec["paths"].values()
        for verb, operation in item.items()
        if isinstance(operation, dict)
    }
    edit = operations.get("edit_entities")
    if edit is None:
        return {}
    changes: dict[str, str] = {}
    for kind in edit[1]["x-plugin-scope"]["scopes"]:
        verb, update = operations.get(f"update_{kind}", (None, {}))
        body = update.get("requestBody", {}).get("content", {}).get("application/json", {})
        ref = body.get("schema", {}).get("$ref")
        if verb != "patch" or not isinstance(ref, str):
            raise SystemExit(f"edit_entities takes {kind}, which has no PATCH update_{kind}")
        changes[kind] = ref.rsplit("/", 1)[-1]
    return changes


def resources_source(spec: dict[str, Any], header: str) -> str:
    defs = spec.get("components", {}).get("schemas", {})
    tree = {
        resource: fields(defs[model].get("properties", {}), defs, 1)
        for resource, model in sorted(detail_reads(spec).items())
    }
    changes = {
        kind: fields(defs[model].get("properties", {}), defs, 1)
        for kind, model in sorted(edit_changes(spec).items())
    }
    return (
        f"{header}\n"
        '"""Each resource a plug-in reads by its id, as a field tree, keyed by the\n'
        "``<resource>`` of its ``GET /<resource>/{id}``; and the ``changes``\n"
        "``edit_entities`` takes for each kind, the body of the kind's own update,\n"
        "keyed by Initiative's name for the kind.\n\n"
        'A node is ``{"type": ...}`` (``string``, ``datetime``, ``int``, ``float``,\n'
        "``bool``, ``object``, ``array`` or ``unknown``), with ``enum``, ``nullable``,\n"
        "``description``, an object's ``fields`` and an array's ``item`` where they\n"
        'apply."""\n\n'
        "from typing import Any\n\n"
        f"RESOURCES: dict[str, dict[str, Any]] = {tree!r}\n\n"
        f"CHANGES: dict[str, dict[str, Any]] = {changes!r}\n"
    )


# ── Writing ─────────────────────────────────────────────────────────────────


def header(spec: dict[str, Any]) -> str:
    taken = spec["info"].get("x-initiative-source")
    if isinstance(taken, dict):
        taken = ", ".join(f"{key} {value}" for key, value in taken.items())
    return (
        "# Generated by scripts/generate_plugin_api.py from schemas/plugin-api.json: do not edit.\n"
        + (f"# The contract was taken from Initiative {taken}.\n" if taken else "")
    )


def polished(path: Path, source: str) -> str:
    """``source`` as ruff leaves it at ``path``, with that path's settings."""
    for command in (["check", "--fix", "--quiet"], ["format", "--quiet"]):
        result = subprocess.run(
            [sys.executable, "-m", "ruff", *command, "--stdin-filename", str(path), "-"],
            input=source,
            capture_output=True,
            text=True,
            cwd=PYTHON,
        )
        if result.returncode != 0:
            raise SystemExit(f"ruff {command[0]} {path.name} failed:\n{result.stderr.strip()}")
        source = result.stdout
    return source


def render(spec: dict[str, Any]) -> dict[Path, str]:
    """The three modules ``spec`` generates, by where each is written."""
    top = header(spec)
    models = models_source(spec, top)
    names = set(re.findall(r"^(?:class|type) (\w+)", models, flags=re.MULTILINE))
    modules = {
        MODELS: models,
        OPERATIONS: operations_source(spec, top, names),
        RESOURCES: resources_source(spec, top),
    }
    return {path: polished(path, source) for path, source in modules.items()}


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--check", action="store_true", help="fail if the modules are stale")
    args = parser.parse_args()
    modules = render(json.loads(SPEC.read_text(encoding="utf-8")))
    if args.check:
        stale = [
            path
            for path, text in modules.items()
            if not path.is_file() or path.read_text(encoding="utf-8") != text
        ]
        if stale:
            names = ", ".join(str(path.relative_to(PYTHON)) for path in stale)
            print(
                f"stale: {names}\nrun: uv run python scripts/generate_plugin_api.py",
                file=sys.stderr,
            )
            return 1
        print("the typed client is what schemas/plugin-api.json generates")
        return 0
    for path, text in modules.items():
        path.write_text(text, encoding="utf-8")
    print(f"wrote {PACKAGE.relative_to(PYTHON)}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
