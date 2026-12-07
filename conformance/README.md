# Conformance vectors

The cases every edition of the SDK must answer the same way. The TypeScript
edition runs them in `test/conformance.test.ts`, and the Python edition in
`python/tests/test_conformance.py`. A change to what the SDK checks starts
here: add the case, regenerate, and make every edition pass it.

| File | What it pins |
|---|---|
| `tokens.json` | Verifying Initiative's context, lifecycle and handoff tokens: each refusal's code, the order the checks run in, the leeway, keys published without a `kid`, and a token presented twice |
| `id-token.json` | Sign in with Initiative's ID token, which reaches the person's whole account: what a good one says about each community and place, and each refusal's code |
| `token-endpoint.json` | Telling the token endpoint's refusal from Initiative being unavailable |
| `assertion.json` | Where a plug-in's assertion is addressed when it reaches Initiative at a private address |
| `sign-in-response.json` | Checking the address a person comes back to from Sign in with Initiative before its code is spent |
| `statements.json` | Billing's entitlement statements, checked for one community, with versions numbered by the microsecond |
| `deliveries.json` | Checking what a webhook subscription delivers: each refusal's reason and status, the order the checks run in, the five-minute window, the secret kept per community and subscription, and the envelope handed on |
| `cookies.json` | Reading the plug-in's session cookie, the same way for the session and the CSRF check (the web layer; TypeScript runs it once it has one) |

Each file's `about` says how to run its cases.

The vectors are generated from the keys in `keys/` by
`scripts/generate-conformance.mjs`, and CI fails when the committed files
differ from what it generates:

```sh
npm run generate:conformance
```

The keys in `keys/` are test keys, made for these vectors and used nowhere
else.
