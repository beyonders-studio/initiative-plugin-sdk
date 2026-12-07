# Hearing Initiative's changes

A plug-in that has to know when a community's content changes subscribes to
it, and Initiative delivers each change to the plug-in's address. A delivery
is identifiers and the names of the columns that changed, never their values:
the plug-in reads what it needs back through the plug-in API, on its own
token, where every check applies.

Initiative's outbox does the delivering. It sends one envelope for each
transaction that touched what the subscription asked for. It retries until the
plug-in answers 2xx, waiting longer each time, and gives up after the last.
Every retry of one batch carries the same event id. Each delivery is signed
with the subscription's secret. The SDK checks deliveries
(`readDelivery`, `read_delivery`). Keeping subscriptions and secrets, and doing
the work, is the plug-in's.

## Subscribe

Subscribe as the installation, to the event types you need, at a public
`https` address of yours: Initiative delivers to nothing else. Each event type
needs the read scope of its tool: `calendar_events.*` needs `calendars:read`.
`fields` narrows `updated` to changes of those columns. `initiative_id`
narrows the subscription to one initiative; without it, it hears every
initiative the plug-in is placed in.

```ts
const client = initiative.asInstallation(communityRef);
const { id, hmac_secret } = await client.api.createSubscription({
  body: {
    target_url: "https://tracker.example.com/initiative/deliveries",
    event_types: ["calendar_events.created", "calendar_events.updated", "calendar_events.deleted"],
    fields: ["title", "start_at", "end_at", "calendar_id"],
  },
});
```

```python
client = initiative.as_installation(community_ref)
created = await client.api.create_subscription(
    body={
        "target_url": "https://tracker.example.com/initiative/deliveries",
        "event_types": ["calendar_events.created", "calendar_events.updated", "calendar_events.deleted"],
        "fields": ["title", "start_at", "end_at", "calendar_id"],
    }
)
```

Initiative answers the secret once and never shows the plug-in its
subscription again, so keep these yourself:

- the community, by your reference for it, and the subscription's `id`.
  Initiative numbers subscriptions in each community apart, so the pair is
  the key, never the id alone;
- the secret, encrypted at rest (the Python edition's `web.sealing` does it);
- the address you registered. When yours moves, point each subscription at
  the new one with `updateSubscription` (`update_subscription`); until you do,
  its deliveries go where nothing listens;
- the initiative you narrowed it to, if any.

Take the subscription away with `deleteSubscription` (`delete_subscription`)
when you no longer need it. When a community removes the plug-in, Initiative
stops its deliveries there; forget what you kept for that community.

## Receive

Read the delivery from its headers and the exact bytes of its body, look up
the secret you keep for the community and subscription it names, and verify
it. A body re-serialized by a framework no longer matches its signature: read
it raw.

```ts
import { DeliveryError, readDelivery } from "initiative-plugin-sdk/server";

app.post("/initiative/deliveries", async (request, reply) => {
  try {
    const received = readDelivery(request.headers, request.rawBody);
    const delivery = received.verify(await secretFor(received.communityRef, received.subscriptionId));
    await queue(delivery);
    return reply.code(202).send();
  } catch (error) {
    if (error instanceof DeliveryError) return reply.code(error.status).send({ detail: error.reason });
    throw error;
  }
});
```

```python
from initiative_plugin_sdk.deliveries import DeliveryRefused, read_delivery


@app.post("/initiative/deliveries")
async def deliveries(request: Request) -> Response:
    try:
        received = read_delivery(request.headers, await request.body())
        delivery = received.verify(await secret_for(received.community_ref, received.subscription_id))
    except DeliveryRefused as refused:
        return JSONResponse({"detail": refused.reason}, status_code=refused.status)
    await queue(delivery)
    return Response(status_code=202)
```

A delivery is refused at the first check it fails, and the refusal says what
to answer:

| Reason | Status | When |
|---|---|---|
| `too-large` | 413 | The body is over 1 MiB. Initiative's are a few kilobytes. Cap what your framework reads too |
| `headers` | 400 | `X-Initiative-Timestamp`, `X-Initiative-Signature` or `X-Initiative-Event-ID` is missing, or the timestamp is not whole seconds |
| `stale` | 401 | The timestamp is more than five minutes from now, either way. A retry is signed afresh, so an old one is a replay |
| `malformed` | 400 | The body is not a JSON object naming its `event_id`, `subscription_id` and `community_ref` |
| `event-id` | 400 | The event id header is not the envelope's |
| `subscription` | 404 | You keep no secret for that community's subscription |
| `signature` | 401 | HMAC-SHA256 over `timestamp + "." + body` is not the signature |
| `changes` | 400 | A change is not one Initiative sends |

Nothing is handed on before the signature verifies. Until then the read
answers only the community and the subscription, to find the secret by.

## Act

- **Answer at once and do the work after.** Initiative waits 15 seconds for
  an answer, and a batch can hold fifty changes.
- **A repeated event id is a retry of a batch already taken.** Answer it 2xx
  and do nothing more: keep the ids you've taken, or make the work one that
  can run twice. Reading the changed rows back and keeping what they say now
  can run twice.
- **Take the community from the subscription you kept**, which is the one the
  secret proved. A delivery can speak for no other.
- **Hold a narrowed subscription to its initiative** from what you kept, not
  from the body: drop a change about another, rather than refusing the batch,
  which would be retried until Initiative gave up.
- **Read the row back** for what changed. A change carries the names of the
  columns in `changed`, never their values. A row moved to the trash arrives
  as `deleted`, and one restored as `created`.
- **Keep a catch-up.** A delivery Initiative gave up on, or one sent while the
  plug-in was down past every retry, is not sent again. Read what matters
  again on a schedule.

Each change is one of two kinds:

- `resource`: a change to one of Initiative's rows: its `eventType`
  (`event_type`), `action`, `initiativeId`, `resource` (its type, as its routes
  name it, and its id), the `parents` between it and its initiative, the
  columns `changed`, and `personRef`, the person it is about where the plug-in
  may be told. A change to the community itself, someone joining or leaving
  it, names it by the envelope's `communityRef` rather than an id.
- `plugin`: an event an installed plug-in emitted: its `plugin`, null for one
  of Initiative's own, and its `payload`.

The envelope also names who wrote the change (`actorRef`, by your reference
for them) and which plug-in's request did (`actorPlugin`), so you can tell
your own writes, and when (`occurredAt`).
