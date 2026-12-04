"""From a file to searchable pieces, keeping where each piece comes from.

* PDF: one section per page — «página 3». A page that is only a picture
  (a scan) is read with OCR.
* Word: paragraphs and tables in order; headings start a new piece.
* PowerPoint: one section per slide, with its notes — «diapositiva 4».
* Excel and CSV: each row with its headers («Curso: Excel; Precio: 1500»),
  so a price never ends up without what it is the price of — «hoja
  Precios, filas 2 a 30».
* Text, Markdown and HTML: as text.
* Images (photos, screenshots, scans): OCR with Tesseract, on the server.
* Audio and video: what is said, minute by minute — «minuto 12».

Text is read by the main worker (:func:`sections`). Images, scans, audio
and video are read by the media worker (:mod:`app.workers.transcription`,
low priority, one file at a time): :func:`read_image`, :func:`read_pdf` and
:func:`timed_sections` over what Whisper heard. The same worker reads the
text in chat images for the conversation search (F8): :func:`photo_text`.

Pieces are of about :data:`CHUNK_WORDS` words with :data:`OVERLAP_WORDS`
repeated between neighbours, so an answer cut in two is still found.
"""

from __future__ import annotations

import csv
import html
import io
import itertools
import re
import shutil
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

CHUNK_WORDS = 600
OVERLAP_WORDS = 60
MAX_CHUNKS = 2000
ROWS_MAX = 20_000

PDF = "pdf"
DOCX = "docx"
PPTX = "pptx"
XLSX = "xlsx"
CSV = "csv"
TEXT = "text"
HTML = "html"
IMAGE = "image"
AUDIO = "audio"
VIDEO = "video"
KINDS = {
    ".pdf": PDF,
    ".docx": DOCX,
    ".pptx": PPTX,
    ".xlsx": XLSX,
    ".xlsm": XLSX,
    ".csv": CSV,
    ".txt": TEXT,
    ".md": TEXT,
    ".markdown": TEXT,
    ".html": HTML,
    ".htm": HTML,
    ".png": IMAGE,
    ".jpg": IMAGE,
    ".jpeg": IMAGE,
    ".webp": IMAGE,
    ".tif": IMAGE,
    ".tiff": IMAGE,
    ".bmp": IMAGE,
    ".mp3": AUDIO,
    ".m4a": AUDIO,
    ".wav": AUDIO,
    ".ogg": AUDIO,
    ".oga": AUDIO,
    ".opus": AUDIO,
    ".aac": AUDIO,
    ".flac": AUDIO,
    ".mp4": VIDEO,
    ".mov": VIDEO,
    ".m4v": VIDEO,
    ".webm": VIDEO,
    ".mkv": VIDEO,
    ".avi": VIDEO,
}
# Read by the media worker: OCR, or Whisper for what is heard.
MEDIA_KINDS = frozenset({IMAGE, AUDIO, VIDEO})
HEARD_KINDS = frozenset({AUDIO, VIDEO})


class Unreadable(ValueError):
    """The file can't be read as text; the message is for the panel."""


class NeedsMedia(Exception):
    """The file is for the media worker: an image, a recording, or a PDF
    with pages that are pictures."""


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
    """The text of a document, for the main worker. Raises
    :class:`NeedsMedia` for what the media worker reads."""
    kind = kind_of(filename)
    if kind is None:
        raise Unreadable("Ese tipo de archivo todavía no se puede leer.")
    if kind in MEDIA_KINDS:
        raise NeedsMedia(kind)
    try:
        if kind == PDF:
            out = _pdf(data)
        elif kind == DOCX:
            out = _docx(data)
        elif kind == PPTX:
            out = _pptx(data)
        elif kind == XLSX:
            out = _xlsx(data)
        elif kind == CSV:
            out = _csv(data)
        elif kind == HTML:
            out = [Section(_html_text(_decode(data)))]
        else:
            out = [Section(_decode(data))]
    except (Unreadable, NeedsMedia):
        raise
    except Exception as exc:
        raise Unreadable("No se pudo abrir el archivo: puede estar dañado o protegido.") from exc
    out = [s for s in out if s.text.strip()]
    if not out:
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


