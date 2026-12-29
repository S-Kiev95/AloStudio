"""Outgoing system mail (password resets, confirmations, invitations) through
the installation's SMTP server (``settings.smtp_*``, editable in Ajustes →
Instalación).

Delivery never raises: a mail server that is down or misconfigured is
logged, and the request that asked for the mail carries on.
"""

from __future__ import annotations

import asyncio
import logging
import re
from email.message import EmailMessage
from html import escape

import aiosmtplib

from app.core.config import get_settings
from app.core.i18n import mail_text, t

log = logging.getLogger(__name__)

# Sends started with :func:`send_mail_later`, kept so they aren't
# garbage-collected mid-flight (and so tests can wait for them).
_pending: set[asyncio.Task[bool]] = set()

# A mail server that can't be reached usually answers seconds later, and a
# lost invitation or reset leaves someone locked out without knowing why.
_RETRY_SECONDS = (2.0, 5.0)
_TEMPORARY_ERRORS = (
    aiosmtplib.SMTPConnectError,
    aiosmtplib.SMTPServerDisconnected,
    aiosmtplib.SMTPTimeoutError,
    OSError,
    TimeoutError,
)


async def send_mail(msg: EmailMessage, *, context: str) -> bool:
    """Send one message now. False (logged) when it couldn't be delivered."""
    settings = get_settings()
    for wait in (*_RETRY_SECONDS, None):
        try:
            await aiosmtplib.send(
                msg,
                hostname=settings.smtp_host,
                port=settings.smtp_port,
                username=settings.smtp_user or None,
                password=settings.smtp_password or None,
                use_tls=settings.smtp_tls,
                start_tls=False,
                timeout=10.0,
            )
        except _TEMPORARY_ERRORS as exc:
            if wait is None:
                log.warning("mail.send_failed context=%s error=%s", context, exc)
                return False
            log.info("mail.send_retry context=%s error=%s", context, exc)
            await asyncio.sleep(wait)
        except aiosmtplib.SMTPException as exc:
            log.warning("mail.send_failed context=%s error=%s", context, exc)
            return False
        else:
            log.info("mail.sent context=%s", context)
            return True
    return False


def send_mail_later(msg: EmailMessage, *, context: str) -> None:
    """Send in the background, so the request answers as fast whether or not
    a mail goes out (a reset request mustn't reveal which emails exist)."""
    task = asyncio.create_task(send_mail(msg, context=context))
    _pending.add(task)
    task.add_done_callback(_pending.discard)


async def wait_for_pending_mail() -> None:
    """Tests: let background sends finish."""
    while _pending:
        await asyncio.gather(*list(_pending), return_exceptions=True)


# Tells our own mails apart wherever they land. Not by the sender: a server
# may put its own account there (Gmail does).
SYSTEM_MAIL_HEADER = "X-AloStudio-System-Mail"


