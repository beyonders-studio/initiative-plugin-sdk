"""Hearing Initiative's changes: the deliveries a webhook subscription sends.

A plug-in subscribes on its installation token (``createSubscription``,
``POST /webhooks/subscriptions``) to event types such as
``calendar_events.updated``, at a public ``https`` address of its own, and
keeps the subscription's ``id`` and the ``hmac_secret`` Initiative answers
once, never again. Initiative then POSTs one envelope per transaction that
touched what it subscribed to: identifiers and the names of the columns that
changed, never their values. It retries until the plug-in answers 2xx, and
every retry of one batch carries the same event id.

A delivery is checked in two steps, and refused at the first failure with a
:data:`DeliveryRefusal`.

:func:`read_delivery`, before anything has vouched for the sender:

1. the body is at most :data:`DELIVERY_MAX_BYTES` (``too-large``);
2. it carries ``X-Initiative-Timestamp``, a whole number of seconds,
   ``X-Initiative-Signature`` and ``X-Initiative-Event-ID`` (``headers``);
3. the timestamp is within :data:`DELIVERY_SKEW_SECONDS` of now, either way
   (``stale``): a retry is signed afresh, so an old one is a replay;
4. the body is a JSON object naming its ``event_id``, ``subscription_id`` and
   ``community_ref`` (``malformed``), and its ``event_id`` is the header's
   (``event-id``).

It answers the two things the plug-in finds its secret by: the community, by
the plug-in's own reference for it, and the subscription's id. Initiative
numbers subscriptions in each community apart, so the pair is the key: a
lookup by the id alone would test another community's secret. Then
:meth:`ReceivedDelivery.verify`, given that secret:

5. there is one (``subscription``): the plug-in keeps no such subscription;
6. the signature, HMAC-SHA256 over ``timestamp + "." + body`` as received,
   compared in constant time (``signature``);
7. every change is one the plug-in can act on (``changes``).

Only then is the envelope handed on. The community it names is the one the
secret was kept for, so a delivery can speak only for its own community; an
initiative a subscription was narrowed to is the plug-in's to hold it to, from
what it kept, not from the body. A repeated event id is a retry of a batch
already seen: answer it 2xx and do nothing more, or make the work one that can
run twice. Answer at once and do the work after: Initiative waits 15 seconds
for an answer.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

#: The largest body read: a batch is at most fifty changes, and a plug-in
#: event's payload at most 8 KiB.
DELIVERY_MAX_BYTES = 1024 * 1024
#: How far a delivery's timestamp may be from now, either way, in seconds.
DELIVERY_SKEW_SECONDS = 300
DELIVERY_TIMESTAMP_HEADER = "x-initiative-timestamp"
DELIVERY_SIGNATURE_HEADER = "x-initiative-signature"
DELIVERY_EVENT_ID_HEADER = "x-initiative-event-id"

DeliveryRefusal = Literal[
    "too-large",
    "headers",
    "stale",
    "malformed",
    "event-id",
    "subscription",
    "signature",
    "changes",
]

#: The status to answer each refusal with. A refused delivery is retried, so
#: every one is an error; a stale timestamp and a bad signature both answer
#: 401, so a forger can't tell which failed.
DELIVERY_REFUSAL_STATUS: Mapping[DeliveryRefusal, int] = {
    "too-large": 413,
    "headers": 400,
    "stale": 401,
    "malformed": 400,
    "event-id": 400,
    "subscription": 404,
    "signature": 401,
    "changes": 400,
}

_REASONS: Mapping[DeliveryRefusal, str] = {
    "too-large": f"the delivery is larger than {DELIVERY_MAX_BYTES} bytes",
    "headers": (
        "the delivery lacks its timestamp, signature or event id, "
        "or its timestamp is not whole seconds"
    ),
    "stale": f"the delivery's timestamp is more than {DELIVERY_SKEW_SECONDS} seconds from now",
    "malformed": "the delivery is not an envelope naming its event, subscription and community",
    "event-id": "the delivery's event id header is not its envelope's",
    "subscription": "the plug-in keeps no such subscription",
    "signature": "the delivery's signature does not verify under the subscription's secret",
    "changes": "a change in the delivery is not one Initiative sends",
}

_TIMESTAMP = re.compile(r"^[0-9]{1,15}$")


class DeliveryRefused(Exception):
    """A refused delivery: ``reason`` is why, ``status`` what to answer."""

    def __init__(self, reason: DeliveryRefusal) -> None:
        super().__init__(_REASONS[reason])
        self.reason: DeliveryRefusal = reason
        self.status = DELIVERY_REFUSAL_STATUS[reason]


@dataclass(frozen=True)
class ResourceChange:
    """A change to one of Initiative's rows, or to the community itself."""

    #: Such as ``calendar_events.updated``.
    event_type: str
    #: ``created``, ``updated`` or ``deleted``; a restore arrives as ``created``.
    action: str
    #: The initiative it is in; None for one about none.
    initiative_id: int | None
    #: The row's type, as its routes name it.
    resource_type: str
    #: The row's id. A change to the community itself (someone joined or left
    #: it) names it by the envelope's ``community_ref``.
    resource_id: int | str
    #: The addressable rows between it and its initiative, innermost first:
    #: each its type and id.
    parents: tuple[tuple[str, int], ...] = ()
    #: The names of the columns that changed; read the row back for their values.
    changed: tuple[str, ...] = ()
    #: The person the change is about, by the plug-in's reference, where it may be told.
    person_ref: str | None = None


