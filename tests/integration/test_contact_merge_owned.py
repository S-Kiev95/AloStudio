"""Merging contacts keeps what belongs to the contact that goes away: its
appointments, CRM sales, payments and activities, its lifecycle and its
handoff rule move to the one that stays (deleting it took them, or left them
without a contact). Where a contact has only one, the base's wins."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlmodel import select

from app.domains.appointments.models import Appointment
from app.domains.contacts.models import Contact
from app.domains.crm.models import (
    STAGE_WON,
    CrmActivity,
    CrmOpportunity,
    CrmPayment,
    CrmPipeline,
    CrmStage,
)
from app.domains.handoff.models import SCOPE_CONTACT, HandoffRule
from app.domains.lifecycle.models import ContactLifecycle, LifecycleChange
from tests.integration import test_contacts_router as contacts_tests

pytestmark = pytest.mark.integration

client = contacts_tests.client
seeded = contacts_tests.seeded


async def _pair(db_session, account_id: int) -> tuple[int, int]:
    base = Contact(account_id=account_id, name="Base")
    mergee = Contact(account_id=account_id, name="Mergee")
    db_session.add_all([base, mergee])
    await db_session.flush()
    return base.id, mergee.id


async def _merge(client, account_id: int, headers, base_id: int, mergee_id: int) -> None:
    resp = await client.post(
        f"/api/v1/accounts/{account_id}/actions/contact_merge",
        json={"base_contact_id": base_id, "mergee_contact_id": mergee_id},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text


async def _owners(db_session, model, ids: list[int]) -> list[int]:
    rows = (await db_session.exec(select(model).where(model.id.in_(ids)))).all()
    return sorted(r.contact_id for r in rows)


async def test_the_mergees_records_move_to_the_base(client, seeded, db_session):
    owner, _, _, admin_h, _ = seeded
    account_id, user_id = owner.account.id, owner.user.id
    base_id, mergee_id = await _pair(db_session, account_id)
    pipeline = CrmPipeline(account_id=account_id, name="Ventas", is_default=True)
    db_session.add(pipeline)
    await db_session.flush()
    stage = CrmStage(account_id=account_id, pipeline_id=pipeline.id, name="Ganada", kind=STAGE_WON, position=1)
    db_session.add(stage)
    await db_session.flush()
    soon = datetime.now(UTC) + timedelta(days=1)
    rows = {
        Appointment: Appointment(
            account_id=account_id, contact_id=mergee_id, title="Entrevista",
            starts_at=soon, ends_at=soon + timedelta(hours=1), created_by_id=user_id,
        ),
        CrmOpportunity: CrmOpportunity(
            account_id=account_id, pipeline_id=pipeline.id, stage_id=stage.id,
            contact_id=mergee_id, title="Curso anual", value=1000, currency="UYU",
        ),
        CrmPayment: CrmPayment(
            account_id=account_id, contact_id=mergee_id, amount=Decimal("1500.00"), paid_on=date.today(),
        ),
        CrmActivity: CrmActivity(
            account_id=account_id, kind="call", title="Llamar", due_at=soon, owner_id=user_id,
            contact_id=mergee_id,
        ),
        LifecycleChange: LifecycleChange(
            account_id=account_id, contact_id=mergee_id, from_key=None, to_key="lead", user_id=user_id,
        ),
    }
    db_session.add_all(rows.values())
    db_session.add(
        ContactLifecycle(contact_id=mergee_id, account_id=account_id, stage_key="lead", changed_at=soon)
    )
    db_session.add(HandoffRule(account_id=account_id, scope=SCOPE_CONTACT, contact_id=mergee_id, user_id=user_id))
    await db_session.flush()
    ids = {model: row.id for model, row in rows.items()}

    await _merge(client, account_id, admin_h, base_id, mergee_id)

    db_session.expire_all()
    for model, row_id in ids.items():
        assert await _owners(db_session, model, [row_id]) == [base_id], model.__name__
    stage_row = await db_session.get(ContactLifecycle, base_id)
    assert stage_row is not None and stage_row.stage_key == "lead"
    rule = (await db_session.exec(select(HandoffRule).where(HandoffRule.account_id == account_id))).all()
    assert [(r.contact_id, r.user_id) for r in rule] == [(base_id, user_id)]


async def test_where_a_contact_has_only_one_the_base_wins(client, seeded, db_session):
    owner, _, _, admin_h, _ = seeded
    account_id, user_id = owner.account.id, owner.user.id
    base_id, mergee_id = await _pair(db_session, account_id)
    now = datetime.now(UTC)
    db_session.add_all(
        [
            ContactLifecycle(contact_id=base_id, account_id=account_id, stage_key="customer", changed_at=now),
            ContactLifecycle(contact_id=mergee_id, account_id=account_id, stage_key="lead", changed_at=now),
            HandoffRule(account_id=account_id, scope=SCOPE_CONTACT, contact_id=base_id, user_id=user_id),
            HandoffRule(account_id=account_id, scope=SCOPE_CONTACT, contact_id=mergee_id, to_ai=True),
        ]
    )
    await db_session.flush()

    await _merge(client, account_id, admin_h, base_id, mergee_id)

    db_session.expire_all()
    stages = (await db_session.exec(select(ContactLifecycle).where(ContactLifecycle.account_id == account_id))).all()
    assert [(s.contact_id, s.stage_key) for s in stages] == [(base_id, "customer")]
    rules = (await db_session.exec(select(HandoffRule).where(HandoffRule.account_id == account_id))).all()
    assert [(r.contact_id, r.user_id, r.to_ai) for r in rules] == [(base_id, user_id, False)]
