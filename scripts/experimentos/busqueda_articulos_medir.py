"""Mide la búsqueda del Centro de ayuda con el código de la app y OpenAI de verdad.

Carga los artículos de ``busqueda_articulos_datos.py`` y los 23 del
experimento de EmbeddingGemma, los indexa con ``reindex_article`` y busca
cada pregunta con ``vector_search``. Todo queda dentro de una transacción por
portal que al final se deshace: no deja nada en la base. Tarda menos de un
minuto.

Correr desde la raíz del repo, con el ``.env`` de la app:

    PYTHONPATH=. python scripts/experimentos/busqueda_articulos_medir.py [salida.json]

Con el ``PYTHONPATH`` apuntando a otra versión del código mide esa versión.
``MEDIR_ENV`` elige otro archivo de donde leer ``OPENAI_API_KEY``. Cuesta
menos de un centavo de dólar.
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import os
import ssl
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

import app.main  # noqa: F401  — registra todos los modelos
from app.core.config import get_settings
from app.domains.accounts.models import Account
from app.domains.portals.embeddings import reindex_article, vector_search
from app.domains.portals.models import ARTICLE_STATUS_PUBLISHED, Article, Portal

AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI))
from busqueda_articulos_datos import PORTALES  # noqa: E402

GRUPOS = {
    "manual": "Experimento de noviembre (artículos cortos)",
    "consultas": "Artículos cortos",
    "hondas": "Una sección de un artículo largo",
    "otro_idioma": "Pregunta en otro idioma",
}


def manual() -> dict:
    datos = json.loads((AQUI / "embeddinggemma_datos.json").read_text(encoding="utf-8"))
    return {
        "id": "manual",
        "idioma": "es",
        "articulos": [(a["id"], a["title"], a["content"]) for a in datos["articles"]],
        "manual": [(q["text"], q["article"]) for q in datos["queries"] if q["article"]],
    }


async def medir(engine, portal: dict) -> dict:
    marca = f"medir-{portal['id']}"
    async with engine.connect() as conn:
        tx = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False, autoflush=False)
        account = Account(name=f"Medición {portal['id']}")
        session.add(account)
        await session.flush()
        hc = Portal(account_id=account.id, name=portal["id"], slug=marca)
        session.add(hc)
        await session.flush()
        ids = {}
        for clave, titulo, contenido in portal["articulos"]:
            art = Article(
                account_id=account.id,
                portal_id=hc.id,
                title=titulo,
                content=contenido,
                slug=f"{marca}-{clave}",
                status=ARTICLE_STATUS_PUBLISHED,
                locale=portal["idioma"],
            )
            session.add(art)
            await session.flush()
            ids[art.id] = clave
        vectores = 0
        for art_id in ids:
            escritos = await reindex_article(session, article_id=art_id)
            assert escritos, f"no se indexó {ids[art_id]}"
            vectores += escritos

        await session.flush()
        gasto = await conn.scalar(
            text("select coalesce(sum(cost), 0) from usage_records where account_id = :a"),
            {"a": account.id},
        )
        filas = []
        for grupo in GRUPOS:
            for pregunta, esperado in portal.get(grupo, []):
                hits = await vector_search(
                    session, portal_id=hc.id, query=pregunta, limit=len(ids)
                )
                orden = [ids[a.id] for a in hits]
                filas.append(
                    {
                        "portal": portal["id"],
                        "grupo": grupo,
                        "pregunta": pregunta,
                        "esperado": esperado,
                        "puesto": orden.index(esperado) + 1 if esperado in orden else None,
                        "primero": orden[0] if orden else None,
                    }
                )
        await session.close()
        await tx.rollback()
    return {"filas": filas, "indice": (len(ids), vectores, float(gasto))}


def resumen(filas: list[dict]) -> str:
    def pct(k: int) -> str:
        n = sum(1 for f in filas if f["puesto"] and f["puesto"] <= k)
        return f"{100 * n / len(filas):5.1f} %"

    return f"{pct(1)}  {pct(3)}  {pct(5)}   ({len(filas)} preguntas)"


async def main(salida: str | None) -> None:
    settings = get_settings()
    if os.environ.get("MEDIR_ENV"):
        settings.openai_api_key = dotenv_values(os.environ["MEDIR_ENV"])["OPENAI_API_KEY"] or ""
    settings.embeddings_service_url = ""  # solo OpenAI
    engine = create_async_engine(settings.database_url, pool_size=12)
    try:
        partes = await asyncio.gather(*(medir(engine, p) for p in [*PORTALES, manual()]))
    finally:
        await engine.dispose()
    filas = [f for parte in partes for f in parte["filas"]]
    print(f"{'':45s} 1.º      en 3     en 5")
    for grupo, nombre in GRUPOS.items():
        print(f"{nombre:45s}{resumen([f for f in filas if f['grupo'] == grupo])}")
    nuevas = [f for f in filas if f["grupo"] in ("consultas", "hondas")]
    print(f"{'Los 8 negocios (cortos + sección de un largo)':45s}{resumen(nuevas)}")
    for p in PORTALES:
        propias = [f for f in nuevas if f["portal"] == p["id"]]
        print(f"  {p['id'] + ' (' + p['idioma'] + ')':43s}{resumen(propias)}")
    articulos, vectores, gasto = (sum(x) for x in zip(*(p["indice"] for p in partes)))
    print(f"{articulos} artículos, {vectores} vectores, indexarlos costó USD {gasto:.6f}")
    if salida:
        Path(salida).write_text(json.dumps(filas, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    # Cada llamada a OpenAI abre un cliente, y cargar los certificados frena a
    # todas las demás. Con cargarlos una vez alcanza.
    ssl.create_default_context = functools.cache(ssl.create_default_context)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else None))