@dataclass(frozen=True)
class PluginEvent:
    """An event an installed plug-in emitted."""

    event_type: str
    initiative_id: int | None
    #: The emitter's public id; None for one of Initiative's own.
    plugin: str | None
    payload: Mapping[str, Any] = field(default_factory=dict)


DeliveryChange = ResourceChange | PluginEvent


@dataclass(frozen=True)
class Delivery:
    """A delivery that verified."""

    #: The same for every retry of one batch.
    event_id: str
    subscription_id: int
    #: The community, by the plug-in's own reference for it.
    community_ref: str
    #: Who wrote the change, by the plug-in's reference; None for none, such as a plug-in.
    actor_ref: str | None
    #: The public id of the plug-in whose request wrote it, so a plug-in can
    #: tell its own writes.
    actor_plugin: str | None
    #: When the transaction happened, ISO 8601.
    occurred_at: str | None
    changes: tuple[DeliveryChange, ...]


def _whole(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and abs(value) <= 2**53 - 1


def _text(value: object) -> bool:
    return isinstance(value, str) and value != ""


def _text_or_none(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _no_constant(name: str) -> Any:
    # NaN and Infinity are not JSON, and JavaScript's parser refuses them too.
    raise ValueError(name)


def _header(headers: Mapping[str, str], name: str) -> str | None:
    for key, value in headers.items():
        if key.lower() == name:
            return value
    return None


class ReceivedDelivery:
    """A delivery read but not yet verified: only what its secret is found by.
    Nothing else is handed on until :meth:`verify` passes."""

    def __init__(
        self,
        community_ref: str,
        subscription_id: int,
        *,
        timestamp: str,
        signature: str,
        body: bytes,
        envelope: Mapping[str, Any],
    ) -> None:
        self.community_ref = community_ref
        self.subscription_id = subscription_id
        self._timestamp = timestamp
        self._signature = signature
        self._body = body
        self._envelope = envelope

    def verify(self, secret: str | None) -> Delivery:
        """The delivery, once it verifies under ``secret``: the one the plug-in
        keeps for :attr:`community_ref`'s subscription :attr:`subscription_id`,
        or None when it keeps none. Raises :class:`DeliveryRefused`."""
        if not secret:
            raise DeliveryRefused("subscription")
        mac = hmac.new(secret.encode("utf-8"), digestmod=hashlib.sha256)
        mac.update(self._timestamp.encode("utf-8"))
        mac.update(b".")
        mac.update(self._body)
        expected = f"sha256={mac.hexdigest()}".encode()
        if not hmac.compare_digest(expected, self._signature.encode("utf-8")):
            raise DeliveryRefused("signature")
        envelope = self._envelope
        return Delivery(
            event_id=envelope["event_id"],
            subscription_id=self.subscription_id,
            community_ref=self.community_ref,
            actor_ref=_text_or_none(envelope.get("actor_ref")),
            actor_plugin=_text_or_none(envelope.get("actor_plugin")),
            occurred_at=_text_or_none(envelope.get("occurred_at")),
            changes=_changes(envelope.get("changes"), self.community_ref),
        )


def read_delivery(
    headers: Mapping[str, str], body: bytes, *, now: float | None = None
) -> ReceivedDelivery:
    """Read a delivery: its headers, by name in any case, and its body,
    exactly the bytes received. Answers what its secret is found by; raises
    :class:`DeliveryRefused`. ``now`` is seconds since the epoch, the clock's
    by default."""
    if len(body) > DELIVERY_MAX_BYTES:
        raise DeliveryRefused("too-large")
    timestamp = _header(headers, DELIVERY_TIMESTAMP_HEADER)
    signature = _header(headers, DELIVERY_SIGNATURE_HEADER)
    event_id = _header(headers, DELIVERY_EVENT_ID_HEADER)
    if not timestamp or not _TIMESTAMP.match(timestamp) or not signature or not event_id:
        raise DeliveryRefused("headers")
    current = time.time() if now is None else now
    if abs(current - int(timestamp)) > DELIVERY_SKEW_SECONDS:
        raise DeliveryRefused("stale")
    try:
        envelope = json.loads(body.decode("utf-8"), parse_constant=_no_constant)
    except (UnicodeDecodeError, ValueError):
        raise DeliveryRefused("malformed") from None
    if (
        not isinstance(envelope, dict)
        or not _text(envelope.get("event_id"))
        or not _whole(envelope.get("subscription_id"))
        or envelope["subscription_id"] < 1
        or not _text(envelope.get("community_ref"))
    ):
        raise DeliveryRefused("malformed")
    if envelope["event_id"] != event_id:
        raise DeliveryRefused("event-id")
    return ReceivedDelivery(
        envelope["community_ref"],
        envelope["subscription_id"],
        timestamp=timestamp,
        signature=signature,
        body=body,
        envelope=envelope,
    )


def _changes(raw: object, community_ref: str) -> tuple[DeliveryChange, ...]:
    if not isinstance(raw, list) or not raw:
        raise DeliveryRefused("changes")
    return tuple(_change(item, community_ref) for item in raw)


def _change(item: object, community_ref: str) -> DeliveryChange:
    if not isinstance(item, dict) or not _text(item.get("event_type")):
        raise DeliveryRefused("changes")
    initiative_id = item.get("initiative_id")
    if initiative_id is not None and not _whole(initiative_id):
        raise DeliveryRefused("changes")
    if "resource" not in item:
        # A plug-in's event names no row: its payload is the event.
        payload, plugin = item.get("payload"), item.get("plugin")
        if not isinstance(payload, dict) or not (plugin is None or _text(plugin)):
            raise DeliveryRefused("changes")
        return PluginEvent(
            event_type=item["event_type"],
            initiative_id=initiative_id,
            plugin=plugin,
            payload=payload,
        )
    resource = item["resource"]
    if not isinstance(resource, dict) or not _text(resource.get("type")):
        raise DeliveryRefused("changes")
    resource_id = resource.get("id")
    # The community itself is named by the envelope's reference, never by an id.
    if not (_whole(resource_id) or resource_id == community_ref) or not _text(item.get("action")):
        raise DeliveryRefused("changes")
    parents = item.get("parents")
    parents = [] if parents is None else parents
    changed = item.get("changed")
    changed = [] if changed is None else changed
    person_ref = item.get("person_ref")
    if (
        not isinstance(parents, list)
        or not all(
            isinstance(parent, dict) and _text(parent.get("type")) and _whole(parent.get("id"))
            for parent in parents
        )
        or not isinstance(changed, list)
        or not all(isinstance(name, str) for name in changed)
        or not (person_ref is None or _text(person_ref))
    ):
        raise DeliveryRefused("changes")
    return ResourceChange(
        event_type=item["event_type"],
        action=item["action"],
        initiative_id=initiative_id,
        resource_type=resource["type"],
        resource_id=resource_id,
        parents=tuple((parent["type"], parent["id"]) for parent in parents),
        changed=tuple(changed),
        person_ref=person_ref,
    )
