"""Measure the knowledge base search against ``casos_conocimiento.json``.

    python ops/llm/evaluar_conocimiento.py [etiqueta]

Loads the made-up documents of the file into a temporary account (with
their customers and who on the team sees them), reads them with the real
pieces and vectors (EmbeddingGemma when ``EMBEDDINGS_SERVICE_URL`` is set;
without it only the words search), runs the real ``service.search`` as each
case's viewer, and deletes everything afterwards.

A case says who asks (``cliente``, ``cliente:<contacto>``, ``equipo``,
``admin``), the documents that answer it (``espera``; ``[]``: nothing
should come back; absent: anything) and the ones it must never get
(``nunca``). Counts hit@1, hit@3, the right silences and the leaks, which
must be 0. Writes ``ops/llm/resultados/<etiqueta>.json``.
"""

from __future__ import annotations

import asyncio
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sqlmodel import delete  # noqa: E402

from app.core.db import get_session_factory  # noqa: E402
from app.core.embeddings import gemma_enabled  # noqa: E402
from app.core.models_registry import import_all_models  # noqa: E402
from app.domains.accounts.models import Account  # noqa: E402
from app.domains.contacts.models import Contact  # noqa: E402
from app.domains.knowledge import extract, service  # noqa: E402
from app.domains.knowledge.models import (  # noqa: E402
    STATUS_READY,
    KnowledgeChunk,
    KnowledgeDocument,
)

import_all_models()

CASES = pathlib.Path(__file__).with_name("casos_conocimiento.json")
# Someone on the team who is not an administrator and has no grants.
TEAM_MEMBER_ID = -1


def viewer_for(account_id: int, who: str, contacts: dict[str, int]) -> service.Viewer:
    if who == "admin":
        return service.Viewer(account_id=account_id, user_id=TEAM_MEMBER_ID, is_admin=True)
    if who == "equipo":
        return service.Viewer(account_id=account_id, user_id=TEAM_MEMBER_ID)
    if who == "cliente":
        return service.Viewer.for_customer(account_id, None)
    if who.startswith("cliente:"):
        return service.Viewer.for_customer(account_id, contacts[who.removeprefix("cliente:")])
    raise ValueError(f"viewer desconocido: {who}")


def judge(case: dict, keys: list[str]) -> dict:
    """``keys``: the documents of the results, best first, without repeats."""
    expected = case.get("espera")
    leaks = sorted(set(keys) & set(case.get("nunca", [])))
    out = {"leaks": leaks, "hit1": None, "hit3": None, "silent": None}
    if expected == []:
        out["silent"] = not keys
    elif expected:
        out["hit1"] = bool(keys) and keys[0] in expected
        out["hit3"] = any(k in expected for k in keys[:3])
    return out


async def load(session, data: dict) -> tuple[int, dict[str, int], dict[int, str]]:
    account = Account(name="Evaluación de la Base de conocimiento")
    session.add(account)
    await session.flush()
    contacts: dict[str, int] = {}
    for doc in data["documentos"]:
        name = doc.get("contact")
        if name and name not in contacts:
            contact = Contact(account_id=account.id, name=name)
            session.add(contact)
            await session.flush()
            contacts[name] = contact.id  # type: ignore[assignment]
    keys: dict[int, str] = {}
    base = await service.default_base(session, account.id)  # type: ignore[arg-type]
    for doc in data["documentos"]:
        raw = doc["text"].encode("utf-8")
        pieces = extract.chunks(extract.sections(raw, doc["filename"]))
        row = KnowledgeDocument(
            account_id=account.id,  # type: ignore[arg-type]
            base_id=base.id,
            title=doc["title"],
            filename=doc["filename"],
            size_bytes=len(raw),
            file_url=f"eval://{doc['filename']}",
            status=STATUS_READY,
            customers=doc["customers"],
            contact_id=contacts.get(doc.get("contact") or ""),
            team=doc["team"],
            chunks_count=len(pieces),
        )
        session.add(row)
        await session.flush()
        vectors = await service._vectors(doc["title"], [p.content for p in pieces])
        for piece, vector in zip(pieces, vectors, strict=True):
            session.add(
                KnowledgeChunk(
                    document_id=row.id,  # type: ignore[arg-type]
                    account_id=account.id,  # type: ignore[arg-type]
                    position=piece.position,
                    content=piece.content,
                    source=piece.source,
                    embedding=vector,
                )
            )
        keys[row.id] = doc["key"]  # type: ignore[index]
    await session.commit()
    return account.id, contacts, keys  # type: ignore[return-value]


async def clean(session, account_id: int) -> None:
    await session.rollback()
    for model in (KnowledgeChunk, KnowledgeDocument, Contact):
        await session.exec(delete(model).where(model.account_id == account_id))  # type: ignore[call-overload]
    await session.exec(delete(Account).where(Account.id == account_id))  # type: ignore[call-overload]
    await session.commit()


async def main() -> None:
    label = sys.argv[1] if len(sys.argv) > 1 else "conocimiento"
    data = json.loads(CASES.read_text(encoding="utf-8"))
    print(f"vectores: {'EmbeddingGemma' if gemma_enabled() else 'no (solo palabras)'}", flush=True)
    results = []
    async with get_session_factory()() as session:
        started = time.monotonic()
        account_id, contacts, keys = await load(session, data)
        print(f"cargado en {time.monotonic() - started:.0f} s", flush=True)
        try:
            for case in data["casos"]:
                viewer = viewer_for(account_id, case["como"], contacts)
                started = time.monotonic()
                found = await service.search(session, viewer, case["q"])
                seconds = round(time.monotonic() - started, 2)
                got: list[str] = []
                for r in found:
                    key = keys.get(r["document_id"], "?")
                    if key not in got:
                        got.append(key)
                verdict = judge(case, got)
                results.append({**case, "got": got, "seconds": seconds, **verdict})
                bad = verdict["leaks"] or verdict["hit3"] is False or verdict["silent"] is False
                mark = "MAL" if bad else "OK "
                print(f"{mark} {case['como']:<20} | {case['q'][:50]:<50} | {', '.join(got) or '-'}", flush=True)
        finally:
            await clean(session, account_id)

    def share(field: str) -> str | None:
        rows = [r[field] for r in results if r[field] is not None]
        return f"{sum(rows)}/{len(rows)}" if rows else None

    summary = {
        "label": label,
        "vectors": gemma_enabled(),
        "hit1": share("hit1"),
        "hit3": share("hit3"),
        "silent": share("silent"),
        "leaks": sum(len(r["leaks"]) for r in results),
        "avg_seconds": round(sum(r["seconds"] for r in results) / len(results), 2),
    }
    print(json.dumps(summary, ensure_ascii=False))
    out_dir = pathlib.Path(__file__).with_name("resultados")
    out_dir.mkdir(exist_ok=True)
    (out_dir / f"{label}.json").write_text(
        json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if summary["leaks"]:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
