"""The knowledge base and privacy (F19, paso 5): each search that found
something is kept with who asked and for whom, for twelve months; deleting a
document, or the contact it belongs to, deletes its file too; merging
contacts keeps their documents; and the contact's card lists and uploads its
own."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import select

from app.domains.contacts.models import Contact
from app.domains.knowledge import service as knowledge
from app.domains.knowledge.models import KnowledgeDocument, KnowledgeQuery
from app.domains.knowledge.service import Viewer
from app.workers import knowledge as main_worker
from app.workers.scheduler import WorkerSettings
from tests.integration import test_knowledge as knowledge_tests

pytestmark = pytest.mark.integration

client = knowledge_tests.client
store = knowledge_tests.store
library = knowledge_tests.library
_upload = knowledge_tests._upload
_read_all = knowledge_tests._read_all
_titles = knowledge_tests._titles


@pytest.fixture
def deleted(monkeypatch) -> list[str]:
    """The object store's deletes, by key."""
    keys: list[str] = []

    async def fake_delete(key: str) -> None:
        keys.append(key)

    monkeypatch.setattr("app.domains.media_library.service.delete_object", fake_delete)
    monkeypatch.setattr("app.core.storage.object_url", lambda key: f"http://minio.test/{key}")
    return keys


async def _queries(db_session, account_id: int) -> list[KnowledgeQuery]:
    return list(
        (
            await db_session.exec(
                select(KnowledgeQuery).where(KnowledgeQuery.account_id == account_id).order_by(KnowledgeQuery.id)
            )
        ).all()
    )


async def test_searches_in_the_panel_are_kept_and_shown_per_document(client, db_session, library):
    base, admin_h = library["base"], library["admin_h"]
    owner, juan = library["owner"], library["juan"]
    contract_id = library["ids"]["Contrato de Juan Pérez"]

    r = await client.post(f"{base}/search", json={"q": "cuota mensual", "as_contact_id": juan.id}, headers=admin_h)
    assert _titles(r.json()["results"]) == {"Contrato de Juan Pérez"}
    # Nothing found: nothing kept.
    r = await client.post(f"{base}/search", json={"q": "estacionamiento para bicicletas"}, headers=admin_h)
    assert r.json()["results"] == []
    # A search without ``via`` (the code's own use) is not kept either.
    await knowledge.search(db_session, Viewer.for_customer(owner.account.id, juan.id), "cuota mensual")

    [kept] = await _queries(db_session, owner.account.id)
    assert (kept.via, kept.user_id, kept.contact_id, kept.query) == ("panel", owner.user.id, juan.id, "cuota mensual")
    assert kept.document_ids == [contract_id]

    r = await client.get(f"{base}/{contract_id}/queries", headers=admin_h)
    assert r.status_code == 200, r.text
    [shown] = r.json()["queries"]
    assert (shown["via"], shown["user_id"], shown["contact_name"], shown["query"]) == (
        "panel", owner.user.id, "Juan Pérez", "cuota mensual",
    )
    prices_id = library["ids"]["Lista de precios 2027"]
    assert (await client.get(f"{base}/{prices_id}/queries", headers=admin_h)).json()["queries"] == []
    # Only administrators see who asked what.
    denied = await client.get(f"{base}/{contract_id}/queries", headers=library["seller_h"])
    assert denied.status_code in (401, 403)


async def _old_and_new(db_session, account_id: int, now: datetime) -> None:
    for age, text in ((timedelta(days=366), "hace un año y un día"), (timedelta(days=364), "hace casi un año")):
        db_session.add(
            KnowledgeQuery(account_id=account_id, via="panel", query=text, document_ids=[], created_at=now - age)
        )
    await db_session.flush()


async def test_searches_are_kept_twelve_months(db_session, library):
    """The owner's choice (2026-12-05): older searches are deleted, every
    account's."""
    now = datetime.now(UTC)
    owner, (other, _) = library["owner"], await knowledge_tests._seed_user(db_session, "kb-old")
    await _old_and_new(db_session, owner.account.id, now)
    await _old_and_new(db_session, other.account.id, now)

    assert timedelta(days=365) == knowledge.QUERIES_KEPT
    assert await knowledge.forget_old_queries(db_session, now=now) == 2
    for account_id in (owner.account.id, other.account.id):
        assert [q.query for q in await _queries(db_session, account_id)] == ["hace casi un año"]


