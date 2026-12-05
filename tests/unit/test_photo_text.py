"""The text in chat images (F8): only what Tesseract is sure of, and only
when it is words."""

from __future__ import annotations

import io
import shutil

import pytest

from app.domains.knowledge import extract

HEADER = (
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\t"
    "left\ttop\twidth\theight\tconf\ttext"
)


def _tsv(*words: tuple[int, int, float, str]) -> str:
    """Tesseract's TSV for ``(block, line, confidence, word)``; the rows of
    a block or line without a word come with ``-1``, as Tesseract writes."""
    rows = [HEADER, "1\t1\t0\t0\t0\t0\t0\t0\t800\t600\t-1\t"]
    for n, (block, line, conf, word) in enumerate(words, start=1):
        rows.append(f"5\t1\t{block}\t1\t{line}\t{n}\t0\t0\t10\t10\t{conf}\t{word}")
    return "\n".join(rows) + "\n"


def test_a_receipt_keeps_its_lines_and_numbers():
    tsv = _tsv(
        (1, 1, 96.1, "Transferencia"),
        (1, 1, 95.0, "realizada"),
        (1, 2, 91.3, "Monto"),
        (1, 2, 88.0, "$"),
        (1, 2, 93.5, "1500"),
        (2, 1, 90.2, "Banco"),
        (2, 1, 32.0, "~=|"),
    )
    assert extract.confident_text(tsv) == "Transferencia realizada\nMonto $ 1500\nBanco"


def test_a_photo_without_text_reads_as_nothing():
    # Shadows and fabric read as letters, all of them unsure.
    assert extract.confident_text(_tsv((1, 1, 31.0, "ee"), (1, 1, 12.5, "Wl"), (1, 2, 44.0, "mmm"))) == ""
    # Sure, but no words: a price tag, a stray digit.
    assert extract.confident_text(_tsv((1, 1, 90.0, "1500"), (1, 1, 85.0, "$"), (1, 1, 91.0, "ok"))) == ""
    # Two words is not enough: a sign in the back of a photo.
    assert extract.confident_text(_tsv((1, 1, 90.0, "Farmacia"), (1, 1, 85.0, "Central"))) == ""
    assert extract.confident_text("") == ""


def test_three_words_are_enough_and_punctuation_does_not_count_against():
    tsv = _tsv((1, 1, 90.0, "¿Cuánto"), (1, 1, 85.0, "sale"), (1, 1, 91.0, "esto?"))
    assert extract.confident_text(tsv) == "¿Cuánto sale esto?"


def test_without_tesseract_or_with_a_broken_file_it_is_unreadable(monkeypatch):
    monkeypatch.setattr(extract, "ocr_ready", lambda: False)
    with pytest.raises(extract.Unreadable, match="Tesseract"):
        extract.photo_text(b"...")
    monkeypatch.setattr(extract, "ocr_ready", lambda: True)
    with pytest.raises(extract.Unreadable, match="dañada"):
        extract.photo_text(b"not an image")


def test_a_screenshot_goes_to_tesseract_as_words(monkeypatch):
    """A transparent screenshot: white paper behind, scaled up for small
    print, and asked for the TSV."""
    from PIL import Image

    seen: list[tuple[int, int]] = []

    def _tesseract(png: bytes, *, words: bool = False) -> str:
        assert words is True
        picture = Image.open(io.BytesIO(png))
        seen.append(picture.size)
        assert picture.mode == "L" and picture.getpixel((0, 0)) == 255
        return _tsv((1, 1, 90.0, "Hola"), (1, 1, 92.0, "buenas"), (1, 1, 88.0, "tardes"))

    monkeypatch.setattr(extract, "ocr_ready", lambda: True)
    monkeypatch.setattr(extract, "_tesseract", _tesseract)
    png = io.BytesIO()
    Image.new("RGBA", (400, 300), (0, 0, 0, 0)).save(png, "PNG")

    assert extract.photo_text(png.getvalue()) == "Hola buenas tardes"
    assert seen == [(1200, 900)]


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")
def test_tesseract_itself_reads_a_drawn_line():
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 48)
    except OSError:
        pytest.skip("no TrueType font to draw with")
    picture = Image.new("RGB", (1400, 200), "white")
    ImageDraw.Draw(picture).text((40, 60), "Transferencia realizada con exito", fill="black", font=font)
    png = io.BytesIO()
    picture.save(png, "PNG")
    assert "Transferencia" in extract.photo_text(png.getvalue())
