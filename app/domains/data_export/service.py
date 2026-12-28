"""Exporting an account's data (F19, multitenant paso 5).

* :func:`request_export` — an administrator asks for it: one at a time per
  account and a few a day, since it reads the whole account;
* :func:`process` — the worker writes the ZIP in a temporary folder: a CSV
  per sheet (:data:`~app.domains.data_export.contents.SHEETS`) read from the
  database in batches, the files when asked (only the ones in our own
  store: a link elsewhere stays a link) and a README in the requester's
  language; then stores it for :data:`KEPT` and tells the requester;
* :func:`expire` — the worker deletes the ZIPs whose days went by;
* :func:`stream` — the router hands the ZIP back to an administrator,
  through the API: the store is internal.

A cell that a spreadsheet would read as a formula (``=``, ``+``, ``-``,
``@``) gets an apostrophe in front: the export carries what customers
wrote, and opening it must not run it. Numbers and phone numbers keep
their sign.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import re
import tempfile
import unicodedata
import zipfile
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse
from uuid import uuid4

import httpx
from fastapi.responses import StreamingResponse
from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, ColumnElement, Table, func, update
from sqlmodel import SQLModel, col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.domains.data_export.contents import SECRET, SHEETS, Sheet
from app.domains.data_export.models import (
    IN_PROGRESS,
    STATUS_EXPIRED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_PROCESSING,
    STATUS_READY,
    DataExport,
)

log = logging.getLogger(__name__)

# How long a ZIP can be downloaded.
KEPT = timedelta(days=7)
# Exports an account may ask for in a day.
PER_DAY = 3
# The ones listed in Ajustes.
SHOWN = 20
BATCH = 1000
CHUNK = 1024 * 1024
# The store takes up to 5 GiB in one upload; past this the export is asked
# again without the files.
MAX_BYTES = 4500 * 1024 * 1024
JOB_TIMEOUT_SECONDS = 3 * 3600
# «Processing» this long: the worker that had it stopped.
STALE = timedelta(seconds=JOB_TIMEOUT_SECONDS + 600)
_GET_TIMEOUT = httpx.Timeout(120.0, connect=10.0)
_PUT_TIMEOUT = httpx.Timeout(600.0, connect=10.0)
_FORMULA = ("=", "+", "-", "@", "\t", "\r")
_NUMBER = re.compile(r"[+-]?[\d\s().,-]*\d[\d\s().,-]*")
# Why an export failed, in ``DataExport.error``: the panel words it in the
# reader's language.
ERROR_TOO_BIG = "too_big"
ERROR_STOPPED = "stopped"
ERROR_FAILED = "failed"


class TooBig(Exception):
    """The ZIP went past :data:`MAX_BYTES`."""


def _fail(message: str, status: int = 422) -> ChatwootHTTPException:
    return ChatwootHTTPException(status_code=status, detail={"message": message})


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# Asking, listing, deleting (the panel)
# ---------------------------------------------------------------------------
async def request_export(
    session: AsyncSession, *, account_id: int, user_id: int | None, include_files: bool
) -> DataExport:
    busy = (
        await session.exec(
            select(DataExport.id).where(
                DataExport.account_id == account_id, col(DataExport.status).in_(IN_PROGRESS)
            )
        )
    ).first()
    if busy is not None:
        raise _fail("Ya hay una exportación en preparación: esperá a que termine.", status=409)
    asked = (
        await session.exec(
            select(func.count())
            .select_from(DataExport)
            .where(
                DataExport.account_id == account_id,
                col(DataExport.created_at) >= _now() - timedelta(days=1),
            )
        )
    ).one()
    if asked >= PER_DAY:
        raise _fail(
            f"Ya se pidieron {PER_DAY} exportaciones en las últimas 24 horas: probá más tarde.",
            status=429,
        )
    export = DataExport(account_id=account_id, requested_by_id=user_id, include_files=include_files)
    session.add(export)
    await session.flush()
    return export


async def list_exports(session: AsyncSession, account_id: int) -> list[DataExport]:
    return list(
        (
            await session.exec(
                select(DataExport)
                .where(DataExport.account_id == account_id)
                .order_by(col(DataExport.id).desc())
                .limit(SHOWN)
            )
        ).all()
    )


async def get_export(session: AsyncSession, account_id: int, export_id: int) -> DataExport:
    export = await session.get(DataExport, export_id)
    if export is None or export.account_id != account_id:
        raise ChatwootHTTPException(status_code=404, detail={"error": "Resource could not be found"})
    return export


async def discard(session: AsyncSession, export: DataExport) -> str | None:
    """An administrator deletes a ready ZIP before its days go by. Returns
    the stored file, for :func:`delete_stored` after the commit."""
    if export.status in IN_PROGRESS:
        raise _fail("Todavía se está preparando: esperá a que termine.", status=409)
    url = export.file_url
    _expired(export, _now())
    session.add(export)
    await session.flush()
    return url


def _expired(export: DataExport, now: datetime) -> None:
    if export.status == STATUS_READY:
        export.status = STATUS_EXPIRED
        export.expires_at = min(export.expires_at or now, now)
    export.file_url = None


async def record_download(session: AsyncSession, export: DataExport, user_id: int | None) -> None:
    export.downloads += 1
    export.last_downloaded_at = _now()
    export.last_downloaded_by_id = user_id
    session.add(export)
    await session.flush()


def available(export: DataExport) -> bool:
    return (
        export.status == STATUS_READY
        and export.file_url is not None
        and (export.expires_at is None or export.expires_at > _now())
    )


async def stream(export: DataExport) -> StreamingResponse:
    """The ZIP, from the store through the API (the store is internal).
    Never cached: it is the whole account."""
    from app.core.storage import signed_read_url

    client = httpx.AsyncClient(timeout=_GET_TIMEOUT)
    try:
        resp = await client.send(
            client.build_request(
                "GET", signed_read_url(export.file_url or "", account_id=export.account_id)
            ),
            stream=True,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        await client.aclose()
        log.warning("data_export.download_failed export=%s err=%s", export.id, exc)
        raise _fail("No se pudo leer la exportación: probá de nuevo en un rato.", status=502) from exc

    async def body() -> AsyncIterator[bytes]:
        try:
            async for chunk in resp.aiter_bytes():
                yield chunk
        finally:
            await resp.aclose()
            await client.aclose()

    headers = {
        "Content-Disposition": f'attachment; filename="{export.filename or "alostudio.zip"}"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }
    if resp.headers.get("content-length"):
        headers["Content-Length"] = resp.headers["content-length"]
    return StreamingResponse(body(), media_type="application/zip", headers=headers)


# ---------------------------------------------------------------------------
# The worker
# ---------------------------------------------------------------------------
async def pending_ids(session: AsyncSession, *, limit: int = 1) -> list[int]:
    """Exports nobody picked up (an enqueue that failed), oldest first."""
    ids = (
        await session.exec(
            select(DataExport.id)
            .where(DataExport.status == STATUS_PENDING)
            .order_by(col(DataExport.id))
            .limit(limit)
        )
    ).all()
    return [export_id for export_id in ids if export_id is not None]


async def fail_stale(session: AsyncSession, *, now: datetime | None = None) -> int:
    """Exports left «processing» by a worker that stopped."""
    now = now or _now()
    stale = (
        await session.exec(
            select(DataExport).where(
                DataExport.status == STATUS_PROCESSING,
                col(DataExport.started_at) < now - STALE,
            )
        )
    ).all()
    for export in stale:
        _failed(export, ERROR_STOPPED, now)
        session.add(export)
    await session.flush()
    return len(stale)


async def expire(session: AsyncSession, *, now: datetime | None = None) -> list[str]:
    """Ready exports whose days went by. Returns their stored files, for
    :func:`delete_stored` after the commit."""
    now = now or _now()
    old = (
        await session.exec(
            select(DataExport).where(
                DataExport.status == STATUS_READY, col(DataExport.expires_at) <= now
            )
        )
    ).all()
    urls = [export.file_url for export in old if export.file_url]
    for export in old:
        _expired(export, now)
        session.add(export)
    await session.flush()
    return urls


async def delete_stored(urls: list[str | None]) -> None:
    """Best effort, after the commit (``media_library.delete_object``)."""
    from app.core.storage import object_url
    from app.domains.media_library.service import delete_object

    prefix = object_url("").rstrip("/") + "/"
    for url in urls:
        if url and url.startswith(prefix):
            await delete_object(unquote(url.removeprefix(prefix)))


def _failed(export: DataExport, why: str, now: datetime) -> None:
    export.status = STATUS_FAILED
    export.error = why
    export.finished_at = now


async def process(session: AsyncSession, export_id: int) -> tuple[str, int | None]:
    """Write, store and announce one export. Commits as it goes (the panel
    shows «Preparando» meanwhile). Returns its status and the requester's
    notification, for the mail and push jobs."""
    # Taken in one statement: the request's job and the cron's run can both
    # find it pending.
    claimed = await session.exec(
        update(DataExport)
        .where(col(DataExport.id) == export_id, col(DataExport.status) == STATUS_PENDING)
        .values(status=STATUS_PROCESSING, started_at=_now())
    )
    await session.commit()
    export = await session.get(DataExport, export_id, populate_existing=True)
    if export is None or claimed.rowcount == 0:
        return (export.status if export else "missing"), None
    why: str | None = None
    try:
        with tempfile.TemporaryDirectory(prefix="alostudio-export-") as folder:
            written = await write_zip(session, export, Path(folder))
            size = written.path.stat().st_size
            url = await _store(export.account_id, written.path, written.filename)
    except TooBig:
        why = ERROR_TOO_BIG
    except Exception:
        log.exception("data_export.failed export=%s", export_id)
        why = ERROR_FAILED
    now = _now()
    if why is not None:
        # A failed read leaves the transaction unusable; the row comes back.
        await session.rollback()
        await session.refresh(export)
        _failed(export, why, now)
    else:
        export.status = STATUS_READY
        export.error = None
        export.filename = written.filename
        export.file_url = url
        export.size_bytes = size
        export.missing_files = len(written.missing)
        export.finished_at = now
        export.expires_at = now + KEPT
    session.add(export)
    notification_id = await _tell(session, export)
    await session.commit()
    return export.status, notification_id


async def _tell(session: AsyncSession, export: DataExport) -> int | None:
    """The requester hears it is ready, or that it failed."""
    from app.domains.notifications.models import NOTIFICATION_TYPE_DATA_EXPORT
    from app.domains.notifications.service import create_notification

    if export.requested_by_id is None or export.id is None:
        return None
    notification = await create_notification(
        session,
        account_id=export.account_id,
        user_id=export.requested_by_id,
        notification_type=NOTIFICATION_TYPE_DATA_EXPORT,
        primary_actor_type="DataExport",
        primary_actor_id=export.id,
        meta={"title": export.filename or "", "status": export.status},
    )
    return notification.id


async def _store(account_id: int, path: Path, filename: str) -> str:
    from app.core.storage import object_url, presigned_put_url

    key = f"accounts/{account_id}/exports/{uuid4().hex}/{filename}"
    size = path.stat().st_size

    async def chunks() -> AsyncIterator[bytes]:
        with path.open("rb") as handle:
            while chunk := handle.read(CHUNK):
                yield chunk

    async with httpx.AsyncClient(timeout=_PUT_TIMEOUT) as client:
        resp = await client.put(
            presigned_put_url(key),
            content=chunks(),
            headers={"Content-Type": "application/zip", "Content-Length": str(size)},
        )
        resp.raise_for_status()
    return object_url(key)


# ---------------------------------------------------------------------------
# The ZIP
# ---------------------------------------------------------------------------
@dataclass
class Written:
    path: Path
    filename: str
    rows: dict[str, int] = field(default_factory=dict)
    # Files that could not be copied: (path in the ZIP, why).
    missing: list[tuple[str, str]] = field(default_factory=list)


def _slug(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:40] or "cuenta"


async def write_zip(session: AsyncSession, export: DataExport, folder: Path) -> Written:
    """The account's tables and, when asked, its files, in ``folder``."""
    from app.core.i18n import user_locale
    from app.domains.accounts.models import Account
    from app.domains.users.models import User

    load_tables()
    account = await session.get(Account, export.account_id)
    requester = await session.get(User, export.requested_by_id) if export.requested_by_id else None
    made = export.started_at or _now()
    root = f"alostudio-{_slug(account.name if account else '')}-{made:%Y-%m-%d}"
    written = Written(path=folder / f"{root}.zip", filename=f"{root}.zip")
    with zipfile.ZipFile(written.path, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        for sheet in SHEETS:
            copied: dict[Any, str] = {}
            if export.include_files and sheet.file:
                copied = await _copy_files(session, zf, root, sheet, export.account_id, written, folder)
            written.rows[sheet.path] = await _write_sheet(session, zf, root, sheet, export.account_id, copied)
            _check_size(written.path)
        zf.writestr(
            f"{root}/README.txt",
            readme(
                user_locale(requester),
                account=account.name if account else "",
                made=made,
                by=(requester.name or requester.email or "") if requester else "",
                include_files=export.include_files,
                rows=written.rows,
                missing=written.missing,
            ),
        )
    _check_size(written.path)
    return written


def _check_size(path: Path) -> None:
    if path.stat().st_size > MAX_BYTES:
        raise TooBig


def load_tables() -> None:
    """Every table the ZIP reads, also in the worker, which does not import
    the web app. ``import_all_models`` reaches ``app/domains/*/models.py``;
    these modules declare theirs elsewhere (Alembic imports the MCP ones the
    same way)."""
    from app.core.models_registry import import_all_models

    import_all_models()
    import app.domains.conversations.message_embeddings
    import app.domains.instagram.autoreply_models
    import app.domains.instagram.post_autoreply_models
    import app.mcp.audit
    import app.mcp.models  # noqa: F401


def _table(sheet: Sheet) -> Table:
    return SQLModel.metadata.tables[sheet.table]


def columns(sheet: Sheet) -> list[Column[Any]]:
    """What a sheet writes: its columns, never a secret or a vector."""
    table = _table(sheet)
    chosen = (
        [table.c[name] for name in sheet.columns]
        if sheet.columns
        else [c for c in table.columns if c.name not in sheet.drop]
    )
    return [
        c
        for c in chosen
        if not SECRET.search(c.name) and "embedding" not in c.name and not isinstance(c.type, Vector)
    ]


def _belongs(sheet: Sheet, account_id: int) -> ColumnElement[bool]:
    table = _table(sheet)
    if sheet.via is not None:
        column, parent_name, key = sheet.via
        parent = SQLModel.metadata.tables[parent_name]
        return table.c[column].in_(select(parent.c[key]).where(parent.c.account_id == account_id))
    return table.c[sheet.account_column] == account_id


def _stored(value: Any) -> str | None:
    """The stored file's URL when ``value`` points into our store (a URL
    or an object key); None for a link elsewhere or nothing."""
    from app.core.storage import object_url

    if not value or not isinstance(value, str):
        return None
    if not value.startswith(("http://", "https://")):
        return object_url(value)
    return value if value.startswith(object_url("").rstrip("/") + "/") else None


def _file_name(row_id: Any, url: str, name: Any) -> str:
    from app.domains.uploads.service import safe_filename

    base = name if isinstance(name, str) and name else unquote(urlparse(url).path.rsplit("/", 1)[-1])
    return f"{row_id}-{safe_filename(base)}"


async def _copy_files(
    session: AsyncSession,
    zf: zipfile.ZipFile,
    root: str,
    sheet: Sheet,
    account_id: int,
    written: Written,
    folder: Path,
) -> dict[Any, str]:
    """Copy a sheet's stored files to ``<folder>/files/``. Returns where each
    row's file went; the ones that failed go to ``written.missing``."""
    from app.core.outbound import guarded_client
    from app.core.storage import signed_read_url

    assert sheet.file is not None
    table = _table(sheet)
    name_column = table.c[sheet.file_name] if sheet.file_name else None
    picked = [table.c.id, table.c[sheet.file], *([name_column] if name_column is not None else [])]
    rows = (
        await session.exec(select(*picked).where(_belongs(sheet, account_id)).order_by(table.c.id))
    ).all()
    copied: dict[Any, str] = {}
    scratch = folder / "file.part"
    async with guarded_client(timeout=_GET_TIMEOUT) as client:
        for row in rows:
            url = _stored(row[1])
            if url is None:
                continue
            inside = f"{sheet.folder}/files/{_file_name(row[0], url, row[2] if len(row) > 2 else None)}"
            try:
                async with client.stream(
                    "GET", signed_read_url(url, account_id=account_id)
                ) as resp:
                    resp.raise_for_status()
                    with scratch.open("wb") as handle:
                        async for chunk in resp.aiter_bytes(CHUNK):
                            handle.write(chunk)
            except httpx.HTTPError as exc:
                written.missing.append((inside, type(exc).__name__))
                continue
            # Photos, audio and video are compressed already.
            await asyncio.to_thread(
                zf.write, scratch, f"{root}/{inside}", compress_type=zipfile.ZIP_STORED
            )
            copied[row[0]] = inside
            _check_size(written.path)
    scratch.unlink(missing_ok=True)
    return copied


async def _write_sheet(
    session: AsyncSession,
    zf: zipfile.ZipFile,
    root: str,
    sheet: Sheet,
    account_id: int,
    copied: dict[Any, str],
) -> int:
    """One table as CSV (UTF-8 with BOM, like the reports' export), read in
    batches. A sheet with files says where each one went in ``file`` and
    leaves out the store's internal address. Returns the rows written."""
    table = _table(sheet)
    chosen = columns(sheet)
    names = [c.name for c in chosen]
    file_at = names.index(sheet.file) if sheet.file in names else None
    statement = select(*chosen).where(_belongs(sheet, account_id)).order_by(*table.primary_key.columns)
    count = 0
    with (
        zf.open(f"{root}/{sheet.path}", "w", force_zip64=True) as raw,
        io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text,
    ):
        writer = csv.writer(text)
        writer.writerow(names + (["file"] if sheet.file else []))
        result = await session.stream(statement.execution_options(yield_per=BATCH))
        async for part in result.partitions(BATCH):
            for row in part:
                values = [cell(v) for v in row]
                if sheet.file:
                    if file_at is not None and _stored(row[file_at]):
                        values[file_at] = ""
                    values.append(copied.get(row._mapping.get("id"), ""))
                writer.writerow(values)
                count += 1
    return count


def cell(value: Any) -> str:
    """A value as CSV text: dates in ISO 8601, JSON as JSON, and a text a
    spreadsheet would run as a formula with an apostrophe in front."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, default=str)
    text = str(value)
    if isinstance(value, str) and text.startswith(_FORMULA) and not _NUMBER.fullmatch(text):
        return "'" + text
    return text


def readme(
    locale: str,
    *,
    account: str,
    made: datetime,
    by: str,
    include_files: bool,
    rows: dict[str, int],
    missing: list[tuple[str, str]],
) -> str:
    """What the ZIP holds, in the requester's language."""
    from app.core.i18n import t

    folders = sorted({path.split("/", 1)[0] for path in rows})
    lines = [
        t(locale, "export.readme.title", account=account),
        t(locale, "export.readme.made", date=f"{made:%Y-%m-%d %H:%M} UTC", user=by)
        if by
        else t(locale, "export.readme.made_anonymous", date=f"{made:%Y-%m-%d %H:%M} UTC"),
        t(locale, "export.readme.with_files" if include_files else "export.readme.without_files"),
        "",
        t(locale, "export.readme.format"),
        t(locale, "export.readme.ids"),
        t(locale, "export.readme.formula"),
        "",
        t(locale, "export.readme.folders"),
        *(f"  {name}/  {t(locale, f'export.readme.folder.{name}')}" for name in folders),
        "",
        t(locale, "export.readme.not_included"),
        "",
        t(locale, "export.readme.rows"),
        *(f"  {path}: {count}" for path, count in rows.items()),
    ]
    if missing:
        lines += ["", t(locale, "export.readme.missing"), *(f"  {path} ({why})" for path, why in missing)]
    return "\r\n".join(lines) + "\r\n"


__all__ = [
    "ERROR_FAILED",
    "ERROR_STOPPED",
    "ERROR_TOO_BIG",
    "JOB_TIMEOUT_SECONDS",
    "KEPT",
    "MAX_BYTES",
    "PER_DAY",
    "SHOWN",
    "TooBig",
    "Written",
    "available",
    "cell",
    "columns",
    "delete_stored",
    "discard",
    "expire",
    "fail_stale",
    "get_export",
    "list_exports",
    "pending_ids",
    "process",
    "readme",
    "record_download",
    "request_export",
    "stream",
    "write_zip",
]
