"""The worker reads the settings stored in Ajustes → Instalación too: without
them, renewing a network's token fails and the channel asks to reconnect."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from app.domains.installation import service
from app.workers.scheduler import WorkerSettings


async def _start(monkeypatch, apply) -> dict:
    monkeypatch.setattr(service, "apply_overlay", apply)
    ctx: dict = {}
    await WorkerSettings.on_startup(ctx)
    assert isinstance(ctx["engine"], AsyncEngine)
    await ctx["engine"].dispose()
    return ctx


@pytest.mark.asyncio
async def test_startup_loads_the_installation_settings(monkeypatch):
    calls = []

    async def apply(session):
        calls.append(session)
        return {}

    await _start(monkeypatch, apply)
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_a_database_that_is_not_up_does_not_stop_the_worker(monkeypatch):
    async def apply(session):
        raise ConnectionError("db down")

    await _start(monkeypatch, apply)


@pytest.mark.asyncio
async def test_each_job_picks_up_settings_saved_after_startup(monkeypatch):
    # A key loaded from the dashboard while the worker runs must reach it
    # without a restart.
    calls = []

    async def refresh(session):
        calls.append(session)
        return True

    monkeypatch.setattr(service, "refresh_if_stale", refresh)
    await WorkerSettings.on_job_start({"job_id": "x"})
    await WorkerSettings.on_job_start({"job_id": "y"})
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_a_failed_refresh_does_not_stop_the_job(monkeypatch):
    async def refresh(session):
        raise ConnectionError("db down")

    monkeypatch.setattr(service, "refresh_if_stale", refresh)
    await WorkerSettings.on_job_start({"job_id": "x"})


# ---------------------------------------------------------------------------
# The API: each uvicorn worker re-reads what another one saved (2026-12-23).
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_the_api_reads_again_what_another_worker_saved(monkeypatch):
    calls = []

    async def apply(session):
        calls.append(session)
        return {}

    monkeypatch.setattr(service, "apply_overlay", apply)
    monkeypatch.setattr(service, "_last_loaded_at", None)
    await service.keep_fresh()
    await service.keep_fresh()  # fresh: not read again
    assert len(calls) == 1
    # Aged out: read once more.
    monkeypatch.setattr(
        service, "_last_loaded_at", service.time.monotonic() - service.REFRESH_INTERVAL_SECONDS - 1
    )
    await service.keep_fresh()
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_a_failed_read_keeps_the_settings_and_waits(monkeypatch):
    calls = []

    async def apply(session):
        calls.append(session)
        raise ConnectionError("db down")

    monkeypatch.setattr(service, "apply_overlay", apply)
    monkeypatch.setattr(service, "_last_loaded_at", None)
    await service.keep_fresh()
    await service.keep_fresh()  # not on every request while the database is down
    assert len(calls) == 1