_NUMBERED = re.compile(r"^(.*?\b)(página|fila|diapositiva|minuto) (\d+)$")


def _join_sources(found: list[str]) -> str:
    """«página 3» + «página 5» → «páginas 3 a 5»; «hoja A, fila 2» + «hoja
    A, fila 40» → «hoja A, filas 2 a 40»; the same for slides and
    minutes."""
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


# A page with fewer characters than this and an image is a scan.
SCAN_MAX_CHARS = 3


def _pdf(data: bytes) -> list[Section]:
    pages = _pdf_pages(data)
    if any(scanned for _, _, scanned in pages):
        raise NeedsMedia(PDF)
    return [Section(text, f"página {number}") for number, text, _ in pages]


def _pdf_pages(data: bytes) -> list[tuple[int, str, bool]]:
    """``(number, text, is a scan)`` for each page."""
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
            text = page.extract_text() or ""
            out.append((number, text, _is_scan(page, text)))
    except FileNotDecryptedError as exc:
        raise Unreadable("El PDF tiene contraseña.") from exc
    return out


def _is_scan(page: Any, text: str) -> bool:
    if len("".join(text.split())) >= SCAN_MAX_CHARS:
        return False
    try:
        return len(page.images) > 0
    except Exception:  # noqa: BLE001 - when in doubt, OCR finds out
        return True


def _pptx(data: bytes) -> list[Section]:
    from pptx import Presentation

    out = []
    for number, slide in enumerate(Presentation(io.BytesIO(data)).slides, start=1):
        parts = []
        for shape in _shapes(slide.shapes):
            if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
                parts.append(shape.text_frame.text)
            if getattr(shape, "has_table", False) and shape.has_table:
                parts.extend(_table_rows([[c.text for c in row.cells] for row in shape.table.rows]))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                parts.append(f"Notas: {notes}")
        out.append(Section("\n".join(p for p in parts if p.strip()), f"diapositiva {number}"))
    return out


def _shapes(shapes: Any) -> Iterable[Any]:
    """Every shape of a slide, the ones inside groups too."""
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _shapes(shape.shapes)
        else:
            yield shape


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


# ---------------------------------------------------------------------------
# The media worker: OCR (Tesseract, on the server) and what Whisper heard
# ---------------------------------------------------------------------------
OCR_DPI = 300
# Pages and pictures are scaled so their longest side has at least this
# many pixels (small text reads badly), and at most this many (a poster at
# 300 dpi would take gigabytes).
OCR_MIN_SIDE = 2000
OCR_MAX_SIDE = 5000
OCR_MAX_PAGES = 300
OCR_TIMEOUT_SECONDS = 180
NO_OCR = "Este servidor todavía no lee texto en imágenes: falta instalar el OCR (Tesseract)."

_ocr_langs: str | None = None


def ocr_ready() -> bool:
    return shutil.which("tesseract") is not None


def _langs() -> str:
    """Spanish and English when installed (``tesseract-ocr-spa``)."""
    global _ocr_langs
    if _ocr_langs is None:
        listed = subprocess.run(
            ["tesseract", "--list-langs"], capture_output=True, text=True, timeout=30, check=False
        )
        have = set(listed.stdout.split())
        _ocr_langs = "+".join(lang for lang in ("spa", "eng") if lang in have) or "eng"
    return _ocr_langs


def _ocr(image: Any) -> str:
    """One picture or page to text."""
    return _tesseract(_ocr_png(image))


