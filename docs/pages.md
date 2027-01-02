# Pages

A page is one of your plug-in's screens, framed by Initiative:

```ts
pages: {
  board: {
    path: "/board",
    name: { en: "Board" },
    scopes: ["initiative"],
    handler: async ({ request, handoff }) => {
      if (!handoff) return servePage(request); // the page's own files
      return startSession(handoff.viewer, handoff.initiative);
    },
  },
},
```

Initiative hands the frame a one-use handoff token. Send it from the page to
any path under the page's as `Authorization: Bearer …`: the SDK verifies it
(type, signature, audience, page, and that it was not used before) and hands the
handler `viewer`, `admin`, `initiative`, `permissions` and a `client` acting
as the installation, narrowed to that initiative.

Send every page with the header that lets Initiative alone frame it: at the
deployment's own address, and in its phone and desktop apps, whose origins are
the same everywhere. In Python, `web.framing.frame_ancestors` writes it.

```text
Content-Security-Policy: frame-ancestors https://initiative.example.com https://studio.beyonders.initiative capacitor://studio.beyonders.initiative capacitor://localhost
```

## Sign in with Initiative

A plug-in with pages may also be opened at its own address, full-window.
People sign in there with their Initiative account and land in one of your
pages; your plug-in keeps no accounts of its own. Name the page and the path
Initiative sends them back to:

```ts
signIn: { page: "board", returnPath: "/signed-in" },
```

The return address is that path on the origin your pages are served from,
matched exactly. The flow is OpenID Connect's authorization code flow, and
`initiative.signIn` is the whole client half:

```ts
const initiative = new Initiative({ baseUrl, publicId, key });

// 1. Send the person to Initiative; keep the rest in your own session.
const { url, ...pending } = initiative.signIn.begin({ redirectUri: "https://board.example.com/signed-in" });
session.pending = pending;
return Response.redirect(url, 302);

// 2. They come back to /signed-in, signed in to their whole account.
const signedIn = await initiative.signIn.complete(request.url, session.pending);
const [community] = signedIn.claims.communities; // every community they may open it in
startSession(signedIn.claims.sub, community, community.places[0], signedIn.refreshToken);

// 3. Before signedIn.expiresAt, renew on the server, for the same sign-in.
const renewed = await initiative.signIn.refresh(refreshToken, { sub });
```

A sign-in reaches the person's whole account: nothing asks them where to open
the plug-in, and they switch community or initiative inside it. The ID token's
`sub` names the sign-in, fresh for each and the same on each of its renewals,
not the person. Its `communities` hold every community where they may open the
plug-in: the person's reference there (`sub`), `community_ref`,
`community_name`, `community_status`, `surface_id`, `community_admin`, and
`places`, the community as a whole or an initiative in it (`initiative_id`,
`initiative_name`, `initiative_moderator`), each with its `permissions`. One
community with one of its places carries what a handoff for that place
carries. Nothing names the person across communities, and nothing says their
name or address.

The ID token's issuer is the deployment's own address, so a handoff is never
accepted as an ID token, nor the other way round. Every renewal asks
Initiative again whether the person is still signed in there, and answers the
communities and places as they stand then: an `invalid_grant` (`SignInError`)
ends your session. To switch place, start a session for another place the
latest ID token lists.
