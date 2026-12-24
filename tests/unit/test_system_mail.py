"""The designed version of the system mails (:func:`app.core.mail.action_mail`)."""

from __future__ import annotations

from html import unescape

import pytest

from app.core.i18n import LOCALES, t
from app.core.mail import action_mail

LINK = "https://alostudio.test/confirm?confirmation_token=a-b_c"


@pytest.mark.parametrize("locale", LOCALES)
@pytest.mark.parametrize("kind", ["confirm", "reset", "invite", "notif"])
def test_the_button_takes_the_place_of_the_link(locale, kind):
    words = {"inviter": "Ana", "account": "Rosa", "lead": "Un aviso", "link": LINK}
    mail = action_mail(
        locale,
        to="a@example.com",
        subject="Hola",
        name="Ana",
        body=t(locale, f"{kind}.body", **words),
        link=LINK,
        action=t(locale, f"{kind}.action"),
    )
    plain, html = (part.get_content() for part in mail.iter_parts())
    assert f"    {LINK}\n" in plain and "<" not in plain
    assert html.count(f'href="{LINK}"') == 2  # The button, and the address to copy.
    assert t(locale, f"{kind}.action") in unescape(html) and t(locale, "mail.copy_link") in unescape(html)
    assert "/brand/alostudio-icon-192.png" in html


def test_a_name_with_html_is_shown_not_run():
    mail = action_mail(
        "es", to="a@example.com", subject="<b>x</b>", name="<script>", body=f"<i>\n\n{LINK}", link=LINK, action="Ir"
    )
    html = mail.get_body(("html",)).get_content()
    assert "<script" not in html and "<b>" not in html and "<i>" not in html


def test_an_email_on_the_night_blue_is_white():
    """Gmail would make it a link of its own blue."""
    mail = action_mail(
        "es",
        to="a@example.com",
        subject="Hola",
        name="ana.p+x@example.com.uy",
        body=f"Un aviso\n\n{LINK}",
        link=LINK,
        action="Ir",
    )
    plain, html = (part.get_content() for part in mail.iter_parts())
    assert "ana.p+x@example.com.uy" in plain and "mailto" not in plain
    assert (
        '<a href="mailto:ana.p+x@example.com.uy" style="color:#ffffff;font-weight:700;text-decoration:none;">'
        "ana.p+x@example.com.uy</a>,"
    ) in html
