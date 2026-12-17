"""Contact tokens in campaign messages and template variables."""

from app.domains.campaigns.builder import _fill, _fill_params, _names
from app.domains.contacts.models import Contact


def _contact(name="Juan Pérez", phone="+59899123456", email="juan@example.com", **more):
    return Contact(name=name, phone_number=phone, email=email, **more)


def test_tokens_take_the_contact_data():
    names = _names(_contact())
    assert _fill("Hola {primer_nombre} ({nombre})", names) == "Hola Juan (Juan Pérez)"
    assert _fill("{telefono} / {email}", names) == "+59899123456 / juan@example.com"


def test_fallback_when_the_contact_has_no_such_data():
    names = _names(_contact(name="", email=None))
    assert _fill("Hola {primer_nombre|estudiante}", names) == "Hola estudiante"
    assert _fill("{email|sin correo}", names) == "sin correo"
    # With data, the fallback is ignored.
    assert _fill("Hola {primer_nombre|estudiante}", _names(_contact())) == "Hola Juan"


def test_the_name_the_website_chat_made_up_is_not_a_name():
    made_up = "Visitante 4F2A"
    visitor = _contact(name=made_up, additional_attributes={"placeholder_name": made_up})
    assert _fill("Hola {primer_nombre|estudiante}", _names(visitor)) == "Hola estudiante"


def test_unknown_or_double_braces_stay_as_text():
    names = _names(_contact())
    assert _fill("{{Numero}} y {otro}", names) == "{{Numero}} y {otro}"


def test_template_params_are_filled_per_contact():
    params = {
        "name": "promo",
        "language": "es",
        "processed_params": {"body": {"1": "{primer_nombre|amigo}", "2": "viernes 20"}},
    }
    out = _fill_params(params, _names(_contact(name="Ana Gómez")))
    assert out["processed_params"]["body"] == {"1": "Ana", "2": "viernes 20"}
    # The campaign's own params are not modified.
    assert params["processed_params"]["body"]["1"] == "{primer_nombre|amigo}"


def test_inbox_text_shows_the_values_sent():
    from app.domains.campaigns.builder import _shown

    params = {"processed_params": {"body": {"1": "Ana", "2": "viernes"}}}
    text = "Hola {{1}}, te esperamos el {{ 2 }}. Código {{3}}."
    assert _shown(text, params) == "Hola Ana, te esperamos el viernes. Código {{3}}."
    assert _shown(text, None) == text
    assert _shown(None, params) is None

