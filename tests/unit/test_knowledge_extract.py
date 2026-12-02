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


def test_a_scanned_pdf_says_why():
    with pytest.raises(extract.Unreadable, match="escaneado"):
        extract.sections(_pdf(["", ""]), "escaneo.pdf")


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
