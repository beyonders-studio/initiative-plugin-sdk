"""Build a plug-in for Initiative in Python.

| Module | Holds |
|---|---|
| :mod:`initiative_plugin_sdk.keys` | The plug-in's Ed25519 key, its JWKS, and signing |
| :mod:`initiative_plugin_sdk.tokens` | Verifying Initiative's context, lifecycle, handoff and ID tokens; spent tokens |
| :mod:`initiative_plugin_sdk.statements` | Billing's entitlement statements |
| :mod:`initiative_plugin_sdk.deliveries` | Checking what a webhook subscription delivers |
| :mod:`initiative_plugin_sdk.client` | Calling Initiative as an installation or a member |
| :mod:`initiative_plugin_sdk.sign_in` | Sign in with Initiative, the client half |
| :mod:`initiative_plugin_sdk.server` | The routes Initiative calls, as an ASGI app (extra ``server``) |
| :mod:`initiative_plugin_sdk.web` | Sessions, CSRF and sign-in renewal chains for the plug-in's own pages (extra ``server``) |

The TypeScript edition (``initiative-plugin-sdk`` on npm) is the same SDK:
both are released at one version and held to the vectors in ``conformance/``.
"""

__version__ = "11.5.3"
