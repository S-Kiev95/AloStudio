"""The threading headers of a reply, as they go out on the wire."""

from __future__ import annotations

import email.policy
from email.message import EmailMessage
from types import SimpleNamespace

import pytest

from app.domains.email.mailer import _MAIL_POLICY, build_in_reply_to

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("header", ["In-Reply-To", "References"])
@pytest.mark.parametrize(
    "lengths", [[40], [77], [78], [300], [30, 30, 30], [90, 20, 20, 90], [78] * 12]
)
def test_identifiers_leave_whole_and_fold_only_between_them(header, lengths):
    ids = [f"<{'x' * (n - 2)}>" for n in lengths]
    mail = EmailMessage(policy=_MAIL_POLICY)
    mail[header] = " ".join(ids)

    # The policy aiosmtplib writes every message with.
    lines = (
        mail.as_bytes(policy=email.policy.SMTP).decode("ascii").split("\r\n\r\n")[0].split("\r\n")
    )

    assert " ".join(lines).split() == [f"{header}:", *ids]
    assert all(line.startswith(" ") for line in lines[1:])
    assert all(len(line) <= 78 or len(line.split()) == 1 for line in lines)


@pytest.mark.parametrize(
    ("message_id", "sent"),
    [
        ("abc@host.example.com", "<abc@host.example.com>"),
        ("<abc@host.example.com> (added by relay)", "<abc@host.example.com>"),
        # What can't be written in a header as it came: a computer called
        # PEÑA-PC, a line break, a line no server has to take.
        ("abc@PEÑA-PC", None),
        ("abc\r\nBcc: otro@example.com", None),
        ("a" * 1200 + "@host.example.com", None),
        (None, None),
    ],
)
def test_a_reply_points_at_the_customers_mail_or_at_its_conversation(message_id, sent):
    in_reply_to = build_in_reply_to(
        conversation=SimpleNamespace(account_id=1, uuid="u-u-i-d"),
        channel=SimpleNamespace(email="soporte@example.com"),
        last_incoming=SimpleNamespace(content_attributes={"email": {"message_id": message_id}}),
    )
    assert in_reply_to == (sent or "<account/1/conversation/u-u-i-d@example.com>")
