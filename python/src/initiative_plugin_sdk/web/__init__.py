"""What a plug-in's own pages need beside Initiative's protocol (extra ``server``).

| Module | Holds |
|---|---|
| :mod:`~initiative_plugin_sdk.web.sessions` | The plug-in's sessions: minted from a handoff or a sign-in, carried in a cookie or as a Bearer token, each only the way it was made to travel |
| :mod:`~initiative_plugin_sdk.web.csrf` | Refusing an unsafe request that carries the plug-in's cookie from another site |
| :mod:`~initiative_plugin_sdk.web.framing` | Who may frame the plug-in's pages: Initiative, its phone and desktop apps included |
| :mod:`~initiative_plugin_sdk.web.problems` | What a refusal is answered with: the standard error body (RFC 9457), for the plug-in's own routes too |
| :mod:`~initiative_plugin_sdk.web.sealing` | Sealing what the plug-in hands out and reads back |
| :mod:`~initiative_plugin_sdk.web.renewals` | Sign in with Initiative's renewals, each spent once, in a chain (extra ``sql``) |
| :mod:`~initiative_plugin_sdk.web.oauth` | The plug-in as the OAuth authorization server its MCP clients sign in through |
| :mod:`~initiative_plugin_sdk.web.mcp` | The plug-in's MCP server: its own routes as tools, behind that server's gate (extra ``mcp``) |
"""
