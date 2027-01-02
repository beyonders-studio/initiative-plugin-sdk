"""Sign-in renewal chains, against Postgres (``TEST_POSTGRES_URL``, default the
local dev database on 5236). Each run works in a schema of its own."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from initiative_plugin_sdk.web.renewals import (
    Claimed,
    RenewalChains,
    RenewalUnavailable,
    SignInEnded,
)

URL = os.environ.get("TEST_POSTGRES_URL", "postgresql://postgres:postgres@localhost:5236/postgres")


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    schema = f"renewals_{uuid.uuid4().hex[:12]}"
    engine = create_async_engine(
        URL.replace("postgresql://", "postgresql+asyncpg://", 1),
        connect_args={"server_settings": {"search_path": schema}},
    )
    try:
        async with engine.begin() as connection:
            await connection.execute(text(f"CREATE SCHEMA {schema}"))
            for statement in RenewalChains().create_table():
                await connection.execute(text(statement))
    except OSError:
        pytest.skip("no Postgres at TEST_POSTGRES_URL")
    yield engine
    async with engine.begin() as connection:
        await connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
    await engine.dispose()


@pytest.fixture
def session(engine: AsyncEngine):  # noqa: ANN201 - a session factory
    @asynccontextmanager
    async def opened() -> AsyncIterator[AsyncSession]:
        async with AsyncSession(engine, expire_on_commit=False) as db:
            yield db

    return opened


CHAINS = RenewalChains()


async def opened(
    session,  # noqa: ANN001
    *,
    client_key: str | None = None,
    idle: timedelta | None = None,
    sign_in: str = "sign-in-1",
) -> str:
    async with session() as db:
        renewal = await CHAINS.open(
            db,
            tenant_id=7,
            sign_in=sign_in,
            initiative_refresh="sealed-1",
            client="mcp",
            client_key=client_key,
            idle=idle,
        )
        await db.commit()
    return renewal


async def answered(claimed: Claimed) -> tuple[str, str, str]:
    return f"{claimed.initiative_refresh}+", claimed.sign_in, claimed.sign_in


async def rows(session) -> list[tuple[str | None, bool]]:  # noqa: ANN001
    async with session() as db:
        found = await db.execute(
            text(
                "SELECT revoked_reason, parent_id IS NULL FROM sign_ins ORDER BY created_at, parent_id NULLS FIRST"
            )
        )
        return [tuple(row) for row in found.all()]


async def test_a_renewal_is_spent_for_the_next(session) -> None:  # noqa: ANN001
    first = await opened(session)
    renewed = await CHAINS.renew(session, first, client="mcp", client_key=None, ask=answered)
    assert renewed.answer == "sign-in-1"
    again = await CHAINS.renew(
        session, renewed.renewal, client="mcp", client_key=None, ask=answered
    )
    assert again.renewal not in (first, renewed.renewal)
    # Every renewal stays in the community the chain was opened in.
    async with session() as db:
        tenants = (await db.execute(text("SELECT DISTINCT organization_id FROM sign_ins"))).all()
    assert [tuple(row) for row in tenants] == [(7,)]


async def test_a_renewal_presented_again_ends_the_whole_chain(session) -> None:  # noqa: ANN001
    first = await opened(session)
    renewed = await CHAINS.renew(session, first, client="mcp", client_key=None, ask=answered)
    with pytest.raises(SignInEnded) as ended:
        await CHAINS.renew(session, first, client="mcp", client_key=None, ask=answered)
    assert (ended.value.reason, ended.value.ended_now) == ("reused", True)
    with pytest.raises(SignInEnded) as after:
        await CHAINS.renew(session, renewed.renewal, client="mcp", client_key=None, ask=answered)
    assert (after.value.reason, after.value.ended_now) == ("reused", False)
    with pytest.raises(SignInEnded) as again:
        await CHAINS.renew(session, first, client="mcp", client_key=None, ask=answered)
    assert (again.value.reason, again.value.ended_now) == ("reused", False)
    assert {reason for reason, _ in await rows(session)} == {"renewed", "reused"}


async def test_initiative_not_answering_gives_the_renewal_back(session) -> None:  # noqa: ANN001
    first = await opened(session)

    async def down(claimed: Claimed) -> tuple[str, str, str]:
        raise RenewalUnavailable

    with pytest.raises(RenewalUnavailable):
        await CHAINS.renew(session, first, client="mcp", client_key=None, ask=down)
    assert (
        await CHAINS.renew(session, first, client="mcp", client_key=None, ask=answered)
    ).answer == "sign-in-1"


async def test_initiative_refusing_ends_the_chain(session) -> None:  # noqa: ANN001
    first = await opened(session)

    async def refused(claimed: Claimed) -> tuple[str, str, str]:
        raise SignInEnded("invalid_grant")

    with pytest.raises(SignInEnded) as ended:
        await CHAINS.renew(session, first, client="mcp", client_key=None, ask=refused)
    assert (ended.value.reason, ended.value.ended_now) == ("invalid_grant", True)
    assert await rows(session) == [("ended", True)]


async def test_a_renewal_from_another_client_ends_the_chain(session) -> None:  # noqa: ANN001
    first = await opened(session, client_key="install-1")
    with pytest.raises(SignInEnded) as ended:
        await CHAINS.renew(session, first, client="mcp", client_key="install-2", ask=answered)
    assert (ended.value.reason, ended.value.ended_now) == ("misused", True)
    with pytest.raises(SignInEnded) as after:
        await CHAINS.renew(session, first, client="mcp", client_key="install-1", ask=answered)
    assert (after.value.reason, after.value.ended_now) == ("misused", False)


async def test_a_renewal_presented_by_another_kind_of_client_ends_the_chain(session) -> None:  # noqa: ANN001
    first = await opened(session)
    with pytest.raises(SignInEnded) as ended:
        await CHAINS.renew(session, first, client_key=None, client="browser", ask=answered)
    assert ended.value.reason == "misused"
    second = await opened(session)
    with pytest.raises(SignInEnded):
        await CHAINS.renew(session, second, client="mcp", client_key="install-1", ask=answered)


async def test_a_second_presentation_in_flight_is_unavailable_and_ends_nothing(session) -> None:  # noqa: ANN001
    first = await opened(session)
    asked = asyncio.Event()
    release = asyncio.Event()

    async def slow(claimed: Claimed) -> tuple[str, str, str]:
        asked.set()
        await release.wait()
        return await answered(claimed)

    renewing = asyncio.create_task(
        CHAINS.renew(session, first, client="mcp", client_key=None, ask=slow)
    )
    await asked.wait()
    with pytest.raises(RenewalUnavailable):
        await CHAINS.renew(session, first, client="mcp", client_key=None, ask=answered)
    release.set()
    renewed = await renewing
    assert (
        await CHAINS.renew(session, renewed.renewal, client="mcp", client_key=None, ask=answered)
    ).answer


async def test_presenting_it_again_once_the_renewal_in_flight_is_done_ends_the_chain(
    session,
) -> None:  # noqa: ANN001
    first = await opened(session)
    asked = asyncio.Event()
    release = asyncio.Event()

    async def slow(claimed: Claimed) -> tuple[str, str, str]:
        asked.set()
        await release.wait()
        return await answered(claimed)

    renewing = asyncio.create_task(
        CHAINS.renew(session, first, client="mcp", client_key=None, ask=slow)
    )
    await asked.wait()
    with pytest.raises(RenewalUnavailable):
        await CHAINS.renew(session, first, client="mcp", client_key=None, ask=answered)
    release.set()
    renewed = await renewing
    with pytest.raises(SignInEnded) as ended:
        await CHAINS.renew(session, first, client="mcp", client_key=None, ask=answered)
    assert (ended.value.reason, ended.value.ended_now) == ("reused", True)
    with pytest.raises(SignInEnded):
        await CHAINS.renew(session, renewed.renewal, client="mcp", client_key=None, ask=answered)


async def test_a_renewal_cut_short_may_be_claimed_again_after_a_minute(session) -> None:  # noqa: ANN001
    first = await opened(session)
    asked = asyncio.Event()
    release = asyncio.Event()

    async def stuck(claimed: Claimed) -> tuple[str, str, str]:
        asked.set()
        await release.wait()
        return await answered(claimed)

    renewing = asyncio.create_task(
        CHAINS.renew(session, first, client="mcp", client_key=None, ask=stuck)
    )
    await asked.wait()
    async with session() as db:
        await db.execute(text("UPDATE sign_ins SET revoked_at = revoked_at - interval '2 minutes'"))
        await db.commit()
    renewed = await CHAINS.renew(session, first, client="mcp", client_key=None, ask=answered)
    # The claim it took over writes nothing when it does come back.
    release.set()
    with pytest.raises(SignInEnded):
        await renewing
    assert await rows(session) == [("renewed", True), (None, False)]
    assert (
        await CHAINS.renew(session, renewed.renewal, client="mcp", client_key=None, ask=answered)
    ).answer


async def test_a_sweep_deletes_what_ended_or_ran_out_long_ago(session) -> None:  # noqa: ANN001
    ended = await opened(session)
    await opened(session, idle=timedelta(days=-31))
    await opened(session, idle=timedelta(days=-1))
    live = await opened(session)
    async with session() as db:
        await CHAINS.end(db, ended)
        await db.execute(text("UPDATE sign_ins SET revoked_at = revoked_at - interval '31 days'"))
        await CHAINS.sweep(db)
        await db.commit()
    assert await rows(session) == [(None, True), (None, True)]
    await CHAINS.renew(session, live, client="mcp", client_key=None, ask=answered)


async def test_ending_a_chain_while_a_renewal_asks_initiative_stops_that_renewal(session) -> None:  # noqa: ANN001
    first = await opened(session)

    async def signed_out_meanwhile(claimed: Claimed) -> tuple[str, str, str]:
        async with session() as db:
            assert await CHAINS.end(db, first)
            await db.commit()
        return await answered(claimed)

    with pytest.raises(SignInEnded) as ended:
        await CHAINS.renew(session, first, client="mcp", client_key=None, ask=signed_out_meanwhile)
    assert (ended.value.reason, ended.value.ended_now) == ("signed_out", False)
    assert await rows(session) == [("signed_out", True)]


async def test_ending_says_whether_it_ended_the_sign_in(session) -> None:  # noqa: ANN001
    first = await opened(session)
    async with session() as db:
        assert await CHAINS.end(db, first)
        await db.commit()
    async with session() as db:
        assert not await CHAINS.end(db, first)
        assert not await CHAINS.end(db, "not-a-renewal")
    assert await rows(session) == [("signed_out", True)]


async def test_a_renewal_that_ran_out_ends_its_chain(session) -> None:  # noqa: ANN001
    first = await opened(session, idle=timedelta(seconds=-1))
    with pytest.raises(SignInEnded) as ended:
        await CHAINS.renew(session, first, client="mcp", client_key=None, ask=answered)
    assert (ended.value.reason, ended.value.ended_now) == ("expired", True)


async def test_a_newer_sign_in_on_the_same_client_replaces_the_old(session) -> None:  # noqa: ANN001
    first = await opened(session, client_key="install-1")
    others = await opened(session, client_key="install-2", sign_in="sign-in-2")
    async with session() as db:
        assert await CHAINS.replace(db, client="mcp", client_key="install-1") == 1
        await db.commit()
    with pytest.raises(SignInEnded):
        await CHAINS.renew(session, first, client="mcp", client_key="install-1", ask=answered)
    renewed = await CHAINS.renew(
        session, others, client="mcp", client_key="install-2", ask=answered
    )
    assert renewed.answer == "sign-in-2"


async def test_initiative_answering_for_another_sign_in_ends_the_chain(session) -> None:  # noqa: ANN001
    first = await opened(session)

    async def another(claimed: Claimed) -> tuple[str, str, str]:
        return "sealed-2", "sign-in-2", "answer"

    with pytest.raises(SignInEnded) as ended:
        await CHAINS.renew(session, first, client="mcp", client_key=None, ask=another)
    assert (ended.value.reason, ended.value.ended_now) == ("ended", True)
    assert await rows(session) == [("ended", True)]


async def test_an_unknown_renewal_is_refused(session) -> None:  # noqa: ANN001
    with pytest.raises(SignInEnded) as refused:
        await CHAINS.renew(session, "nonsense", client="mcp", client_key=None, ask=answered)
    assert (refused.value.reason, refused.value.ended_now) == ("unknown", False)
