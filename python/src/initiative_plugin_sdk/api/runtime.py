"""What every generated call does around its request (extra ``api``).

A generated method (``operations.py``) names its operation and hands over its
arguments. This module turns them into one request on the client's actor and
one checked answer.

**The scope comes first.** Each operation carries the scope Initiative
publishes for it (``x-plugin-scope``), in one of four shapes: one scope; one
picked by an argument's value (:class:`ScopeBy`), where a value no scope is
mapped to is refused before anything is sent, unless it is a tool plug-in's
kind and the shape takes its tool's scope (``tools``); any of several
(:class:`ScopeAnyOf`), where Initiative decides per item and the token must
hold at least one, or, where the operation says what each item needs and the
call names its items, every one of their scopes (:meth:`Call.item_scopes`);
or a tool plug-in's own (:class:`ScopeOfTool`), named by the kind an argument
carries. The call is not sent unless the token holds them
(:class:`~initiative_plugin_sdk.client.MissingScope`).

**The answer is checked on arrival.** A 2xx body is validated, strictly,
against the operation's response type, by a validator built the first time the
operation answers. A body that does not match raises
:class:`ResponseShapeError` naming the operation and the field. What
Initiative added after this client was generated is not refused, so a newer
Initiative does not break an older plug-in: a key is dropped, and a value
beyond a list's is handed on. Any other status raises
:class:`~initiative_plugin_sdk.client.InitiativeApiError`.

A query parameter Initiative publishes as ``content: application/json`` goes
as one JSON string; every other one goes as it is, a list repeating its key.

**A plug-in may send each call its own way.** Every call is built into a
:class:`Call` and handed to :meth:`Calls.send_call`, which by default checks
the call's scopes against the client's token and sends it there. A plug-in
that asks for a token narrowed to the scopes each call needs overrides
:meth:`~Calls.send_call` (and, for errors of its own,
:meth:`~Calls.call_refused` and :meth:`~Calls.call_misshapen`); the SDK
still builds the request and checks the answer.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from pydantic import TypeAdapter, ValidationError
from pydantic_core import SchemaValidator

from initiative_plugin_sdk.client import InitiativeApiError, MissingScope, grants, path_segment

if TYPE_CHECKING:
    import httpx2

    from initiative_plugin_sdk.client import Client


@dataclass(frozen=True)
class ScopeBy:
    """The scope is picked by the value of one argument."""

    argument: str
    scopes: Mapping[str, str]
    #: For a tool plug-in's kind, which has no scope here, the access its
    #: tool's scope needs (``write``), as :class:`ScopeOfTool` reads it; None
    #: when such a kind is refused.
    tools: str | None = None


@dataclass(frozen=True)
class ScopeAnyOf:
    """Initiative checks a scope per item (``per``); the token holds at least one of ``any_of``.

    With ``each``, the operation also says what each item in the body's list
    ``each`` needs: ``scopes`` by the item's resource (the item up to its last
    ``.``), and for a tool plug-in's kind its tool's scope at ``tools``. An
    item neither reaches, such as another plug-in's event, is Initiative's to
    decide."""

    per: str
    any_of: tuple[str, ...]
    each: str | None = None
    scopes: Mapping[str, str] = field(default_factory=dict)
    tools: str | None = None


@dataclass(frozen=True)
class ScopeOfTool:
    """The scope is the tool plug-in's, ``<tool kind>:<access>``, for the kind
    one argument names. An item's kind is its key, ``.`` and its plug-in's uid,
    as its tool's is, and a plug-in declares one tool: the token's tool scope
    for an item is the one whose kind ends in the same uid."""

    argument: str
    access: str


type Scope = str | ScopeBy | ScopeAnyOf | ScopeOfTool


@dataclass(frozen=True)
class Operation:
    """One route an installed plug-in may call, as Initiative describes it."""

    id: str
    method: str
    #: Relative to the community, ``/c/{community}``.
    path: str
    scope: Scope
    #: What a 2xx body validates against: a model, ``bytes`` for a file, or
    #: ``None`` when the route answers with no body.
    response: Any
    #: The query parameters sent as one JSON string each.
    json_query: frozenset[str] = frozenset()


class ResponseShapeError(Exception):
    """Initiative's answer to an operation is not the shape it publishes."""

    def __init__(self, operation: Operation, error: ValidationError) -> None:
        errors = error.errors(include_url=False, include_input=False)
        first = errors[0]
        field = ".".join(str(part) for part in first["loc"]) or "(the body)"
        more = f" (and {len(errors) - 1} more)" if len(errors) > 1 else ""
        super().__init__(
            f"{operation.id}: Initiative's answer does not match the plug-in API at "
            f"{field}: {first['msg']}{more}"
        )
        self.operation = operation.id
        self.errors = errors