async def test_the_daily_job_forgets_old_searches(db_session, library):
    await _old_and_new(db_session, library["owner"].account.id, datetime.now(UTC))
    connection = db_session.bind
    async with connection.begin_nested():
        assert await main_worker.forget_old_queries_task({"engine": connection}) == {"deleted": 1}
    assert [q.query for q in await _queries(db_session, library["owner"].account.id)] == ["hace casi un año"]

    WorkerSettings.configure()
    [job] = [c for c in WorkerSettings.cron_jobs if c.coroutine is main_worker.forget_old_queries_task]
    assert (job.hour, job.minute) == ({5}, {29})


async def test_deleting_a_document_deletes_its_file(client, db_session, library, deleted):
    base, admin_h = library["base"], library["admin_h"]
    prices_id = library["ids"]["Lista de precios 2027"]
    url = (await db_session.get(KnowledgeDocument, prices_id)).file_url

    r = await client.delete(f"{base}/{prices_id}", headers=admin_h)

    assert r.status_code == 200, r.text
    assert deleted == [url.removeprefix("http://minio.test/")]


async def test_a_file_elsewhere_is_left_alone(deleted):
    await knowledge.delete_files(["https://otro.example/archivo.pdf"])
    assert deleted == []


async def test_deleting_a_contact_deletes_its_documents_files(client, db_session, library, deleted):
    owner, juan = library["owner"], library["juan"]
    account_id = owner.account.id
    contract_id = library["ids"]["Contrato de Juan Pérez"]
    url = (await db_session.get(KnowledgeDocument, contract_id)).file_url
    await client.post(
        f"{library['base']}/search", json={"q": "cuota mensual", "as_contact_id": juan.id}, headers=library["admin_h"]
    )

    r = await client.delete(f"/api/v1/accounts/{owner.account.id}/contacts/{juan.id}", headers=library["admin_h"])

    assert r.status_code == 200, r.text
    assert deleted == [url.removeprefix("http://minio.test/")]
    db_session.expire_all()
    assert await db_session.get(KnowledgeDocument, contract_id) is None
    # What was asked for Juan goes with him.
    assert await _queries(db_session, account_id) == []


async def test_deleting_a_contact_without_documents_deletes_no_file(client, db_session, library, deleted):
    owner, pedro = library["owner"], library["pedro"]
    r = await client.delete(f"/api/v1/accounts/{owner.account.id}/contacts/{pedro.id}", headers=library["admin_h"])
    assert r.status_code == 200, r.text
    assert deleted == []


async def test_merging_contacts_keeps_the_documents_and_searches(client, db_session, library):
    owner, juan, pedro = library["owner"], library["juan"], library["pedro"]
    account_id, juan_id, pedro_id = owner.account.id, juan.id, pedro.id
    contract_id = library["ids"]["Contrato de Juan Pérez"]
    await client.post(
        f"{library['base']}/search", json={"q": "cuota mensual", "as_contact_id": juan.id}, headers=library["admin_h"]
    )

    r = await client.post(
        f"/api/v1/accounts/{owner.account.id}/actions/contact_merge",
        json={"base_contact_id": pedro.id, "mergee_contact_id": juan.id},
        headers=library["admin_h"],
    )

    assert r.status_code == 200, r.text
    db_session.expire_all()
    assert await db_session.get(Contact, juan_id) is None
    document = await db_session.get(KnowledgeDocument, contract_id)
    assert document is not None and document.contact_id == pedro_id
    [kept] = await _queries(db_session, account_id)
    assert kept.contact_id == pedro_id
    # Pedro now reaches the contract.
    found = await knowledge.search(db_session, Viewer.for_customer(account_id, pedro_id), "cuota mensual")
    assert _titles(found) == {"Contrato de Juan Pérez"}


async def test_the_contact_card_lists_and_uploads_its_documents(client, db_session, library):
    base, admin_h = library["base"], library["admin_h"]
    juan, pedro = library["juan"], library["pedro"]

    r = await _upload(
        client, base, admin_h, "recibo.txt", "Recibo de Pedro: pagó marzo.".encode(),
        title="Recibo de Pedro", customers="contact", contact_id=pedro.id, team="admins",
    )
    assert r.status_code == 200, r.text
    await _read_all(db_session)

    async def titles(contact_id: int, headers) -> set[str]:
        body = (await client.get(base, params={"contact_id": contact_id}, headers=headers)).json()
        return {d["title"] for d in body["documents"]}

    assert await titles(pedro.id, admin_h) == {"Recibo de Pedro"}
    assert await titles(juan.id, admin_h) == {"Contrato de Juan Pérez"}
    # On the card, a person still sees only what their role allows.
    assert await titles(pedro.id, library["seller_h"]) == set()
    assert await titles(juan.id, library["seller_h"]) == {"Contrato de Juan Pérez"}
