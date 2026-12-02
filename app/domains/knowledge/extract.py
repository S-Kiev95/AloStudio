"""From a file to searchable pieces, keeping where each piece comes from.

* PDF (with text): one section per page — «página 3».
* Word: paragraphs and tables in order; headings start a new piece.
* Excel and CSV: each row with its headers («Curso: Excel; Precio: 1500»),
  so a price never ends up without what it is the price of — «hoja
  Precios, filas 2 a 30».
* Text, Markdown and HTML: as text.

Pieces are of about :data:`CHUNK_WORDS` words with :data:`OVERLAP_WORDS`
repeated between neighbours, so an answer cut in two is still found.
Scans and images (OCR) and audio come in a later step (F19, paso 4).
"""

from __future__ import annotations

import csv
import html
import io
import itertools
import re
from dataclasses import dataclass

CHUNK_WORDS = 600
OVERLAP_WORDS = 60
MAX_CHUNKS = 2000
ROWS_MAX = 20_000

PDF = "pdf"
DOCX = "docx"
XLSX = "xlsx"
CSV = "csv"
TEXT = "text"
HTML = "html"
KINDS = {
    ".pdf": PDF,
    ".docx": DOCX,
    ".xlsx": XLSX,
    ".xlsm": XLSX,
    ".csv": CSV,
    ".txt": TEXT,
    ".md": TEXT,
    ".markdown": TEXT,
    ".html": HTML,
    ".htm": HTML,
}


class Unreadable(ValueError):
    """The file can't be read as text; the message is for the panel."""


@dataclass(frozen=True, slots=True)
class Section:
    text: str
    source: str | None = None


@dataclass(frozen=True, slots=True)
class Chunk:
    position: int
    content: str
    source: str | None


def kind_of(filename: str) -> str | None:
    name = filename.lower()
    for ext, kind in KINDS.items():
        if name.endswith(ext):
            return kind
    return None


def sections(data: bytes, filename: str) -> list[Section]:
    kind = kind_of(filename)
    if kind is None:
        raise Unreadable("Ese tipo de archivo todavía no se puede leer.")
    try:
        if kind == PDF:
            out = _pdf(data)
        elif kind == DOCX:
            out = _docx(data)
        elif kind == XLSX:
            out = _xlsx(data)
        elif kind == CSV:
            out = _csv(data)
        elif kind == HTML:
            out = [Section(_html_text(_decode(data)))]
        else:
            out = [Section(_decode(data))]
    except Unreadable:
        raise
    except Exception as exc:
        raise Unreadable("No se pudo abrir el archivo: puede estar dañado o protegido.") from exc
    out = [s for s in out if s.text.strip()]
    if not out:
        if kind == PDF:
            raise Unreadable(
                "El PDF no tiene texto (parece escaneado). Los escaneos se van a poder leer más adelante."
            )
        raise Unreadable("El archivo no tiene texto.")
    return out


def chunks(found: list[Section]) -> list[Chunk]:
    """Pieces of about :data:`CHUNK_WORDS` words; each keeps the source of
    the section it starts in."""
    out: list[Chunk] = []
    words: list[str] = []
    source: str | None = None
    sources: list[str] = []

    def flush() -> None:
        nonlocal words, sources
        if words:
            label = _join_sources(sources) if sources else source
            out.append(Chunk(len(out), " ".join(words), label))
            words = words[-OVERLAP_WORDS:] if len(words) > OVERLAP_WORDS else []
            sources = sources[-1:] if words else []

    for section in found:
        section_words = section.text.split()
        if section.source and (not sources or sources[-1] != section.source):
            sources.append(section.source)
        source = section.source
        for word in section_words:
            words.append(word)
            if len(words) >= CHUNK_WORDS:
                flush()
                if len(out) >= MAX_CHUNKS:
                    return out
    if words and (not out or len(words) > OVERLAP_WORDS):
        out.append(Chunk(len(out), " ".join(words), _join_sources(sources) if sources else source))
    return out


_NUMBERED = re.compile(r"^(.*?\b)(página|fila) (\d+)$")