def needed_scopes(
    operation: Operation, arguments: Mapping[str, Any], held: frozenset[str]
) -> frozenset[str]:
    """The scopes that admit a call, any one of them. ``held`` is what the
    token carries, which a tool plug-in's kind is matched against."""
    scope = operation.scope
    if isinstance(scope, str):
        return frozenset({scope})
    if isinstance(scope, ScopeAnyOf):
        return frozenset(scope.any_of)
    if isinstance(scope, ScopeOfTool):
        return _tool_scopes(str(arguments[scope.argument]), scope.access, held)
    value = arguments[scope.argument]
    picked = scope.scopes.get(str(value))
    if picked is not None:
        return frozenset({picked})
    if _picks_tool(scope, arguments):
        return _tool_scopes(str(value), scope.tools or "", held)
    raise MissingScope(f"a scope for {scope.argument}={value!r}")


def _items(scope: ScopeAnyOf, body: Any) -> list[str] | None:
    """The items a call's body names in the list ``scope`` says what each
    needs of, or None when it says nothing or the body names none."""
    items = body.get(scope.each) if scope.each is not None and isinstance(body, Mapping) else None
    return [item for item in items if isinstance(item, str)] if isinstance(items, list) else None


def _item_resource(item: str) -> str:
    return item.rpartition(".")[0]


def _is_kind(resource: str) -> bool:
    """Whether ``resource`` has a tool plug-in's kind's form: a key, ``.``
    and a uid, neither holding a ``.``."""
    return resource.count(".") == 1


def item_scopes(scope: ScopeAnyOf, body: Any, held: frozenset[str]) -> frozenset[str] | None:
    """The scopes the items a call's ``body`` names need, every one of them,
    as ``scope`` maps them, or None when it maps none or the body names no
    items. ``held`` is what the token carries, which a tool plug-in's kind is
    matched against."""
    items = _items(scope, body)
    if items is None:
        return None
    needs: set[str] = set()
    for item in items:
        resource = _item_resource(item)
        mapped = scope.scopes.get(resource)
        if mapped is not None:
            needs.add(mapped)
        elif scope.tools is not None and _is_kind(resource):
            # Any held one admits it; the one asked for is the tool's at the access.
            tool = min(_tool_scopes(resource, scope.tools, held)).rpartition(":")[0]
            needs.add(f"{tool}:{scope.tools}")
    return frozenset(needs)


def _picks_tool(scope: ScopeBy, arguments: Mapping[str, Any]) -> bool:
    """Whether a :class:`ScopeBy` falls to a tool plug-in's scope for this call:
    its argument names a tool plug-in's kind, which it maps no scope to."""
    value = str(arguments[scope.argument])
    return scope.tools is not None and value not in scope.scopes and "." in value


def _tool_scopes(kind: str, access: str, held: frozenset[str]) -> frozenset[str]:
    """The held scopes of the tool a tool plug-in's kind is or sits in, at
    ``access`` (a write scope serving a read)."""
    _key, dot, uid = kind.partition(".")
    accesses = ("write",) if access == "write" else ("read", "write")
    matched = frozenset(
        held_scope
        for held_scope in held
        if dot
        and uid
        and held_scope.rpartition(":")[2] in accesses
        and held_scope.rpartition(":")[0].partition(".")[2] == uid
    )
    if not matched:
        raise MissingScope(f"<tool kind>.{uid}:{access}")
    return matched


_ADAPTERS: dict[str, SchemaValidator] = {}


def response_adapter(operation: Operation) -> SchemaValidator:
    """The validator for an operation's answer, built once per process."""
    adapter = _ADAPTERS.get(operation.id)
    if adapter is None:
        schema = _open_lists(TypeAdapter(operation.response).core_schema)
        adapter = _ADAPTERS[operation.id] = SchemaValidator(schema)
    return adapter


def _open_lists(schema: Any) -> Any:
    """``schema`` with each list of values taking any text, so that one
    Initiative has added is an answer like any other."""
    if isinstance(schema, list | tuple):
        return type(schema)(_open_lists(part) for part in schema)
    if not isinstance(schema, dict):
        return schema
    if schema.get("type") == "literal":
        return {**schema, "type": "str"}
    return {key: _open_lists(part) for key, part in schema.items()}


