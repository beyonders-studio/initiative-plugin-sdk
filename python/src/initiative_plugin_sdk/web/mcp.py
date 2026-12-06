"""A plug-in's MCP server: routes of its own API as tools, for an MCP client
signed in as a person (:mod:`~initiative_plugin_sdk.web.oauth`). Extra ``mcp``.

Each tool is **route-backed**: a call goes through the plug-in's real route,
in process, carrying the client's Bearer session, so the route's own checks
(the session, the community's rows and what the member may see and do there)
apply by reuse and are never written again. Which routes are tools is the
plug-in's to say (``tools``); a route it does not name is not one.

A tool is shaped for a model to read:

* It is named after the function that answers its route.
* Its description is the plug-in's (``describe``), or the route's own in
  plain text.
* Its input carries only what a caller supplies: no cookie parameters (the
  client authenticates with its Bearer session), no ``title`` annotations that
  only repeat a field's name, and no definitions nothing references.
* It has no output schema, which is most of what listing the tools sends and
  is there for a client to check answers against, not for a model to read.
* It takes the place it acts in: a required ``organization_id`` and, inside
  an initiative, an ``initiative_id``, sent to the route as
  :data:`~initiative_plugin_sdk.web.sessions.PLACE_ORGANIZATION_HEADER` and
  :data:`~initiative_plugin_sdk.web.sessions.PLACE_INITIATIVE_HEADER`, which
  :meth:`~initiative_plugin_sdk.web.sessions.Sessions.from_request` reads, so
  the route's own signature does not change. A route that has an argument of
  either name already keeps it, and the place's is ``place_organization_id``
  or ``place_initiative_id``. The tools the plug-in names as acting in no
  place (``place_free``) take neither.

:func:`mount` serves the server at the authorization server's MCP path behind
its gate, stateless and answering in JSON, so any replica answers any call.
The tools' routes (:attr:`McpServer.routes`) are what the plug-in's session
check passes as ``mcp_routes`` (:meth:`~initiative_plugin_sdk.web.sessions.Sessions.from_request`),
so a client's session reaches nothing the server does not offer, whether it
goes through the server or around it.

A tool's call to its route carries one header of the client's: the
``Authorization`` the gate checked. Nothing else the client sent reaches the
route; the place headers are the tool's arguments.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass
from typing import Any

import httpx2
from fastapi import FastAPI
from fastapi.routing import APIRoute, iter_route_contexts
from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_request
from fastmcp.server.http import StarletteWithLifespan
from fastmcp.server.providers.openapi import MCPType, RouteMap
from fastmcp.utilities.openapi.models import HTTPRoute
from starlette.types import ASGIApp, Receive, Scope, Send

from initiative_plugin_sdk.web.oauth import VERIFIED_AUTHORIZATION, McpAuthorization
from initiative_plugin_sdk.web.sessions import (
    PLACE_INITIATIVE_HEADER,
    PLACE_ORGANIZATION_HEADER,
    route_key,
)

__all__ = ["McpServer", "ToolFilter", "build_server", "mount", "route_key"]

#: Whether a route is a tool: the route as the server reads it, and the name
#: of the function that answers it.
ToolFilter = Callable[[HTTPRoute, str], bool]

#: How long a tool's call to its route may take, in seconds: a route that
#: reads Initiative may take longer than an HTTP client's usual five.
TOOL_TIMEOUT = 30.0

_SUBSCHEMA_KEYS = ("items", "additionalProperties", "not")
_SUBSCHEMA_LIST_KEYS = ("anyOf", "oneOf", "allOf", "prefixItems")
_SPHINX_ROLE = re.compile(r":(?:func|class|data|meth|attr|mod):`([^`]+)`")
_DOUBLE_BACKTICKS = re.compile(r"``([^`]+)``")
_DEF_REF = re.compile(r'"#/\$defs/([^"]+)"')
#: A tool's place arguments: the name, the header it is sent as, whether it
#: is required, its schema.
_PLACE = (
    (
        "organization_id",
        PLACE_ORGANIZATION_HEADER,
        True,
        {
            "type": "integer",
            "description": "The community to act in: the `organization_id` of one of the "
            "places this plug-in lists for you. Take it from that list, never from elsewhere.",
        },
    ),
    (
        "initiative_id",
        PLACE_INITIATIVE_HEADER,
        False,
        {
            "anyOf": [{"type": "integer"}, {"type": "null"}],
            "description": "The initiative to act in: the `initiative_id` of that same place "
            "in this plug-in's list. Leave it out for a place that is the whole community.",
        },
    ),
)


@dataclass(frozen=True)
class McpServer:
    server: FastMCP
    #: The tools' routes, by :func:`route_key`.
    routes: frozenset[str]
    #: The tools' names.
    tools: frozenset[str]


# --- what a model reads ------------------------------------------------------------


def plain(text: str) -> str:
    """``text`` with its reStructuredText markup reduced to plain backticks."""
    return _DOUBLE_BACKTICKS.sub(r"`\1`", _SPHINX_ROLE.sub(r"`\1`", text))


def _subschemas(schema: Any) -> Iterator[dict[str, Any]]:
    """``schema`` and every schema nested in it. Only schema positions are
    walked, so a property named ``title`` is never taken for an annotation."""
    if not isinstance(schema, dict):
        return
    yield schema
    for sub in (schema.get("properties") or {}).values():
        yield from _subschemas(sub)
    for sub in (schema.get("$defs") or {}).values():
        yield from _subschemas(sub)
    for key in _SUBSCHEMA_KEYS:
        yield from _subschemas(schema.get(key))
    for key in _SUBSCHEMA_LIST_KEYS:
        for sub in schema.get(key) or ():
            yield from _subschemas(sub)


def _prune_unused_defs(schema: dict[str, Any]) -> None:
    """Drop the ``$defs`` entries nothing outside them reaches, in place."""
    defs = schema.get("$defs")
    if not isinstance(defs, dict):
        return
    body = {key: value for key, value in schema.items() if key != "$defs"}
    reached: set[str] = set()
    pending = set(_DEF_REF.findall(json.dumps(body)))
    while pending:
        name = pending.pop()
        if name in reached or name not in defs:
            continue
        reached.add(name)
        pending |= set(_DEF_REF.findall(json.dumps(defs[name])))
    kept = {key: value for key, value in defs.items() if key in reached}
    if kept:
        schema["$defs"] = kept
    else:
        del schema["$defs"]


def _shape(route: HTTPRoute, component: Any, description: str | None) -> None:
    component.description = description or plain(component.description or route.summary or "")
    params = getattr(component, "parameters", None)
    if isinstance(params, dict):
        cookies = {param.name for param in route.parameters if param.location == "cookie"}
        properties = params.get("properties")
        if isinstance(properties, dict):
            for name in cookies:
                properties.pop(name, None)
        if isinstance(params.get("required"), list):
            params["required"] = [name for name in params["required"] if name not in cookies]
        for sub in _subschemas(params):
            if isinstance(sub.get("title"), str):
                del sub["title"]
            if isinstance(sub.get("description"), str):
                sub["description"] = plain(sub["description"])
        _prune_unused_defs(params)
    if getattr(component, "output_schema", None) is not None:
        component.output_schema = None


def _take_place(route: HTTPRoute, component: Any) -> None:
    """Give a tool the place it acts in, as arguments its call sends to the
    route as headers."""
    params = component.parameters
    properties = params.setdefault("properties", {})
    for name, header, required, schema in _PLACE:
        taken = set(properties) | set(route.parameter_map)
        argument = next(
            (candidate for candidate in (name, f"place_{name}") if candidate not in taken), None
        )
        if argument is None:
            raise ValueError(f"tool {component.name} already takes {name} and place_{name}")
        properties[argument] = dict(schema)
        if required:
            params.setdefault("required", []).append(argument)
        route.parameter_map[argument] = {"location": "header", "openapi_name": header}


def _verified_authorization() -> str | None:
    """The ``Authorization`` the gate checked on the MCP request in hand."""
    try:
        state = get_http_request().state
    except RuntimeError:
        return None
    verified = getattr(state, VERIFIED_AUTHORIZATION, None)
    return verified if isinstance(verified, str) else None


async def _forward_authorization(request: httpx2.Request) -> None:
    """Carry the MCP client's session, exactly as the gate checked it, to the
    route a tool calls, so the route authenticates the person who signed the
    client in and never anyone else. Without one the call carries none."""
    verified = _verified_authorization()
    if verified is None:
        request.headers.pop("authorization", None)
    else:
        request.headers["authorization"] = verified


# --- the server ----------------------------------------------------------------------


def build_server(
    app: FastAPI,
    *,
    name: str,
    instructions: str,
    tools: ToolFilter,
    place_free: Collection[str] = (),
    describe: Callable[[str], str | None] | None = None,
    inspect: Callable[[HTTPRoute, Any], None] | None = None,
    timeout: float = TOOL_TIMEOUT,
) -> McpServer:
    """The plug-in's MCP server: each of ``app``'s routes ``tools`` admits,
    as a tool named after the function that answers it. Build it once the
    app's routers are included, so their routes are seen.

    Every tool takes the place it acts in, but those ``place_free`` names,
    which act in none (a catalogue, a preview): their routes read the session
    with :meth:`~initiative_plugin_sdk.web.sessions.Sessions.places_from_request`.
    ``describe`` answers a tool's description by its name, or ``None`` for the
    route's own. ``inspect`` sees each tool as the route made it, before it is
    shaped, output schema and all. Two tools answered by functions of the same
    name are refused: a tool's name is its function's."""
    names: dict[str, str] = {}
    keys: dict[str, str] = {}
    for context in iter_route_contexts(app.routes):
        if not isinstance(context.original_route, APIRoute) or not context.include_in_schema:
            continue
        names[context.unique_id] = str(context.name)
        keys[context.unique_id] = route_key(context.endpoint)

    chosen: dict[str, str] = {}
    refused: list[str] = []

    def route_type(route: HTTPRoute, _: MCPType) -> MCPType:
        name = names.get(route.operation_id or "")
        if name is None or not tools(route, name):
            return MCPType.EXCLUDE
        chosen[route.operation_id or ""] = name
        return MCPType.TOOL

    def shape(route: HTTPRoute, component: Any) -> None:
        if inspect is not None:
            inspect(route, component)
        name = getattr(component, "name", None) or ""
        _shape(route, component, describe(name) if describe is not None else None)
        if name not in place_free:
            try:
                _take_place(route, component)
            except ValueError as problem:
                # Raised once the server is built: the provider would only log it.
                refused.append(str(problem))

    server = FastMCP.from_fastapi(
        app=app,
        name=name,
        instructions=instructions,
        # Default-deny: a route is a tool only when ``tools`` says so.
        route_maps=[RouteMap(mcp_type=MCPType.EXCLUDE)],
        route_map_fn=route_type,
        mcp_component_fn=shape,
        mcp_names=names,
        # The client's headers stay with the MCP request: the route gets only
        # the session, which _forward_authorization sets.
        forward_client_headers=False,
        httpx_client_kwargs={
            "event_hooks": {"request": [_forward_authorization]},
            "timeout": timeout,
        },
    )
    tool_names = list(chosen.values())
    repeated = sorted({tool for tool in tool_names if tool_names.count(tool) > 1})
    if repeated:
        raise ValueError(f"two tools would share a name: {repeated}")
    if refused:
        raise ValueError("; ".join(refused))
    unknown = sorted(set(place_free) - set(tool_names))
    if unknown:
        raise ValueError(f"place_free names no tool: {unknown}")
    return McpServer(
        server=server,
        routes=frozenset(keys[operation] for operation in chosen),
        tools=frozenset(tool_names),
    )


class BarePath:
    """Serves ``path`` as ``path/``: a mount matches only the spelling with
    the slash, and MCP clients differ over which one they send. Plain ASGI,
    so a streamed answer passes through."""

    def __init__(self, app: ASGIApp, *, path: str) -> None:
        self.app = app
        self.path = path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] == self.path:
            scope = {**scope, "path": f"{self.path}/"}
        await self.app(scope, receive, send)


def mount(
    app: FastAPI, server: McpServer, authorization: McpAuthorization
) -> StarletteWithLifespan:
    """Serve ``server`` at the authorization server's MCP path behind its
    gate, and the authorization server's routes beside it. Mount it once
    every router is included and before any catch-all route. Answers the
    server's own app, whose lifespan must run while ``app``'s does."""
    served = server.server.http_app(
        path="/",
        stateless_http=True,
        json_response=True,
        # Every call carries its own Bearer session, never a cookie, and the
        # gate checks it before the server is reached.
        host_origin_protection=False,
    )
    app.router.routes.extend(authorization.routes)
    app.mount(authorization.mcp_path, authorization.gate(served))
    app.add_middleware(BarePath, path=authorization.mcp_path)
    return served
