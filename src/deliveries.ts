/**
 * Hearing Initiative's changes: the deliveries a webhook subscription sends.
 *
 * A plug-in subscribes on its installation token (`client.api.createSubscription`)
 * to event types such as `calendar_events.updated`, at a public `https` address
 * of its own, and keeps the subscription's `id` and the `hmac_secret` Initiative
 * answers once, never again. Initiative then POSTs one envelope per transaction
 * that touched what it subscribed to: identifiers and the names of the columns
 * that changed, never their values. It retries until the plug-in answers 2xx,
 * and every retry of one batch carries the same event id.
 *
 * A delivery is checked in two steps, and refused at the first failure:
 *
 * {@link readDelivery}, before anything has vouched for the sender:
 *
 * 1. the body is at most {@link DELIVERY_MAX_BYTES} (`too-large`);
 * 2. it carries `X-Initiative-Timestamp`, a whole number of seconds,
 *    `X-Initiative-Signature` and `X-Initiative-Event-ID` (`headers`);
 * 3. the timestamp is within {@link DELIVERY_SKEW_SECONDS} of now, either way
 *    (`stale`): a retry is signed afresh, so an old one is a replay;
 * 4. the body is a JSON object naming its `event_id`, `subscription_id` and
 *    `community_ref` (`malformed`), and its `event_id` is the header's
 *    (`event-id`).
 *
 * It answers the two things the plug-in finds its secret by: the community, by
 * the plug-in's own reference for it, and the subscription's id. Initiative
 * numbers subscriptions in each community apart, so the pair is the key: a
 * lookup by the id alone would test another community's secret. Then
 * {@link ReceivedDelivery.verify}, given that secret:
 *
 * 5. there is one (`subscription`): the plug-in keeps no such subscription;
 * 6. the signature, HMAC-SHA256 over `timestamp + "." + body` as received,
 *    compared in constant time (`signature`);
 * 7. every change is one the plug-in can act on (`changes`).
 *
 * Only then is the envelope handed on. The community it names is the one the
 * secret was kept for, so a delivery can speak only for its own community; an
 * initiative a subscription was narrowed to is the plug-in's to hold it to,
 * from what it kept, not from the body. A repeated event id is a retry of a
 * batch already seen: answer it 2xx and do nothing more, or make the work one
 * that can run twice. Answer at once and do the work after: Initiative waits
 * 15 seconds for an answer.
 */

import { createHmac, timingSafeEqual } from "node:crypto";

/** The largest body read: a batch is at most fifty changes, and a plug-in event's payload at most 8 KiB. */
export const DELIVERY_MAX_BYTES = 1024 * 1024;
/** How far a delivery's timestamp may be from now, either way, in seconds. */
export const DELIVERY_SKEW_SECONDS = 300;
export const DELIVERY_TIMESTAMP_HEADER = "x-initiative-timestamp";
export const DELIVERY_SIGNATURE_HEADER = "x-initiative-signature";
export const DELIVERY_EVENT_ID_HEADER = "x-initiative-event-id";

/** Why a delivery was refused. */
export type DeliveryRefusal =
  | "too-large"
  | "headers"
  | "stale"
  | "malformed"
  | "event-id"
  | "subscription"
  | "signature"
  | "changes";

/**
 * The status to answer each refusal with. A refused delivery is retried, so
 * every one is an error; a stale timestamp and a bad signature both answer
 * 401, so a forger can't tell which failed.
 */
export const DELIVERY_REFUSAL_STATUS: Record<DeliveryRefusal, number> = {
  "too-large": 413,
  headers: 400,
  stale: 401,
  malformed: 400,
  "event-id": 400,
  subscription: 404,
  signature: 401,
  changes: 400,
};

const REASONS: Record<DeliveryRefusal, string> = {
  "too-large": `the delivery is larger than ${DELIVERY_MAX_BYTES} bytes`,
  headers: "the delivery lacks its timestamp, signature or event id, or its timestamp is not whole seconds",
  stale: `the delivery's timestamp is more than ${DELIVERY_SKEW_SECONDS} seconds from now`,
  malformed: "the delivery is not an envelope naming its event, subscription and community",
  "event-id": "the delivery's event id header is not its envelope's",
  subscription: "the plug-in keeps no such subscription",
  signature: "the delivery's signature does not verify under the subscription's secret",
  changes: "a change in the delivery is not one Initiative sends",
};

