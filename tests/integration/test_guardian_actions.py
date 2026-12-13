"""The Guardian's actions: proposed, confirmed by the owner, run once."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import get_settings
from app.domains.guardian import actions
from app.domains.guardian.models import GuardianAction

pytestmark = pytest.mark.integration


class FakeQueue:
    def __init__(self, ids):
        self.keys = {"arq:queue": list(ids), **{f"arq:job:{i}": "x" for i in ids}}

    async def zrange(self, name, start, end):
        return [i.encode() for i in self.keys.get(name, [])]

    async def delete(self, *names):
        for name in names:
            self.keys.pop(name, None)


async def test_confirmed_once_and_only_by_the_chat_that_asked(db_session) -> None:
    action = await actions.propose(db_session, choice="restart_worker", chat_id="42")
    assert action is not None and action.status == "pending"
    assert (action.kind, action.target) == ("restart", "worker")

    stranger, text = await actions.decide(
        db_session, action_id=action.id, chat_id="99", confirm=True
    )
    assert stranger is None and "No encuentro" in text

    running, text = await actions.decide(
        db_session, action_id=action.id, chat_id="42", confirm=True
    )
    assert running is not None and running.status == "running"
    assert text.startswith("En marcha")

    again, text = await actions.decide(db_session, action_id=action.id, chat_id="42", confirm=True)
    assert again is None and "ya no está esperando" in text


async def test_a_late_confirmation_does_nothing(db_session) -> None:
    action = await actions.propose(db_session, choice="clear_queue", chat_id="42")
    action.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.add(action)
    await db_session.commit()

    decided, text = await actions.decide(
        db_session, action_id=action.id, chat_id="42", confirm=True
    )

    assert decided is None and "venció" in text
    await db_session.refresh(action)
    assert action.status == "expired"


async def test_cancel_and_unknown_choices(db_session) -> None:
    assert await actions.propose(db_session, choice="rm_rf", chat_id="42") is None
    action = await actions.propose(db_session, choice="restore_test", chat_id="42")

    decided, text = await actions.decide(
        db_session, action_id=action.id, chat_id="42", confirm=False
    )

    assert decided is None and text.startswith("Cancelado")
    await db_session.refresh(action)
    assert action.status == "cancelled"


async def test_clearing_the_queue_removes_the_waiting_jobs(db_session) -> None:
    action = await actions.propose(db_session, choice="clear_queue", chat_id="42")
    queue = FakeQueue(["a1", "b2"])

    text = await actions.execute(db_session, action, queue)

    assert "2 tareas" in text
    assert queue.keys == {}
    await db_session.refresh(action)
    assert action.status == "done" and action.finished_at is not None


async def test_restart_only_touches_alostudio_units(db_session, monkeypatch) -> None:
    calls = []

    async def fake_run(*argv, timeout):
        calls.append(argv)
        return 0, ""

    monkeypatch.setattr(actions, "_run", fake_run)
    action = await actions.propose(db_session, choice="restart_panel", chat_id="42")

    text = await actions.execute(db_session, action, FakeQueue([]))

    assert "panel" in text
    assert calls[0][0] == "systemd-run" and calls[0][-1] == "alostudio-frontend"
    rogue = GuardianAction(
        kind="restart", target="postgres", chat_id="42", expires_at=datetime.now(UTC)
    )
    db_session.add(rogue)
    await db_session.commit()
    assert "no se puede reiniciar" in await actions.execute(db_session, rogue, FakeQueue([]))
    assert rogue.status == "failed"
    assert len(calls) == 1


async def test_restore_test_needs_its_script(db_session, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "guardian_restore_test_script", "")
    action = await actions.propose(db_session, choice="restore_test", chat_id="42")

    text = await actions.execute(db_session, action, FakeQueue([]))

    assert "no está configurada" in text
    assert action.status == "failed"


async def test_the_question_is_a_question(db_session) -> None:
    action = await actions.propose(db_session, choice="restart_panel", chat_id="42")

    question = actions.confirm_question(action)

    assert question.startswith("¿Confirmás reiniciar el panel de AloStudio?\n")
    assert question.endswith("vence en 15 minutos.")
