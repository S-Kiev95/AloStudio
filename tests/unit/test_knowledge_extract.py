"""From each kind of file to pieces with their source (F19)."""

from __future__ import annotations

import io

import pytest

from app.domains.knowledge import extract


def _pdf(pages: list[str]) -> bytes:
    """A minimal valid PDF, one line of Helvetica text per page ("" for a
    page with no text, like a scan)."""
    objects: list[bytes] = []
    n_pages = len(pages)
    font_id = 3 + 2 * n_pages
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(n_pages))
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    for i, text in enumerate(pages):
        content_id = 4 + 2 * i
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>"
            ).encode()
        )
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode() if text else b""
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % number + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    return out.getvalue()


def test_a_pdf_is_read_page_by_page():
    found = extract.sections(_pdf(["Inscripciones abiertas", "Cuota mensual 3200"]), "reglamento.pdf")
    assert [(s.text.strip(), s.source) for s in found] == [
        ("Inscripciones abiertas", "página 1"),
        ("Cuota mensual 3200", "página 2"),
    ]
    pieces = extract.chunks(found)
    assert len(pieces) == 1
    assert pieces[0].source == "páginas 1 a 2"
    assert "Cuota mensual 3200" in pieces[0].content


def _picture_pdf(*labels: str) -> bytes:
    """A PDF whose pages are only pictures, like a scan: one letter-size
    page per label (the labels only name them for the reader)."""
    from PIL import Image

    pages = [Image.new("RGB", (850, 1100), "white") for _ in labels]
    out = io.BytesIO()
    pages[0].save(out, "PDF", resolution=100, save_all=True, append_images=pages[1:])
    return out.getvalue()