/** A refused delivery: `reason` is why, `status` what to answer, `message` says it in words. */
export class DeliveryError extends Error {
  readonly status: number;
  constructor(readonly reason: DeliveryRefusal) {
    super(REASONS[reason]);
    this.name = "DeliveryError";
    this.status = DELIVERY_REFUSAL_STATUS[reason];
  }
}

/** A change to one of Initiative's rows, or to the community itself. */
export interface ResourceChange {
  kind: "resource";
  /** Such as `calendar_events.updated`. */
  eventType: string;
  /** `created`, `updated` or `deleted`; a restore arrives as `created`. */
  action: string;
  /** The initiative it is in; null for one about none. */
  initiativeId: number | null;
  /**
   * The row: `type` as its routes name it, and its id. A change to the community
   * itself (someone joined or left it) names it by the envelope's `communityRef`.
   */
  resource: { type: string; id: number | string };
  /** The addressable rows between it and its initiative, innermost first. */
  parents: { type: string; id: number }[];
  /** The names of the columns that changed; read the row back for their values. */
  changed: string[];
  /** The person the change is about, by the plug-in's reference, where it may be told. */
  personRef: string | null;
}

/** An event an installed plug-in emitted. */
export interface PluginEvent {
  kind: "plugin";
  eventType: string;
  initiativeId: number | null;
  /** The emitter's public id; null for one of Initiative's own. */
  plugin: string | null;
  payload: Record<string, unknown>;
}

export type DeliveryChange = ResourceChange | PluginEvent;

/** A delivery that verified. */
export interface Delivery {
  /** The same for every retry of one batch. */
  eventId: string;
  subscriptionId: number;
  /** The community, by the plug-in's own reference for it. */
  communityRef: string;
  /** Who wrote the change, by the plug-in's reference; null for none, such as a plug-in. */
  actorRef: string | null;
  /** The public id of the plug-in whose request wrote it, so a plug-in can tell its own writes. */
  actorPlugin: string | null;
  /** When the transaction happened, ISO 8601. */
  occurredAt: string | null;
  changes: DeliveryChange[];
}

/** The headers a delivery arrived with: a fetch `Headers`, or Node's, by name in any case. */
export type DeliveryHeaders =
  | { get(name: string): string | null }
  | Record<string, string | string[] | undefined>;

export interface ReadDeliveryOptions {
  /** Now, in seconds since the epoch. Default: the clock. */
  now?: number;
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const isWhole = (value: unknown): value is number => typeof value === "number" && Number.isSafeInteger(value);
const isText = (value: unknown): value is string => typeof value === "string" && value.length > 0;
const textOrNull = (value: unknown): string | null => (typeof value === "string" ? value : null);

function header(headers: DeliveryHeaders, name: string): string | null {
  if ("get" in headers && typeof headers.get === "function") return headers.get(name);
  const record = headers as Record<string, string | string[] | undefined>;
  for (const [key, value] of Object.entries(record)) {
    if (key.toLowerCase() === name) return Array.isArray(value) ? (value.length === 1 ? value[0] : null) : (value ?? null);
  }
  return null;
}

/**
 * A delivery read but not yet verified: only what its secret is found by.
 * Nothing else is handed on until {@link verify} passes.
 */
export class ReceivedDelivery {
  /** @internal */
  constructor(
    readonly communityRef: string,
    readonly subscriptionId: number,
    private readonly timestamp: string,
    private readonly signature: string,
    private readonly body: Uint8Array,
    private readonly envelope: Record<string, unknown>,
  ) {}

