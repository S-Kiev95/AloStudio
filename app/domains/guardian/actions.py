"""What the owner can ask the Guardian to do (Vigilante, etapa 4).

Three actions, chosen by the owner on 2026-12-11: test the restore of the
last backup (into a throwaway database), restart a piece of AloStudio, and
clear the worker's queue when it is stuck. Each one is proposed, waits for
the owner's confirmation for 15 minutes, runs in its own worker job and
leaves a row in ``guardian_actions``. Nothing else is possible: there is no
free command, and the services that can be restarted are a fixed list.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.domains.guardian.collect import mask
from app.domains.guardian.models import (
    ACTION_CANCELLED,
    ACTION_CLEAR_QUEUE,
    ACTION_DONE,
    ACTION_EXPIRED,
    ACTION_FAILED,
    ACTION_PENDING,
    ACTION_RESTART,
    ACTION_RESTORE_TEST,
    ACTION_RUNNING,
    GuardianAction,
)

log = logging.getLogger(__name__)

CONFIRM_WINDOW = timedelta(minutes=15)
RESTORE_TIMEOUT_SECONDS = 15 * 60
QUEUE_KEY = "arq:queue"
JOB_KEY_PREFIX = "arq:job:"

# The only units a restart can touch.
SERVICES = {
    "backend": "alostudio-backend",
    "worker": "alostudio-worker",
    "panel": "alostudio-frontend",
}

# What a button asks for: ``(kind, target)``.
CHOICES: dict[str, tuple[str, str]] = {
    "restore_test": (ACTION_RESTORE_TEST, ""),
    "restart_backend": (ACTION_RESTART, "backend"),
    "restart_worker": (ACTION_RESTART, "worker"),
    "restart_panel": (ACTION_RESTART, "panel"),
    "clear_queue": (ACTION_CLEAR_QUEUE, ""),
}

CHOICE_LABELS = {
    "restore_test": "Probar la restauración",
    "restart_backend": "Reiniciar el backend",
    "restart_worker": "Reiniciar el worker",
    "restart_panel": "Reiniciar el panel",
    "clear_queue": "Vaciar la cola",
}


class _QueueRedis(Protocol):
    async def zrange(self, name: str, start: int, end: int) -> Any: ...
    async def delete(self, *names: str) -> Any: ...


def enabled() -> bool:
    return get_settings().guardian_actions_enabled


def describe(action: GuardianAction) -> tuple[str, str]:
    """``(what, detail)``: the action in a few words, then what it means."""
    if action.kind == ACTION_RESTORE_TEST:
        return (
            "probar la restauración",
            "Baja la última copia de R2, la restaura en una base aparte y compara "
            "los números. No toca la base real; tarda unos minutos.",
        )
    if action.kind == ACTION_RESTART:
        return (
            f"reiniciar el {action.target} de AloStudio",
            "Deja de responder unos segundos.",
        )
    if action.kind == ACTION_CLEAR_QUEUE:
        return (
            "vaciar la cola del worker",
            "Las tareas que estén esperando se pierden (mensajes programados, "
            "avisos, publicaciones en espera).",
        )
    return action.kind, ""


def confirm_question(action: GuardianAction) -> str:
    what, detail = describe(action)
    return f"¿Confirmás {what}?\n{detail}\nEl pedido vence en 15 minutos."


async def propose(session: AsyncSession, *, choice: str, chat_id: str) -> GuardianAction | None:
    """A pending action for a button, or None for an unknown one."""
    if choice not in CHOICES:
        return None
    kind, target = CHOICES[choice]
    action = GuardianAction(
        kind=kind,
        target=target,
        chat_id=chat_id,
        expires_at=datetime.now(UTC) + CONFIRM_WINDOW,
    )
    session.add(action)
    await session.commit()
    await session.refresh(action)
    log.info("guardian.action_proposed id=%s kind=%s target=%s", action.id, kind, target)
    return action


async def decide(
    session: AsyncSession, *, action_id: int, chat_id: str, confirm: bool
) -> tuple[GuardianAction | None, str]:
    """Confirm or cancel; returns the action when it should run now."""
    action = (
        await session.exec(select(GuardianAction).where(GuardianAction.id == action_id))
    ).first()
    if action is None or action.chat_id != chat_id:
        return None, "No encuentro ese pedido."
    if action.status != ACTION_PENDING:
        return None, "Ese pedido ya no está esperando confirmación."
    now = datetime.now(UTC)
    if action.expires_at <= now:
        action.status = ACTION_EXPIRED
        session.add(action)
        await session.commit()
        return None, "Ese pedido venció (15 minutos). Pedilo de nuevo con /acciones."
    if not confirm:
        action.status = ACTION_CANCELLED
        action.finished_at = now
        session.add(action)
        await session.commit()
        log.info("guardian.action_cancelled id=%s", action.id)
        return None, "Cancelado, no hice nada."
    action.status = ACTION_RUNNING
    action.confirmed_at = now
    session.add(action)
    await session.commit()
    log.info("guardian.action_confirmed id=%s kind=%s", action.id, action.kind)
    what, detail = describe(action)
    return action, f"En marcha: {what}. {detail}"


async def _run(*argv: str, timeout: float) -> tuple[int, str]:
    proc = await asyncio.create_subprocess_exec(
        *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return 124, "se pasó del tiempo"
    return proc.returncode or 0, out.decode("utf-8", "replace")


async def _restore_test() -> tuple[bool, str]:
    script = get_settings().guardian_restore_test_script
    if not script:
        return False, "La prueba de restauración no está configurada en este servidor."
    code, out = await _run("bash", script, "--sin-aviso", timeout=RESTORE_TIMEOUT_SECONDS)
    # The script writes its own log; its last lines say how it went.
    tail = _restore_log_tail()
    if code == 0:
        return True, "La copia se restauró bien y los números coinciden.\n" + tail
    return False, f"La prueba falló ({code}).\n" + (tail or mask(out[-500:]))


def _restore_log_tail(lines: int = 9) -> str:
    path = get_settings().guardian_backup_log
    if not path:
        return ""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            tail = [line.rstrip() for line in fh.readlines() if " prueba: " in line][-lines:]
    except OSError:
        return ""
    return "\n".join(line.split(" prueba: ", 1)[1] for line in tail)


async def _restart(target: str) -> tuple[bool, str]:
    unit = SERVICES.get(target)
    if unit is None:
        return False, "Ese servicio no se puede reiniciar desde acá."
    # In 5 s, from a systemd timer: restarting the worker ends this very
    # job, and the owner should get the message before that.
    code, out = await _run(
        "systemd-run",
        "--user",
        "--on-active=5",
        "--collect",
        "/usr/bin/systemctl",
        "--user",
        "restart",
        unit,
        timeout=30,
    )
    if code != 0:
        return False, f"systemd no aceptó el reinicio ({code}): {mask(out[-300:])}"
    return True, f"El {target} se reinicia en 5 segundos y en unos segundos más vuelve a responder."


async def _clear_queue(redis: _QueueRedis) -> tuple[bool, str]:
    ids = await redis.zrange(QUEUE_KEY, 0, -1)
    keys = [JOB_KEY_PREFIX + (i.decode() if isinstance(i, bytes) else str(i)) for i in ids or []]
    if keys:
        await redis.delete(*keys)
    await redis.delete(QUEUE_KEY)
    return True, f"Cola vaciada: se sacaron {len(keys)} tareas que estaban esperando."


async def execute(session: AsyncSession, action: GuardianAction, redis: _QueueRedis) -> str:
    """Run a confirmed action and record how it went; returns the message."""
    try:
        if action.kind == ACTION_RESTORE_TEST:
            ok, text = await _restore_test()
        elif action.kind == ACTION_RESTART:
            ok, text = await _restart(action.target)
        elif action.kind == ACTION_CLEAR_QUEUE:
            ok, text = await _clear_queue(redis)
        else:
            ok, text = False, "Acción desconocida."
    except OSError as exc:
        ok, text = False, f"No se pudo ejecutar: {type(exc).__name__}"
    action.status = ACTION_DONE if ok else ACTION_FAILED
    action.result = text[:4000]
    action.finished_at = datetime.now(UTC)
    session.add(action)
    await session.commit()
    log.info("guardian.action_finished id=%s kind=%s ok=%s", action.id, action.kind, ok)
    return text


__all__ = [
    "CHOICES",
    "CHOICE_LABELS",
    "SERVICES",
    "confirm_question",
    "decide",
    "describe",
    "enabled",
    "execute",
    "propose",
]