def _join_sources(found: list[str]) -> str:
    """«página 3» + «página 5» → «páginas 3 a 5»; «hoja A, fila 2» + «hoja
    A, fila 40» → «hoja A, filas 2 a 40»."""
    unique = list(dict.fromkeys(found))
    if len(unique) == 1:
        return unique[0]
    first, last = _NUMBERED.match(unique[0]), _NUMBERED.match(unique[-1])
    if first and last and first.group(1, 2) == last.group(1, 2):
        return f"{first.group(1)}{first.group(2)}s {first.group(3)} a {last.group(3)}"
    return f"{unique[0]} a {unique[-1]}"


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def _pdf(data: bytes) -> list[Section]:
    from pypdf import PdfReader
    from pypdf.errors import FileNotDecryptedError

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise Unreadable("El PDF tiene contraseña.") from exc
    out = []
    try:
        for number, page in enumerate(reader.pages, start=1):
            out.append(Section(page.extract_text() or "", f"página {number}"))
    except FileNotDecryptedError as exc:
        raise Unreadable("El PDF tiene contraseña.") from exc
    return out


def _docx(data: bytes) -> list[Section]:
    from docx import Document

    doc = Document(io.BytesIO(data))
    out: list[Section] = []
    heading: str | None = None
    body = doc.element.body
    paragraphs = {p._p: p for p in doc.paragraphs}
    tables = {t._tbl: t for t in doc.tables}
    for child in body.iterchildren():
        if child in paragraphs:
            paragraph = paragraphs[child]
            text = paragraph.text.strip()
            if not text:
                continue
            style = (paragraph.style.name or "").lower() if paragraph.style is not None else ""
            if style.startswith(("heading", "título", "titulo", "title")):
                heading = text[:120]
            out.append(Section(text, heading))
        elif child in tables:
            for row in _table_rows([[c.text for c in r.cells] for r in tables[child].rows]):
                out.append(Section(row, heading))
    return out


def _xlsx(data: bytes) -> list[Section]:
    from openpyxl import load_workbook

    book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    out: list[Section] = []
    for sheet in book.worksheets:
        rows = []
        for index, row in enumerate(sheet.iter_rows(values_only=True)):
            if index >= ROWS_MAX:
                break
            rows.append(["" if v is None else str(v) for v in row])
        for number, text in _numbered_rows(rows):
            out.append(Section(text, f"hoja {sheet.title}, fila {number}"))
    book.close()
    return _group_rows(out)


def _csv(data: bytes) -> list[Section]:
    text = _decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = list(itertools.islice(csv.reader(io.StringIO(text), dialect), ROWS_MAX))
    return _group_rows([Section(t, f"fila {n}") for n, t in _numbered_rows(rows)])


def _numbered_rows(rows: list[list[str]]) -> list[tuple[int, str]]:
    """``(row number, "Header: value; …")``; the first non-empty row is the
    header."""
    rows = [[c.strip() for c in r] for r in rows]
    start = next((i for i, r in enumerate(rows) if any(r)), None)
    if start is None:
        return []
    header = rows[start]
    out = []
    for i in range(start + 1, len(rows)):
        cells = rows[i]
        if not any(cells):
            continue
        parts = []
        for j, value in enumerate(cells):
            if not value:
                continue
            name = header[j] if j < len(header) and header[j] else ""
            parts.append(f"{name}: {value}" if name else value)
        out.append((i + 1, "; ".join(parts)))
    if not out and any(header):
        out.append((start + 1, "; ".join(c for c in header if c)))
    return out


def _table_rows(rows: list[list[str]]) -> list[str]:
    return [text for _, text in _numbered_rows(rows)]


def _group_rows(rows: list[Section]) -> list[Section]:
    """Rows go to the chunker one by one; it labels each piece «fila 2 a
    40» from the first and last row it holds. Each row ends in a period so
    the model reads them apart."""
    return [Section(r.text.rstrip(".") + ".", r.source) for r in rows]


_TAG = re.compile(r"<[^>]+>")
_SCRIPT = re.compile(r"<(script|style)\b.*?</\1>", re.S | re.I)


def _html_text(text: str) -> str:
    text = _SCRIPT.sub(" ", text)
    text = re.sub(r"<(br|/p|/div|/li|/h\d)\b[^>]*>", "\n", text, flags=re.I)
    return html.unescape(_TAG.sub(" ", text))


__all__ = [
    "CHUNK_WORDS",
    "KINDS",
    "OVERLAP_WORDS",
    "Chunk",
    "Section",
    "Unreadable",
    "chunks",
    "kind_of",
    "sections",
]