  /**
   * The delivery, once it verifies under `secret`: the one the plug-in keeps
   * for {@link communityRef}'s subscription {@link subscriptionId}, or
   * nothing when it keeps none. Throws {@link DeliveryError}.
   */
  verify(secret: string | null | undefined): Delivery {
    if (!secret) throw new DeliveryError("subscription");
    const expected = Buffer.from(
      `sha256=${createHmac("sha256", secret).update(`${this.timestamp}.`).update(this.body).digest("hex")}`,
    );
    const given = Buffer.from(this.signature);
    if (given.length !== expected.length || !timingSafeEqual(given, expected)) {
      throw new DeliveryError("signature");
    }
    const envelope = this.envelope;
    return {
      eventId: envelope.event_id as string,
      subscriptionId: this.subscriptionId,
      communityRef: this.communityRef,
      actorRef: textOrNull(envelope.actor_ref),
      actorPlugin: textOrNull(envelope.actor_plugin),
      occurredAt: textOrNull(envelope.occurred_at),
      changes: changesOf(envelope.changes, this.communityRef),
    };
  }
}

/**
 * Read a delivery: its headers and its body, exactly the bytes received.
 * Answers what its secret is found by; throws {@link DeliveryError}.
 */
export function readDelivery(headers: DeliveryHeaders, body: Uint8Array, options: ReadDeliveryOptions = {}): ReceivedDelivery {
  if (body.byteLength > DELIVERY_MAX_BYTES) throw new DeliveryError("too-large");
  const timestamp = header(headers, DELIVERY_TIMESTAMP_HEADER);
  const signature = header(headers, DELIVERY_SIGNATURE_HEADER);
  const eventId = header(headers, DELIVERY_EVENT_ID_HEADER);
  if (!timestamp || !/^\d{1,15}$/.test(timestamp) || !signature || !eventId) throw new DeliveryError("headers");
  const now = options.now ?? Date.now() / 1000;
  if (Math.abs(now - Number(timestamp)) > DELIVERY_SKEW_SECONDS) throw new DeliveryError("stale");
  let envelope: unknown;
  try {
    // Fatal, and keeping a byte-order mark, so a body Python's parser refuses is refused here too.
    envelope = JSON.parse(new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(body));
  } catch {
    throw new DeliveryError("malformed");
  }
  if (
    !isRecord(envelope) ||
    !isText(envelope.event_id) ||
    !isWhole(envelope.subscription_id) ||
    envelope.subscription_id < 1 ||
    !isText(envelope.community_ref)
  ) {
    throw new DeliveryError("malformed");
  }
  if (envelope.event_id !== eventId) throw new DeliveryError("event-id");
  return new ReceivedDelivery(envelope.community_ref, envelope.subscription_id, timestamp, signature, body, envelope);
}

function changesOf(raw: unknown, communityRef: string): DeliveryChange[] {
  if (!Array.isArray(raw) || raw.length === 0) throw new DeliveryError("changes");
  return raw.map((item) => {
    if (!isRecord(item) || !isText(item.event_type)) throw new DeliveryError("changes");
    const initiativeId = item.initiative_id ?? null;
    if (initiativeId !== null && !isWhole(initiativeId)) throw new DeliveryError("changes");
    if (!("resource" in item)) {
      // A plug-in's event names no row: its payload is the event.
      if (!isRecord(item.payload) || !(item.plugin === null || item.plugin === undefined || isText(item.plugin))) {
        throw new DeliveryError("changes");
      }
      return { kind: "plugin", eventType: item.event_type, initiativeId, plugin: item.plugin ?? null, payload: item.payload };
    }
    const resource = item.resource;
    if (!isRecord(resource) || !isText(resource.type) || !isText(item.action)) throw new DeliveryError("changes");
    // The community itself is named by the envelope's reference, never by an id.
    if (!(isWhole(resource.id) || resource.id === communityRef)) throw new DeliveryError("changes");
    const parents = item.parents ?? [];
    const changed = item.changed ?? [];
    if (
      !Array.isArray(parents) ||
      !parents.every((parent) => isRecord(parent) && isText(parent.type) && isWhole(parent.id)) ||
      !Array.isArray(changed) ||
      !changed.every((name) => typeof name === "string") ||
      !(item.person_ref === undefined || item.person_ref === null || isText(item.person_ref))
    ) {
      throw new DeliveryError("changes");
    }
    return {
      kind: "resource",
      eventType: item.event_type,
      action: item.action,
      initiativeId,
      resource: { type: resource.type, id: resource.id as number | string },
      parents: parents.map((parent) => ({ type: parent.type as string, id: parent.id as number })),
      changed: changed as string[],
      personRef: textOrNull(item.person_ref),
    };
  });
}