def system_message(
    *, to: str, subject: str, body: str, html: str | None = None
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = get_settings().mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg["Auto-Submitted"] = "auto-generated"  # So no out-of-office answers it.
    msg[SYSTEM_MAIL_HEADER] = "1"
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg


FONT = "font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;"


def mail_page(locale: str, *, night: str, day: str) -> str:
    """The page of AloStudio's mails: ``night`` over its night blue, and
    ``day``, table rows, under it on white. Tables and inline styles: mail
    programs drop the rest, and where the glow is dropped the flat color
    stays."""
    return f"""\
<!doctype html>
<html lang="{locale}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<meta name="format-detection" content="telephone=no">
<meta name="color-scheme" content="light">
</head>
<body style="margin:0;padding:0;background:#eef1f8;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#eef1f8">
<tr><td align="center" style="padding:32px 12px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#ffffff" \
style="max-width:460px;border-radius:20px;overflow:hidden;{FONT}">
<tr><td bgcolor="#0b1533" style="padding:26px 24px 30px;background-color:#0b1533;\
background-image:radial-gradient(120% 90% at 85% 0%,#2446b8 0%,#142460 42%,#0b1533 78%);">
{night}
</td></tr>
{day}
</table>
</td></tr>
</table>
</body>
</html>
"""


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _on_night(text: str) -> str:
    """``text`` for the night blue. Gmail turns an email address into a link
    of its own blue, unreadable there: it goes as a link already, in white."""
    return _EMAIL.sub(
        lambda m: f'<a href="mailto:{m[0]}" style="color:#ffffff;font-weight:700;text-decoration:none;">{m[0]}</a>',
        escape(text),
    )


def _our_top() -> str:
    """The icon and the name, as our mails start."""
    icon = f"{get_settings().app_base_url.rstrip('/')}/brand/alostudio-icon-192.png"
    return f"""\
<table role="presentation" cellpadding="0" cellspacing="0"><tr>
<td width="40" height="40" bgcolor="#070b1c" style="width:40px;height:40px;border-radius:12px;">\
<img src="{escape(icon)}" width="40" height="40" alt="" style="display:block;border:0;border-radius:12px;"></td>
<td style="padding-left:12px;color:#ffffff;font-size:17px;line-height:1.3;font-weight:600;">AloStudio</td>
</tr></table>"""


def action_mail(
    locale: str,
    *,
    to: str,
    subject: str,
    name: str,
    body: str,
    link: str,
    action: str,
    shown: str | None = None,
) -> EmailMessage:
    """A mail that asks for one click. ``body`` has the ``link`` in a
    paragraph of its own: the plain version keeps it, and the designed one
    puts a button there that says ``action``. ``shown``: another body for the
    designed one."""
    paragraphs = [p.strip() for p in (shown or body).split("\n\n")]
    at = paragraphs.index(link)
    before = "".join(
        f'<div style="padding:10px 0 0;color:#d5ddf7;font-size:15px;line-height:1.55;">{_on_night(p)}</div>'
        for p in (t(locale, "mail.greeting", name=name), *paragraphs[:at])
    )
    night = f"""\
{_our_top()}
<div style="padding:26px 0 4px;color:#ffffff;font-size:22px;line-height:1.3;font-weight:700;">\
{_on_night(subject)}</div>
{before}
<table role="presentation" cellpadding="0" cellspacing="0" style="margin-top:22px;"><tr>
<td align="center" bgcolor="#2f5bf0" style="border:1px solid #7d9dff;border-radius:12px;\
box-shadow:0 0 18px rgba(61,107,255,.6);">
<a href="{escape(link)}" style="display:inline-block;padding:14px 26px;color:#ffffff;\
font-size:16px;line-height:1.2;font-weight:700;text-decoration:none;{FONT}">{escape(action)}</a></td>
</tr></table>"""
    after = "".join(
        f'<div style="padding-bottom:14px;color:#5f6987;font-size:14px;line-height:1.55;">{escape(p)}</div>'
        for p in paragraphs[at + 1 :]
    )
    day = f"""\
<tr><td style="padding:24px 24px 26px;">{after}
<div style="color:#5f6987;font-size:12px;line-height:1.5;">{escape(t(locale, "mail.copy_link"))}<br>
<a href="{escape(link)}" style="color:#2f5bf0;word-break:break-all;">{escape(link)}</a></div>
</td></tr>"""
    return system_message(
        to=to,
        subject=subject,
        body=mail_text(locale, name=name, body=body),
        html=mail_page(locale, night=night, day=day),
    )


def code_mail(
    locale: str,
    *,
    to: str,
    subject: str,
    title: str,
    code: str,
    where: str,
    note: str,
    sender: str = "AloStudio",
    top: str | None = None,
) -> EmailMessage:
    """A mail with a code, in slots like the ones of the screen that asks for
    it. Copied, the numbers come with spaces between them; the screen drops
    those. ``sender`` and ``top``: whose mail it is, when it isn't ours."""
    slot = (
        "height:58px;border:1px solid #3a58b8;border-radius:12px;color:#ffffff;"
        f"font-size:28px;line-height:58px;font-weight:700;{FONT}"
    )
    slots = '<td width="6" style="font-size:0;line-height:0;">&nbsp;</td>'.join(
        f'<td width="16%" align="center" bgcolor="#16255a" style="{slot}">{number}</td>'
        for number in code
    )
    night = f"""\
{top or _our_top()}
<div style="padding:26px 0 18px;color:#ffffff;font-size:22px;line-height:1.3;font-weight:700;">\
{escape(title)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" dir="ltr" \
style="table-layout:fixed;border-collapse:separate;"><tr>{slots}</tr></table>"""
    day = f"""\
<tr><td style="padding:24px 24px 0;color:#0c1124;font-size:16px;line-height:1.5;font-weight:600;">\
{escape(where)}</td></tr>
<tr><td style="padding:6px 24px 28px;color:#5f6987;font-size:14px;line-height:1.55;">\
{escape(note)}</td></tr>"""
    return system_message(
        to=to,
        subject=subject,
        body=f"{sender}\n\n{title}\n{code}\n\n{where}\n{note}\n",
        html=mail_page(locale, night=night, day=day),
    )


__all__ = [
    "action_mail",
    "code_mail",
    "mail_page",
    "send_mail",
    "send_mail_later",
    "system_message",
    "wait_for_pending_mail",
]