def _ocr_png(image: Any) -> bytes:
    """A picture or page as Tesseract reads it best: upright, grey, on
    white, and big enough for small print."""
    from PIL import Image, ImageOps

    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA", "P"):
        # Transparent screenshots: what is see-through is white paper.
        rgba = image.convert("RGBA")
        paper = Image.new("RGB", rgba.size, "white")
        paper.paste(rgba, mask=rgba.getchannel("A"))
        image = paper
    image = image.convert("L")
    side = max(image.size)
    if side < OCR_MIN_SIDE:
        factor = min(3.0, OCR_MIN_SIDE / side)
        image = image.resize(
            (round(image.width * factor), round(image.height * factor)), Image.Resampling.LANCZOS
        )
    png = io.BytesIO()
    image.save(png, "PNG")
    return png.getvalue()


def _tesseract(png: bytes, *, words: bool = False) -> str:
    """The text Tesseract reads in a PNG; with ``words``, its TSV: one row
    per word, with its line and how sure it is. Runs as a process of the
    media worker, so it keeps the worker's low priority."""
    done = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", _langs(), *(["tsv"] if words else [])],
        input=png,
        capture_output=True,
        timeout=OCR_TIMEOUT_SECONDS,
        check=True,
    )
    return done.stdout.decode("utf-8", errors="replace")


# Chat images (F8). Unlike a document uploaded to be read, most have no text
# at all — photos, stickers — and Tesseract reads shadows and fabric as
# letters. Measured on staging's chat images (2026-12-04): what it is sure of
# (60 or more) is real text, and photos without text give at most one or two
# such words. So only sure words are kept, and only when a few are words.
PHOTO_MIN_CONFIDENCE = 60
PHOTO_MIN_WORDS = 3
_LETTERS = re.compile(r"[^\W\d_]{3,}")
_EDGES = ".,:;!?¡¿()[]\"'«»"


def photo_text(data: bytes) -> str:
    """The text in a chat image (a screenshot, a receipt, a flyer), line by
    line, or ``""`` when it has none worth searching. Only the first frame
    of an animated one."""
    from PIL import Image, UnidentifiedImageError

    if not ocr_ready():
        raise Unreadable(NO_OCR)
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise Unreadable("No se pudo abrir la imagen: puede estar dañada.") from exc
    try:
        return confident_text(_tesseract(_ocr_png(image), words=True))
    except (subprocess.SubprocessError, OSError) as exc:
        raise Unreadable("No se pudo leer el texto de la imagen.") from exc


def confident_text(tsv: str) -> str:
    """The words of Tesseract's TSV it is sure of, in their lines; ``""``
    unless at least :data:`PHOTO_MIN_WORDS` of them are words of three
    letters or more (not "|", "ee", "1")."""
    lines: dict[tuple[str, ...], list[str]] = {}
    for row in tsv.splitlines()[1:]:
        cols = row.split("\t")
        if len(cols) != 12 or not cols[11].strip():
            continue
        try:
            sure = float(cols[10]) >= PHOTO_MIN_CONFIDENCE
        except ValueError:
            continue
        if sure:
            # page, block, paragraph, line: the TSV comes in reading order.
            lines.setdefault(tuple(cols[1:5]), []).append(cols[11].strip())
    real = sum(
        1 for line in lines.values() for word in line if _LETTERS.fullmatch(word.strip(_EDGES))
    )
    if real < PHOTO_MIN_WORDS:
        return ""
    return "\n".join(" ".join(line) for line in lines.values())


def read_image(data: bytes) -> list[Section]:
    """A photo, screenshot or scan; a TIFF with several pages, page by
    page."""
    from PIL import Image, ImageSequence, UnidentifiedImageError

    if not ocr_ready():
        raise Unreadable(NO_OCR)
    try:
        image = Image.open(io.BytesIO(data))
        frames = [f.copy() for f in itertools.islice(ImageSequence.Iterator(image), OCR_MAX_PAGES)]
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise Unreadable("No se pudo abrir la imagen: puede estar dañada.") from exc
    several = len(frames) > 1
    try:
        out = [
            Section(_ocr(frame), f"página {number}" if several else None)
            for number, frame in enumerate(frames, start=1)
        ]
    except (subprocess.SubprocessError, OSError) as exc:
        raise Unreadable("No se pudo leer el texto de la imagen.") from exc
    out = [s for s in out if s.text.strip()]
    if not out:
        raise Unreadable("La imagen no tiene texto que se pueda leer.")
    return out