@dataclass(frozen=True)
class Call:
    """One call to an operation, built and ready to send."""

    operation: Operation
    #: The route, relative to the community, its path parameters quoted.
    path: str
    #: The query, a parameter Initiative publishes as JSON as one JSON
    #: string, and none whose value is ``None``.
    query: Mapping[str, Any]
    body: Any
    #: The call's arguments, path and query, which a scope may be picked by.
    arguments: Mapping[str, Any]

    @property
    def scopes_follow_token(self) -> bool:
        """Whether the scopes that admit the call are read off what the token
        holds (a tool plug-in's): otherwise they are known before any token is."""
        scope = self.operation.scope
        if isinstance(scope, ScopeAnyOf):
            items = _items(scope, self.body) or []
            return scope.tools is not None and any(
                _item_resource(item) not in scope.scopes and _is_kind(_item_resource(item))
                for item in items
            )
        return isinstance(scope, ScopeOfTool) or (
            isinstance(scope, ScopeBy) and _picks_tool(scope, self.arguments)
        )

    def scopes(self, held: frozenset[str] = frozenset()) -> frozenset[str]:
        """The scopes that admit the call, any one of them, or
        :class:`~initiative_plugin_sdk.client.MissingScope` when none can.
        ``held`` is what the token carries, read only when
        :attr:`scopes_follow_token`."""
        return needed_scopes(self.operation, self.arguments, held)

    def item_scopes(self, held: frozenset[str] = frozenset()) -> frozenset[str] | None:
        """For an operation that says what each item it checks needs, and a
        call naming its items, the scopes the call needs every one of, which
        it needs in place of :meth:`scopes`; otherwise None. ``held`` is read
        only when :attr:`scopes_follow_token`."""
        scope = self.operation.scope
        return item_scopes(scope, self.body, held) if isinstance(scope, ScopeAnyOf) else None


class Calls:
    """The base of the generated :class:`PluginApi`: one client, acting as
    whoever it acts as (the installation, at its level, or a member).

    ``client`` may be left out by a plug-in that overrides :meth:`send_call`."""

    def __init__(self, client: Client | None = None) -> None:
        self._client = client

    async def send_call(self, call: Call) -> httpx2.Response:
        """Send ``call``, answering Initiative's response whatever its status.

        By default the call's scopes are checked against what the client's
        token holds (a write scope admitting its read), and nothing is sent
        without one; then it goes on that token. Override this to send each
        call another way, such as on a token asked for with ``call.scopes()``."""
        client = self._client
        if client is None:
            raise TypeError("a PluginApi without a client sends its calls itself (send_call)")
        held = frozenset(await client.scopes())
        every = call.item_scopes(held)
        if every is not None:
            for scope in sorted(every):
                if not grants(held, scope):
                    raise MissingScope(scope)
        else:
            needs = call.scopes(held)
            if not any(grants(held, scope) for scope in needs):
                raise MissingScope(" ".join(sorted(needs)))
        return await client.send(
            call.operation.method, call.path, query=call.query, json_body=call.body
        )

    def call_refused(self, call: Call, response: httpx2.Response) -> Exception:
        """What a call answered with a status of 400 or more raises."""
        try:
            answer = response.json()
        except ValueError:
            answer = None
        return InitiativeApiError.of(response.status_code, answer)

    def call_misshapen(self, call: Call, error: ValidationError) -> Exception:
        """What a call answered in a shape other than its operation's raises."""
        return ResponseShapeError(call.operation, error)

    async def _call(
        self,
        operation: Operation,
        *,
        path: Mapping[str, Any],
        params: Mapping[str, Any] | None = None,
        body: Any = None,
    ) -> Any:
        query = {
            name: json.dumps(value) if name in operation.json_query else value
            for name, value in (params or {}).items()
            if value is not None
        }
        call = Call(
            operation=operation,
            path=operation.path.format_map(
                {
                    name: path_segment(f"{operation.id}: {name}", value)
                    for name, value in path.items()
                }
            ),
            query=query,
            body=body,
            arguments={**path, **query},
        )
        response = await self.send_call(call)
        if response.status_code >= 400:
            raise self.call_refused(call, response)
        if operation.response is None:
            return None
        if operation.response is bytes:
            return response.content
        try:
            return response_adapter(operation).validate_json(response.content, strict=True)
        except ValidationError as exc:
            raise self.call_misshapen(call, exc) from None
