"""What a model reads of a piece that is longer than it can take (F19)."""

from __future__ import annotations

from app.domains.knowledge.service import FOR_MODEL_CHARS, part_for_model

COURSES = [
    f"Curso: {name}; Duración: 8 meses; Carga horaria: 96 horas; Costo: {n} cuotas de {7000 + n}; "
    f"Detalle: {'contenidos del curso y salida laboral ' * 8}."
    for n, name in enumerate(
        ("Contabilidad", "Diseño Gráfico", "Marketing", "Liquidación de Sueldos", "Operador Windows"), 1
    )
]
PIECE = " ".join(COURSES)


def test_a_short_piece_is_read_whole():
    assert part_for_model("Cuota mensual 3200", "¿cuánto sale?") == "Cuota mensual 3200"


def test_the_model_reads_the_row_it_was_found_for():
    assert len(PIECE) > FOR_MODEL_CHARS
    text = part_for_model(PIECE, "¿cuánto sale el curso de operador windows?")
    assert "Curso: Operador Windows" in text and "5 cuotas de 7005" in text
    assert text.startswith("… ") and not text.endswith("…")
    assert len(text) <= FOR_MODEL_CHARS + 4


def test_accents_case_and_endings_do_not_matter():
    text = part_for_model(PIECE, "LIQUIDACION DE SUELDO")
    assert "Liquidación de Sueldos" in text and "4 cuotas de 7004" in text


def test_a_piece_found_by_its_meaning_is_read_from_the_start():
    text = part_for_model(PIECE, "¿qué puedo estudiar?")
    assert text.startswith("Curso: Contabilidad") and text.endswith(" …")


def test_strange_characters_do_not_move_the_cut():
    text = part_for_model("İ" * 900 + " " + "ß " * 600 + "precio 1500", "precio")
    assert text.endswith("precio 1500")
