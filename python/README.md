# initiative-plugin-sdk for Python

The Python edition of the [Initiative](https://github.com/beyonders-studio/initiative)
plug-in SDK. It is the same SDK as the TypeScript one in this repository: both
are released at one version and held to the same vectors in
[`../conformance`](../conformance), so they verify the same tokens the same
way, tell Initiative refusing from Initiative being down the same way, and
read the same cookies.

It is for a **container plug-in** written in Python: a service Initiative
calls, that calls Initiative back. A plug-in Initiative runs from its manifest
alone needs no code; build its manifest with the TypeScript CLI.

```sh
uv add "initiative-plugin-sdk[server,api]"   # add sql for sign-in renewal chains
```

Python 3.12 or later. The core needs only `cryptography` and `httpx2`.

| Module | Holds | Extra |
|---|---|---|
| `initiative_plugin_sdk.keys` | The plug-in's Ed25519 key, its JWKS, signing | |
| `initiative_plugin_sdk.tokens` | Verifying Initiative's context, lifecycle, handoff and ID tokens; spent tokens | |
| `initiative_plugin_sdk.statements` | Billing's entitlement statements | |
| `initiative_plugin_sdk.client` | Calling Initiative as an installation or a member | |
| `initiative_plugin_sdk.sign_in` | Sign in with Initiative, the client half | |
| `initiative_plugin_sdk.api` | A typed method for every route of the plug-in API (`client.api`) | `api` |
| `initiative_plugin_sdk.server` | The routes Initiative calls, as Starlette routes | `server` |
| `initiative_plugin_sdk.web` | Sessions, CSRF and sealing for the plug-in's own pages | `server` |
| `initiative_plugin_sdk.web.renewals` | Sign-in renewal chains, each renewal spent once | `sql` |
| `initiative_plugin_sdk.web.oauth` | The authorization server an MCP client signs in through | `server` |
| `initiative_plugin_sdk.web.mcp` | The plug-in's MCP server: its own FastAPI routes as tools | `mcp` |

## Taking Initiative's calls

```python
from initiative_plugin_sdk.server import EndpointCall, HookCall, Platform
from initiative_plugin_sdk.statements import EntitlementStatements
from initiative_plugin_sdk.tokens import TokenVerifier


async def installed(
    call: HookCall,
) -> None: ...  # call.community_ref is the community, from the verified token only


async def open_tickets(call: EndpointCall) -> dict:
    return {"open": 3}


platform = Platform(
    verifier=TokenVerifier(public_id="acme.tracker", base_url="http://initiative:8173"),
    spent=my_spent_tokens,  # shared by every replica: see below
    hooks={"installed": installed},
    endpoints={"plugin.acme.tracker.open-tickets": open_tickets},
    statements=EntitlementStatements(listing_uid="K7M2QX8N4TVB9C"),
)
app.router.routes.extend(platform.routes())
```

Every call's token is verified and **spent** before its body is read:
Initiative signs a fresh token for every call and every retry, so a token
seen twice is refused. The default record is the process's own; a plug-in run
as more than one replica gives them a store they share, anything with
`async spend(jti, until, *, community_ref) -> bool` that records a `jti` and
answers whether it was new, in one step:

```sql
INSERT INTO spent_tokens (jti, community_ref, expires_at)
VALUES (:jti, :community_ref, to_timestamp(:until))
ON CONFLICT (jti) DO NOTHING RETURNING jti
```

## Calling Initiative

```python
from initiative_plugin_sdk.client import Initiative
from initiative_plugin_sdk.keys import load_private_key

initiative = Initiative(
    base_url="http://initiative:8173/api/v1",  # where the plug-in reaches it
    public_base_url="https://initiative.example.com/api/v1",  # its public address
    public_id="acme.tracker",
    key=load_private_key(os.environ["INITIATIVE_PLUGIN_PRIVATE_KEY"]),
)
client = initiative.as_installation(community_ref, initiative=4)
task = await client.api.read_task(task_id=7)
await client.emit_event("plugin.acme.tracker.ticket-closed", {"id": 7})
```

`public_base_url` matters when the plug-in reaches Initiative at a private
address: Initiative takes an assertion only when it is addressed to its public
token endpoint.

| Error | When | |
|---|---|---|
| `InitiativeRefused` | the token endpoint refused (`invalid_grant`, `invalid_target`, …) | Uninstalled, or removed from that initiative: stop, don't retry |
| `ConsentRequired` | a member's consent is missing | |
| `InitiativeApiError` | the API answered with an error status | `retryable` for 408, 429 and 5xx |
| `InitiativeUnavailable` | no answer, a timeout, or the token endpoint answering 408, 429 or 5xx, or an error naming no OAuth error | Try again later |
| `MissingScope` | the token does not hold the call's scope | Nothing was sent |

## The plug-in's own pages

`web.sessions.Sessions` mints the plug-in's session from a handoff or a
sign-in. `from_request` takes each session only the way it was made to travel:
`frame` and `browser` sessions in the cookie, `device` and `mcp` as a Bearer
token, and an MCP client's only on the routes named as tools (`mcp_routes`).
`web.csrf.SameOriginOnly` refuses an unsafe request carrying the plug-in's
cookie from another site. `web.renewals.RenewalChains` keeps Sign in with
Initiative going with renewals each spent once: one presented again ends the
whole chain. A refused renewal raises `SignInEnded`, whose `ended_now` says
whether that presentation ended the sign-in or found it already ended.

## An MCP server

An assistant on the person's computer reaches the plug-in as an MCP client,
signed in as the person through Sign in with Initiative.

`web.oauth.McpAuthorization` is the OAuth 2.1 authorization server it signs in
through: registration, authorize, token and revocation, and their metadata.
It takes only loopback redirect URIs and PKCE `S256`, and it mints the
client's session itself (`via` `mcp`, no longer than Initiative's ID token).
The plug-in gives it its sign-in as an `McpSignIns`:

- `start` sends the person to Initiative. At the plug-in's return path, the
  plug-in admits them, opens a renewal chain for client `mcp` and the pending
  sign-in's `client_key`, and answers `signed_in`, or `refused`.
- `renew` spends a renewal through the chain and answers `Admitted`.
- `end` ends a sign-in.
- `spend` records a code as spent once.

`web.mcp.build_server` makes the plug-in's FastAPI routes tools, only those its
`tools` filter names, each named after its function and shaped for a model.
`mount` serves it behind the authorization server's gate. Pass the server's
`routes` as `Sessions.from_request`'s `mcp_routes`, with `route_key` of the
matched endpoint as `route`, so a client's session reaches only the tools.

## Developing

```sh
uv sync
uv run pytest           # TEST_POSTGRES_URL for the renewal chains
uv run ruff check && uv run ruff format --check && uv run ty check src
uv run python scripts/generate_plugin_api.py   # after schemas/plugin-api.json changes
```