def _join_pdfs(*pdfs: bytes) -> bytes:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for data in pdfs:
        for page in PdfReader(io.BytesIO(data)).pages:
            writer.add_page(page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@pytest.fixture
def fake_ocr(monkeypatch) -> list[tuple[int, int]]:
    """Tesseract «installed»: each picture reads as «texto de la imagen
    NxM», NxM being the size it was given. Returns those sizes."""
    seen: list[tuple[int, int]] = []

    def _ocr(image) -> str:
        seen.append(image.size)
        return f"texto de la imagen {image.size[0]}x{image.size[1]}"

    monkeypatch.setattr(extract, "ocr_ready", lambda: True)
    monkeypatch.setattr(extract, "_ocr", _ocr)
    return seen


def test_a_pdf_without_text_or_pictures_says_so():
    with pytest.raises(extract.Unreadable, match="no tiene texto"):
        extract.sections(_pdf(["", ""]), "vacio.pdf")


def test_a_pdf_with_scanned_pages_goes_to_the_media_worker():
    with pytest.raises(extract.NeedsMedia):
        extract.sections(_picture_pdf("escaneo"), "escaneo.pdf")
    # One scanned page among text pages is enough: OCR reads that one.
    with pytest.raises(extract.NeedsMedia):
        extract.sections(_join_pdfs(_pdf(["Cuota mensual 3200"]), _picture_pdf("anexo")), "contrato.pdf")
    # Images, recordings and videos are always the media worker's.
    for name in ("foto.jpg", "captura.PNG", "clase.mp3", "nota.ogg", "video.mp4", "escaneo.tiff"):
        with pytest.raises(extract.NeedsMedia):
            extract.sections(b"...", name)


def test_the_media_worker_reads_scanned_pages_with_ocr(fake_ocr):
    data = _join_pdfs(_pdf(["Cuota mensual 3200"]), _picture_pdf("anexo"))
    found, note = extract.read_pdf(data)
    assert note is None
    assert [s.source for s in found] == ["página 1", "página 2"]
    assert found[0].text.strip() == "Cuota mensual 3200"
    assert found[1].text.startswith("texto de la imagen")
    # Rendered at 300 dpi: a letter page is 2550 x 3300 pixels (pdfium
    # rounds the height up).
    [(width, height)] = fake_ocr
    assert width == 2550 and abs(height - 3300) <= 1


def test_without_ocr_the_text_pages_are_kept_and_the_panel_is_told(monkeypatch):
    monkeypatch.setattr(extract, "ocr_ready", lambda: False)
    found, note = extract.read_pdf(_join_pdfs(_pdf(["Cuota mensual 3200"]), _picture_pdf("anexo")))
    assert [s.source for s in found] == ["página 1"]
    assert note is not None and "página 2" in note and "Tesseract" in note

    _, note = extract.read_pdf(
        _join_pdfs(_pdf(["Cuota mensual 3200"]), _picture_pdf("anexo", "firma"))
    )
    assert note is not None and note.startswith("2 páginas son imágenes")

    with pytest.raises(extract.Unreadable, match="Tesseract"):
        extract.read_pdf(_picture_pdf("todo escaneado"))


def test_a_page_tesseract_cannot_read_is_left_out_and_said(fake_ocr, monkeypatch):
    import subprocess

    calls = []

    def _flaky(image) -> str:
        calls.append(1)
        if len(calls) == 1:
            raise subprocess.TimeoutExpired("tesseract", 180)
        return "segunda hoja"

    monkeypatch.setattr(extract, "_ocr", _flaky)
    found, note = extract.read_pdf(_picture_pdf("primera", "segunda"))
    assert [(s.source, s.text) for s in found] == [("página 2", "segunda hoja")]
    assert note == "La página 1 no se pudo leer."


def test_images_are_read_with_ocr(fake_ocr, monkeypatch):
    from PIL import Image

    photo = io.BytesIO()
    Image.new("RGB", (640, 480), "white").save(photo, "JPEG")
    found = extract.read_image(photo.getvalue())
    assert [(s.source, s.text) for s in found] == [(None, "texto de la imagen 640x480")]

    # A TIFF with several pages: page by page.
    pages = [Image.new("L", (300, 200), 255), Image.new("L", (300, 200), 255)]
    tiff = io.BytesIO()
    pages[0].save(tiff, "TIFF", save_all=True, append_images=pages[1:])
    assert [s.source for s in extract.read_image(tiff.getvalue())] == ["página 1", "página 2"]

    with pytest.raises(extract.Unreadable, match="dañada"):
        extract.read_image(b"no es una imagen")
    monkeypatch.setattr(extract, "_ocr", lambda image: "  \n")
    with pytest.raises(extract.Unreadable, match="no tiene texto"):
        extract.read_image(photo.getvalue())
    monkeypatch.setattr(extract, "ocr_ready", lambda: False)
    with pytest.raises(extract.Unreadable, match="Tesseract"):
        extract.read_image(photo.getvalue())


def test_ocr_gets_a_clean_picture(monkeypatch):
    """What Tesseract is given: grey, on white paper where the picture was
    see-through, and scaled up when small (small text reads badly)."""
    from PIL import Image

    given = []

    def _tesseract(png: bytes) -> str:
        given.append(Image.open(io.BytesIO(png)))
        return "Lista de precios"

    monkeypatch.setattr(extract, "_tesseract", _tesseract)
    screenshot = Image.new("RGBA", (500, 250), (0, 0, 0, 0))  # all see-through
    assert extract._ocr(screenshot) == "Lista de precios"
    picture = given[0]
    assert picture.mode == "L"
    assert picture.size == (1500, 750)  # x3 at most
    assert picture.getpixel((10, 10)) == 255  # white paper, not black

    extract._ocr(Image.new("RGB", (4000, 3000), "white"))
    assert given[1].size == (4000, 3000)  # big enough: as it is


def test_powerpoint_is_read_slide_by_slide():
    from pptx import Presentation
    from pptx.util import Inches

    deck = Presentation()
    first = deck.slides.add_slide(deck.slide_layouts[1])
    first.shapes.title.text = "Cursos 2027"
    first.placeholders[1].text = "Inscripciones abiertas hasta marzo"
    first.notes_slide.notes_text_frame.text = "Recordar el descuento por pago anual"
    second = deck.slides.add_slide(deck.slide_layouts[5])
    second.shapes.title.text = "Precios"
    table = second.shapes.add_table(3, 2, Inches(1), Inches(2), Inches(6), Inches(2)).table
    for r, (course, price) in enumerate([("Curso", "Precio"), ("Excel", "1500"), ("Python", "2500")]):
        table.cell(r, 0).text, table.cell(r, 1).text = course, price
    buffer = io.BytesIO()
    deck.save(buffer)

    found = extract.sections(buffer.getvalue(), "cursos.pptx")
    assert [s.source for s in found] == ["diapositiva 1", "diapositiva 2"]
    assert "Inscripciones abiertas hasta marzo" in found[0].text
    assert "Notas: Recordar el descuento por pago anual" in found[0].text
    assert "Curso: Excel; Precio: 1500" in found[1].text
    assert extract.chunks(found)[0].source == "diapositivas 1 a 2"


def test_what_is_heard_goes_minute_by_minute():
    heard = [(3.2, " Bienvenidos a la clase. "), (45.0, "Hoy vemos tablas dinámicas."), (61.5, " "), (130.0, "Fin.")]
    found = extract.timed_sections(heard)
    assert [(s.source, s.text) for s in found] == [
        ("minuto 0", "Bienvenidos a la clase. Hoy vemos tablas dinámicas."),
        ("minuto 2", "Fin."),
    ]
    assert extract.chunks(found)[0].source == "minutos 0 a 2"
    assert extract.timed_sections([]) == []


def test_a_broken_file_says_so():
    with pytest.raises(extract.Unreadable, match="dañado"):
        extract.sections(b"esto no es un pdf", "roto.pdf")
    with pytest.raises(extract.Unreadable, match="todavía no se puede leer"):
        extract.sections(b"MZ...", "programa.exe")


def test_word_keeps_headings_and_tables():
    from docx import Document

    doc = Document()
    doc.add_heading("Aranceles", level=1)
    doc.add_paragraph("Los precios incluyen materiales.")
    table = doc.add_table(rows=3, cols=2)
    for row, (course, price) in zip(
        table.rows, [("Curso", "Precio"), ("Excel", "1500"), ("Python", "2500")], strict=True
    ):
        row.cells[0].text, row.cells[1].text = course, price
    buffer = io.BytesIO()
    doc.save(buffer)

    found = extract.sections(buffer.getvalue(), "aranceles.docx")
    texts = [s.text for s in found]
    assert "Los precios incluyen materiales." in texts
    # Each row with its headers: a price never loses what it is the price of.
    assert "Curso: Excel; Precio: 1500" in texts
    assert {s.source for s in found} == {"Aranceles"}


def test_a_spreadsheet_row_keeps_its_headers_and_place():
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = "Precios"
    sheet.append(["Curso", "Precio", "Turno"])
    sheet.append(["Excel", 1500, "Mañana"])
    sheet.append([None, None, None])
    sheet.append(["Python", 2500, None])
    buffer = io.BytesIO()
    book.save(buffer)

    found = extract.sections(buffer.getvalue(), "precios.xlsx")
    assert [(s.text, s.source) for s in found] == [
        ("Curso: Excel; Precio: 1500; Turno: Mañana.", "hoja Precios, fila 2"),
        ("Curso: Python; Precio: 2500.", "hoja Precios, fila 4"),
    ]
    assert extract.chunks(found)[0].source == "hoja Precios, filas 2 a 4"


def test_csv_text_and_html():
    csv_found = extract.sections("Curso;Precio\nExcel;1500\n".encode("cp1252"), "lista.csv")
    assert [(s.text, s.source) for s in csv_found] == [("Curso: Excel; Precio: 1500.", "fila 2")]

    text = extract.sections("Horario: de 8 a 20 horas, sábados hasta las 13.".encode("cp1252"), "horario.txt")
    assert text[0].text.startswith("Horario: de 8 a 20 horas, sábados")

    html = extract.sections(
        b"<html><style>p{color:red}</style><script>alert(1)</script><p>Hola &amp; bienvenidos</p></html>",
        "pagina.html",
    )
    assert " ".join(html[0].text.split()) == "Hola & bienvenidos"


def test_long_texts_are_cut_with_overlap():
    words = [f"palabra{i}" for i in range(1500)]
    pieces = extract.chunks([extract.Section(" ".join(words), "página 1")])
    assert len(pieces) == 3
    assert [p.position for p in pieces] == [0, 1, 2]
    first, second = pieces[0].content.split(), pieces[1].content.split()
    assert len(first) == extract.CHUNK_WORDS
    # The end of one piece starts the next one.
    assert second[: extract.OVERLAP_WORDS] == first[-extract.OVERLAP_WORDS :]
    assert pieces[-1].content.split()[-1] == "palabra1499"
    assert all(p.source == "página 1" for p in pieces)
