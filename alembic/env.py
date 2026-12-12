"""Alembic async env using asyncpg via the same URL as the app."""

from __future__ import annotations

import asyncio
from logging.config import fileConfig
from typing import Any

from sqlalchemy import JSON, pool
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config
from sqlmodel import SQLModel

from alembic import context
from app.core.config import get_settings
from app.core.models_registry import import_all_models

# Import all SQLModel tables so autogenerate sees them. This used to be a
# hand-maintained import list that drifted — it was 13 domains behind, so
# autogenerate would have proposed dropping their tables.
import_all_models()
import app.mcp.audit  # noqa: E402
import app.mcp.models  # noqa: E402, F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = SQLModel.metadata


def _url() -> str:
    return get_settings().database_url


def _compare_server_default(
    context: object,
    inspected_column: object,
    metadata_column: Any,
    inspected_default: str | None,
    metadata_default: object,
    rendered_metadata_default: str | None,
) -> bool | None:
    """Alembic compares defaults by asking Postgres ``SELECT a = b``, and the
    plain ``json`` type has no ``=``: the whole check used to crash on it.
    For those columns compare the text instead; None = Alembic's own way."""
    if not isinstance(metadata_column.type, JSON) or isinstance(metadata_column.type, JSONB):
        return None
    norm = lambda value: (value or "").split("::")[0].strip("'\" ")  # noqa: E731
    return norm(inspected_default) != norm(rendered_metadata_default)


def run_migrations_offline() -> None:
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=_compare_server_default,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=_compare_server_default,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = _url()
    connectable = async_engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