def read_pdf(data: bytes) -> tuple[list[Section], str | None]:
    """A PDF with pages that are pictures: the text of the pages that have
    it and OCR for the others. Returns the sections and, when some pages
    were left out, why — for the panel."""
    try:
        pages = _pdf_pages(data)
    except Unreadable:
        raise
    except Exception as exc:
        raise Unreadable("No se pudo abrir el archivo: puede estar dañado o protegido.") from exc
    scans = [number for number, _, scanned in pages if scanned]
    seen: dict[int, str] = {}
    notes = []
    if scans and not ocr_ready():
        notes.append(_left_out(scans, "es una imagen y no se leyó", "son imágenes y no se leyeron"))
        notes.append("Falta instalar el OCR (Tesseract) en el servidor.")
    elif scans:
        seen, failed = _ocr_pages(data, scans[:OCR_MAX_PAGES])
        if failed:
            notes.append(_left_out(failed, "no se pudo leer", "no se pudieron leer"))
        if len(scans) > OCR_MAX_PAGES:
            notes.append(f"Se leyeron las primeras {OCR_MAX_PAGES} páginas escaneadas; las demás no.")
    out = [Section(seen.get(number, text), f"página {number}") for number, text, _ in pages]
    out = [s for s in out if s.text.strip()]
    if not out:
        raise Unreadable(NO_OCR if scans and not ocr_ready() else "El PDF no tiene texto.")
    return out, " ".join(notes) or None


def _left_out(numbers: list[int], one: str, many: str) -> str:
    if len(numbers) == 1:
        return f"La página {numbers[0]} {one}."
    return f"{len(numbers)} páginas {many}."


def _ocr_pages(data: bytes, numbers: list[int]) -> tuple[dict[int, str], list[int]]:
    """The text of these pages (``{number: text}``) and the ones Tesseract
    could not read."""
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise Unreadable("No se pudo abrir el archivo: puede estar dañado o protegido.") from exc
    seen: dict[int, str] = {}
    failed: list[int] = []
    try:
        for number in numbers:
            page = pdf[number - 1]
            try:
                width, height = page.get_size()
                scale = min(OCR_DPI / 72, OCR_MAX_SIDE / max(width, height, 1))
                image = page.render(scale=scale).to_pil()
            finally:
                page.close()
            try:
                seen[number] = _ocr(image)
            except (subprocess.SubprocessError, OSError):
                failed.append(number)
    finally:
        pdf.close()
    return seen, failed


def timed_sections(heard: Iterable[tuple[float, str]]) -> list[Section]:
    """What Whisper heard, ``(start second, text)``, minute by minute —
    «minuto 12», as a recording's player counts."""
    by_minute: dict[int, list[str]] = {}
    for start, text in heard:
        if text.strip():
            by_minute.setdefault(int(start // 60), []).append(text.strip())
    return [Section(" ".join(parts), f"minuto {m}") for m, parts in sorted(by_minute.items())]


__all__ = [
    "CHUNK_WORDS",
    "HEARD_KINDS",
    "KINDS",
    "MEDIA_KINDS",
    "NO_OCR",
    "OVERLAP_WORDS",
    "Chunk",
    "NeedsMedia",
    "Section",
    "Unreadable",
    "chunks",
    "confident_text",
    "kind_of",
    "ocr_ready",
    "photo_text",
    "read_image",
    "read_pdf",
    "sections",
    "timed_sections",
]
