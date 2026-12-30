"""Integration fixtures: DB session wired to the alostudio_test database.

Each test function runs inside a nested transaction that is rolled back at
teardown, so tests never leave residual rows — identical in spirit to
Rails' ``use_transactional_fixtures``.

Why an engine per test:
  On Windows, ``asyncpg`` uses ``ProactorEventLoop`` sockets that are tied
  to the event loop that created them. ``pytest-asyncio`` in function-scoped
  mode creates a fresh loop per test, which makes a process-wide cached
  engine (``app.core.db.get_engine()``) hand out connections bound to dead
  loops on the second test. Using a per-test engine with ``NullPool`` keeps
  every connection local to the test's own loop and disposes cleanly.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from urllib.parse import quote

import pytest
from sqlalchemy import NullPool
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.config import get_settings


@pytest.fixture(autouse=True)
async def _reset_broadcaster_per_test() -> AsyncIterator[None]:
    """Tear down the realtime broadcaster between tests.

    The :class:`RealtimeBroadcaster` lazily binds a ``redis.asyncio.Redis``
    client to the event loop active at first publish. ``pytest-asyncio``
    creates a fresh loop per test, so without this teardown the next
    test would inherit a Redis client whose underlying writer references
    the dead loop and crashes with ``RuntimeError: Event loop is closed``.

    The lifespan version of this lives in :func:`app.main.lifespan` and
    runs only when tests use ``alo_app`` / ``LifespanManager``. The 4a
    integration suite imports the singleton ``app`` directly and never
    fires lifespan, hence the explicit reset here.
    """
    yield
    from app.core.realtime import reset_broadcaster
    from app.mcp.context import dispose_mcp_engines

    await dispose_mcp_engines()
    await reset_broadcaster()


@pytest.fixture
async def fresh_counts() -> AsyncIterator[None]:
    """Forgets what was counted against people (``app/core/throttle.py``).
    Redis keeps it up to an hour: a second run would start over the limit."""
    from app.core import throttle

    redis = throttle._redis()

    async def forget() -> None:
        for kind in ("login", "mail"):
            keys = [key async for key in redis.scan_iter(f"throttle:{kind}:*")]
            if keys:
                await redis.delete(*keys)

    await forget()
    yield
    await forget()


@pytest.fixture
def no_arq_queue(monkeypatch):
    """No worker queue reachable, which the inline fallbacks under test
    assume (``enqueue_delivery`` delivers in place when ``create_pool``
    fails). Without this, those tests passed or failed depending on whether
    the Redis of whoever ran them answered."""

    async def _unreachable(*_args, **_kwargs):
        raise ConnectionError("no ARQ queue in this test")

    monkeypatch.setattr("arq.create_pool", _unreachable)


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    """Per-test AsyncSession with auto-rollback.

    Opens a short-lived engine + connection, begins an outer transaction
    we never commit, and yields a SQLModel AsyncSession bound to that
    connection. Anything the test writes is visible to queries in the same
    session (the builder runs inside a SAVEPOINT) but vanishes on rollback.
    """
    engine = create_async_engine(
        get_settings().database_url,
        poolclass=NullPool,
        echo=False,
    )
    try:
        async with engine.connect() as connection:
            trans = await connection.begin()
            session_maker = async_sessionmaker(
                bind=connection,
                class_=AsyncSession,
                expire_on_commit=False,
                autoflush=False,
                join_transaction_mode="create_savepoint",
            )
            async with session_maker() as session:
                try:
                    yield session
                finally:
                    await session.close()
            if trans.is_active:
                await trans.rollback()
    finally:
        await engine.dispose()


@pytest.fixture
def signed_in(db_session: AsyncSession):
    """``await signed_in(client, user)``: from then on the client is the
    browser where that person has the panel open, with its cookies."""

    async def sign_in(client, user) -> None:
        headers, user.tokens = create_new_auth_token(user_tokens=user.tokens, uid=user.uid)
        db_session.add(user)
        await db_session.flush()
        client.cookies.set("alo_access_token", quote(headers.access_token, safe=""))
        client.cookies.set("alo_client", quote(headers.client, safe=""))
        client.cookies.set("alo_uid", quote(headers.uid, safe=""))

    return sign_in


@pytest.fixture
async def no_other_accounts(db_session: AsyncSession) -> AsyncSession:
    """For tests about "the installation's first account": drop the accounts
    other tests left committed (the MCP tests commit, and a failed cleanup
    leaves rows behind), inside this test's transaction. Every reference to
    ``accounts`` cascades, and the rollback at teardown brings them back, so
    nothing outside the test changes."""
    from sqlalchemy import text

    await db_session.exec(text("DELETE FROM accounts"))  # type: ignore[call-overload]
    return db_session


@pytest.fixture
async def delivered(db_session: AsyncSession, monkeypatch):
    """``await delivered()`` commits and waits for the webhooks and the bot
    relays that go out then. The session of their own they open is on this
    test's connection, so the test sees what they write."""
    from app.domains.webhooks.listener import wait_for_pending_deliveries

    sessions = async_sessionmaker(
        bind=await db_session.connection(),
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        join_transaction_mode="create_savepoint",
    )
    monkeypatch.setattr("app.core.db.get_session_factory", lambda: sessions)

    async def _delivered() -> None:
        await db_session.commit()
        await wait_for_pending_deliveries()

    return _delivered
