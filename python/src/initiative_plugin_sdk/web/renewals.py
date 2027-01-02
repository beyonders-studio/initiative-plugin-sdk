"""Sign in with Initiative's renewals: a chain, each spent once.

A sign-in at the plug-in's own address (a browser, a phone app, an MCP
client) keeps a session going with a renewal: a secret the client presents
for a fresh session and a new renewal. Initiative's own refresh token stays
on the server, sealed in the chain. Each renewal is a row; spending one
writes its replacement as its child, so a sign-in is a chain of rows from its
first to its live one. A chain keeps the sign-in (Initiative's ``sub`` for it)
and no member or initiative: the sign-in reaches the person's whole account,
and each renewal answers where they may act as it stands then.

* **Spent once.** A renewal is claimed by one statement two requests cannot
  both pass (``UPDATE … RETURNING``), committed before Initiative is asked, so
  nothing is held across that call.
* **Presented again, it ends the whole chain.** A renewal already replaced is
  a copy, and whoever holds it must not keep the sign-in going (``reused``).
  One claimed by a renewal still in flight is left alone and answered as
  unavailable (:class:`RenewalUnavailable`), to be presented again: once the
  renewal in flight has been replaced, presenting it again ends the chain. A
  claim with nothing after it in a minute was cut short, and the renewal may be
  claimed again.
* **Initiative not answering is nobody's fault.** The claim is given back,
  to be tried again.
* **Initiative answers for the same sign-in.** An ID token naming another
  ends the chain.
* **Ending is final.** Ending a chain walks to its first row and down through
  every row after it, and stamps a renewal still in flight too, so that
  renewal finds the chain ended and writes no live row into it. Before the
  replacement is written, the claimed row is locked and checked; ending takes
  the same lock, so an end that comes later finds the replacement and ends it.

The table is the plug-in's, one for all its sign-ins
(:meth:`RenewalChains.create_table`). A chain lives in the community the
sign-in was opened in, on the tenant column, so the plug-in's row security
covers it as it covers every tenant table: the plug-in opens, renews, ends and
sweeps chains in a session scoped to that community, and seals the community
into the renewal it hands out so a renewal finds its way back.
:meth:`RenewalChains.renew` takes a function opening a session on it, since it
commits three times.
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
import time
import uuid
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Raised by a renewal's ``ask``, and where plug-ins have always imported it from.
from initiative_plugin_sdk.web._ended import RenewalUnavailable as RenewalUnavailable
from initiative_plugin_sdk.web._ended import SignInEnded

logger = logging.getLogger(__name__)

#: How long a renewal lasts unspent.
IDLE = timedelta(days=30)
#: How long the rows of a chain that ended are kept.
KEEP_ENDED = timedelta(days=30)

#: Why a row stopped being live.
EndReason = Literal[
    # spent, and replaced by its child
    "renewed",
    # presented again after it was replaced
    "reused",
    # presented by a client other than the one it was issued to
    "misused",
    # Initiative refused, or answered for another sign-in
    "ended",
    # ran out unspent
    "expired",
    # the person signed out, or the client revoked it
    "signed_out",
    # a newer sign-in on the same client took its place
    "replaced",
]

_NAME = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


@dataclass(frozen=True)
class Claimed:
    """The row a renewal claimed: what the chain knows of the sign-in."""

    id: uuid.UUID
    #: The community the chain lives in.
    tenant_id: int
    #: Initiative's ``sub`` for the sign-in.
    sign_in: str
    client: str
    client_key: str | None
    #: Initiative's refresh token, as the plug-in sealed it.
    initiative_refresh: str
    started_at: datetime
    #: When it was claimed, which tells this claim from a later one.
    claimed_at: datetime


@dataclass(frozen=True)
class Renewed[T]:
    """A renewal spent: the one that replaces it, and what ``ask`` answered."""

    renewal: str
    answer: T


def _same_client(issued: str | None, presented: str | None) -> bool:
    if issued is None or presented is None:
        return issued is None and presented is None
    return secrets.compare_digest(issued, presented)


def _hash(secret: str) -> bytes:
    return hashlib.sha256(secret.encode("utf-8")).digest()


class RenewalChains:
    """The plug-in's renewal chains, in one table."""

    def __init__(
        self,
        *,
        table: str = "sign_ins",
        tenant: str = "organization_id",
        idle: timedelta = IDLE,
        keep_ended: timedelta = KEEP_ENDED,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """``tenant`` names the column holding the community a chain lives in,
        the one the plug-in's row security reads."""
        for name in (table, tenant):
            if not _NAME.match(name):
                raise ValueError(f"{name!r} is not a plain SQL name")
        self.table = table
        self.tenant = tenant
        self.idle = idle
        self.keep_ended = keep_ended
        self._clock = clock
        t = table
        self._claim = text(f"""
            UPDATE {t} SET revoked_at = now(), revoked_reason = 'renewed'
            WHERE token_hash = :hash AND expires_at > :now
              AND (
                revoked_at IS NULL
                OR (
                  revoked_reason = 'renewed' AND revoked_at < now() - interval '1 minute'
                  AND NOT EXISTS (SELECT 1 FROM {t} c WHERE c.parent_id = {t}.id)
                )
              )
            RETURNING id, {tenant} AS tenant_id, sign_in, client, client_key,
                      initiative_refresh, started_at, revoked_at AS claimed_at
        """)
        self._release = text(f"""
            UPDATE {t} SET revoked_at = NULL, revoked_reason = NULL
            WHERE id = :id AND revoked_at = :claimed_at AND revoked_reason = 'renewed'
              AND NOT EXISTS (SELECT 1 FROM {t} c WHERE c.parent_id = :id)
        """)
        self._end_chain = text(f"""
            WITH RECURSIVE up(id, parent_id) AS (
                SELECT id, parent_id FROM {t} WHERE id = :id
                UNION
                SELECT s.id, s.parent_id FROM {t} s JOIN up ON s.id = up.parent_id
            ),
            down(id) AS (
                SELECT id FROM up
                UNION
                SELECT s.id FROM {t} s JOIN down ON s.parent_id = down.id
            )
            UPDATE {t} s
            SET revoked_at = coalesce(s.revoked_at, now()), revoked_reason = :reason
            WHERE s.id IN (SELECT id FROM down)
              AND (
                s.revoked_at IS NULL
                OR (
                  s.revoked_reason = 'renewed'
                  AND NOT EXISTS (SELECT 1 FROM {t} c WHERE c.parent_id = s.id)
                )
              )
            RETURNING s.id
        """)
        self._find = text(
            f"SELECT id, revoked_at, revoked_reason FROM {t} WHERE token_hash = :hash"
        )
        self._has_child = text(f"SELECT 1 FROM {t} WHERE parent_id = :id LIMIT 1")
        self._lock = text(f"""
            SELECT revoked_reason FROM {t}
            WHERE id = :id AND revoked_at = :claimed_at
              AND NOT EXISTS (SELECT 1 FROM {t} c WHERE c.parent_id = :id)
            FOR UPDATE
        """)
        self._insert = text(f"""
            INSERT INTO {t} (id, {tenant}, parent_id, token_hash, initiative_refresh, sign_in,
                             client, client_key, user_agent, started_at, created_at, expires_at)
            VALUES (:id, :tenant_id, :parent_id, :hash, :initiative_refresh, :sign_in,
                    :client, :client_key, :user_agent, :started_at, :now, :expires_at)
        """)
        self._live_for_client = text(f"""
            SELECT id FROM {t}
            WHERE client = :client AND client_key = :client_key AND revoked_at IS NULL
        """)
        # The earlier of the two, as the table's ``_over`` index holds it.
        self._sweep = text(f"DELETE FROM {t} WHERE least(revoked_at, expires_at) < :cutoff")

    def create_table(self) -> list[str]:
        """The statements creating the table, for the plug-in's migration. Its
        row security is the plug-in's to add, on the tenant column."""
        t, tenant = self.table, self.tenant
        return [
            f"""
            CREATE TABLE {t} (
                id uuid PRIMARY KEY,
                {tenant} bigint NOT NULL,
                parent_id uuid,
                token_hash bytea NOT NULL UNIQUE,
                initiative_refresh text NOT NULL,
                sign_in text NOT NULL,
                client text NOT NULL,
                client_key text,
                user_agent text,
                started_at timestamptz NOT NULL,
                created_at timestamptz NOT NULL,
                expires_at timestamptz NOT NULL,
                revoked_at timestamptz,
                revoked_reason text,
                CONSTRAINT {t}_revoked_together
                    CHECK ((revoked_at IS NULL) = (revoked_reason IS NULL))
            )
            """,
            f"CREATE INDEX {t}_parent ON {t} (parent_id)",
            f"CREATE INDEX {t}_client ON {t} (client, client_key) WHERE revoked_at IS NULL",
            f"CREATE INDEX {t}_over ON {t} (least(revoked_at, expires_at))",
        ]

    def _now(self) -> datetime:
        return datetime.fromtimestamp(self._clock(), UTC)

    async def open(
        self,
        db: AsyncSession,
        *,
        tenant_id: int,
        sign_in: str,
        initiative_refresh: str,
        client: str,
        client_key: str | None = None,
        user_agent: str | None = None,
        idle: timedelta | None = None,
    ) -> str:
        """Start a sign-in's chain in ``db`` (the caller commits), and answer
        its first renewal. ``tenant_id`` is the community it lives in, the one
        ``db`` is scoped to. ``sign_in`` is the ID token's (its ``sub``), and
        ``initiative_refresh`` Initiative's refresh token, sealed by the
        plug-in. ``client_key`` names the client it is
        issued to (a phone app's install, an MCP client's fingerprint): a
        renewal presented by another ends the chain."""
        secret = secrets.token_urlsafe(32)
        now = self._now()
        await db.execute(
            self._insert,
            {
                "id": uuid.uuid4(),
                "tenant_id": tenant_id,
                "parent_id": None,
                "hash": _hash(secret),
                "initiative_refresh": initiative_refresh,
                "sign_in": sign_in,
                "client": client,
                "client_key": client_key,
                "user_agent": user_agent,
                "started_at": now,
                "now": now,
                "expires_at": now + (idle or self.idle),
            },
        )
        return secret

    async def replace(self, db: AsyncSession, *, client: str, client_key: str) -> int:
        """End every live chain on one client that holds one sign-in at a
        time (a phone app's install signing in again), before a new one opens.
        Answers how many were ended."""
        rows = (
            await db.execute(self._live_for_client, {"client": client, "client_key": client_key})
        ).all()
        for row in rows:
            await self._end(db, row.id, "replaced")
        return len(rows)

    async def renew[T](
        self,
        session: Callable[[], AbstractAsyncContextManager[AsyncSession]],
        renewal: str,
        *,
        client: str,
        client_key: str | None,
        ask: Callable[[Claimed], Awaitable[tuple[str, str, T]]],
        user_agent: str | None = None,
        idle: timedelta | None = None,
    ) -> Renewed[T]:
        """Spend ``renewal``, presented by a client of the kind ``client``
        (``browser``, ``device``, ``mcp``) that ``client_key`` names: one
        issued to another kind of client, or to another client, ends its chain.

        ``session()`` opens a session on the table. ``ask(claimed)`` asks
        Initiative with the chain's refresh token; it answers Initiative's new
        refresh token, sealed, the sign-in its ID token names
        (``IdTokenClaims.sign_in``), and anything the caller wants back. An ID
        token naming another sign-in than the chain's ends the chain. ``ask``
        raises :class:`RenewalUnavailable` when Initiative did not
        answer (the renewal is given back) and :class:`SignInEnded` when the
        sign-in must end (the chain is ended). Raises :class:`SignInEnded`
        whenever the person must sign in again, and :class:`RenewalUnavailable`
        itself when the renewal is claimed by a presentation still asking
        Initiative: it is left as it is, to be presented again."""
        secret_hash = _hash(renewal)
        async with session() as db:
            claimed_row = (
                (await db.execute(self._claim, {"hash": secret_hash, "now": self._now()}))
                .mappings()
                .first()
            )
            if claimed_row is None:
                reason, ended_now = await self._refuse_unclaimed(db, secret_hash)
                await db.commit()
                if reason == "in_flight":
                    # Left as it is, for the client to present again.
                    raise RenewalUnavailable("in_flight")
                raise SignInEnded(reason, ended_now=ended_now)
            claimed = Claimed(**dict(claimed_row))
            if claimed.client != client or not _same_client(claimed.client_key, client_key):
                logger.warning(
                    "a renewal was presented by another client; its sign-in is ended (row %s)",
                    claimed.id,
                )
                ended_now = await self._end(db, claimed.id, "misused")
                await db.commit()
                raise SignInEnded("misused", ended_now=ended_now)
            await db.commit()

        try:
            initiative_refresh, sign_in, answer = await ask(claimed)
            if sign_in != claimed.sign_in:
                logger.warning(
                    "Initiative renewed another sign-in; this one is ended (row %s)", claimed.id
                )
                raise SignInEnded("ended")
        except SignInEnded as ended:
            async with session() as db:
                ended.ended_now = await self._end(db, claimed.id, "ended")
                await db.commit()
            raise
        except Exception:
            # Initiative not answering, or anything else that is not the
            # person's doing: the renewal stands, to be tried again.
            async with session() as db:
                await db.execute(
                    self._release, {"id": claimed.id, "claimed_at": claimed.claimed_at}
                )
                await db.commit()
            raise

        next_secret = secrets.token_urlsafe(32)
        now = self._now()
        async with session() as db:
            reason = (
                await db.execute(self._lock, {"id": claimed.id, "claimed_at": claimed.claimed_at})
            ).scalar_one_or_none()
            if reason != "renewed":
                await db.rollback()
                raise SignInEnded(reason or "ended")
            await db.execute(
                self._insert,
                {
                    "id": uuid.uuid4(),
                    "tenant_id": claimed.tenant_id,
                    "parent_id": claimed.id,
                    "hash": _hash(next_secret),
                    "initiative_refresh": initiative_refresh,
                    "sign_in": claimed.sign_in,
                    "client": claimed.client,
                    "client_key": claimed.client_key,
                    "user_agent": user_agent,
                    "started_at": claimed.started_at,
                    "now": now,
                    "expires_at": now + (idle or self.idle),
                },
            )
            await self.sweep(db)
            await db.commit()
        return Renewed(renewal=next_secret, answer=answer)

    async def end(
        self, db: AsyncSession, renewal: str, *, reason: EndReason = "signed_out"
    ) -> bool:
        """End the sign-in ``renewal`` belongs to, wherever its chain has got
        to (the caller commits). Answers whether this call ended it: false for
        a renewal the plug-in does not know, and for a sign-in that had
        already ended, so a plug-in recording each sign-in that ends records
        it once."""
        row = (await db.execute(self._find, {"hash": _hash(renewal)})).first()
        if row is None:
            return False
        return await self._end(db, row.id, reason)

    async def sweep(self, db: AsyncSession) -> None:
        """Delete rows of chains that ended or ran out more than ``keep_ended`` ago."""
        await db.execute(self._sweep, {"cutoff": self._now() - self.keep_ended})

    async def _end(self, db: AsyncSession, row_id: uuid.UUID, reason: str) -> bool:
        """End the chain, answering whether any of it was live (or in flight)
        until now."""
        ended = False
        # Until a pass finds nothing left: a renewal that committed while the
        # chain was being ended is ended too.
        while (await db.execute(self._end_chain, {"id": row_id, "reason": reason})).first():
            ended = True
        return ended

    async def _refuse_unclaimed(self, db: AsyncSession, secret_hash: bytes) -> tuple[str, bool]:
        """Why a renewal could not be claimed, and whether refusing it ended
        its chain."""
        row = (await db.execute(self._find, {"hash": secret_hash})).first()
        if row is None:
            return "unknown", False
        if (await db.execute(self._has_child, {"id": row.id})).first() is not None:
            logger.warning(
                "a renewal was presented again after it was renewed; its sign-in is ended (row %s)",
                row.id,
            )
            return "reused", await self._end(db, row.id, "reused")
        if row.revoked_at is None:
            return "expired", await self._end(db, row.id, "expired")
        # Claimed by a renewal still asking Initiative (the same client
        # retrying, perhaps), or a chain that already ended: left as it is.
        return ("in_flight" if row.revoked_reason == "renewed" else row.revoked_reason), False
