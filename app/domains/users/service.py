"""What somebody signs in with: their password and their email."""

from __future__ import annotations

from app.core.auth.devise_token_auth import AuthHeaders, create_new_auth_token
from app.core.config import get_settings
from app.core.email_code import CODE_SECONDS, new_code
from app.core.i18n import t, user_locale
from app.core.mail import action_mail, code_mail, send_mail_later
from app.core.security import hash_password
from app.core.tokens import base58_token
from app.domains.users.models import User


def _close_sessions(user: User) -> None:
    """End what is open in their name: the sessions, the live channel and the
    links already mailed."""
    user.tokens = {}
    user.pubsub_token = base58_token(24)
    user.reset_password_token = None
    user.reset_password_sent_at = None
    user.confirmation_token = None


def set_password(user: User, password: str) -> None:
    """A new password, and nothing the old one opened stays open."""
    user.encrypted_password = hash_password(password)
    _close_sessions(user)


async def ask_new_email(user: User, email: str) -> str:
    """Mail a code to ``email``; the challenge to answer it with. They go on
    with the one they have until then."""
    assert user.id is not None
    challenge, code = await new_code(email, user_id=user.id)
    locale = user_locale(user)
    send_mail_later(
        code_mail(
            locale,
            to=email,
            subject=t(locale, "email_change.subject", code=code),
            title=t(locale, "email_change.title"),
            code=code,
            where=t(locale, "email_change.where"),
            note=t(locale, "email_change.note", minutes=str(CODE_SECONDS // 60)),
        ),
        context="users.email_change",
    )
    return challenge


def set_email(user: User, email: str) -> AuthHeaders:
    """``email``, already proved theirs, is what they sign in with now. The
    session that asked goes on with these headers; the others end."""
    user.email = email
    user.uid = email  # Devise keeps uid==email for email-provider users
    _close_sessions(user)
    headers, user.tokens = create_new_auth_token(user.tokens, uid=user.uid)
    return headers


def tell_old_email(user: User, old: str) -> None:
    """Whoever reads the address it had finds out, in case it wasn't them."""
    locale = user_locale(user)
    link = f"{get_settings().app_base_url.rstrip('/')}/login"
    send_mail_later(
        action_mail(
            locale,
            to=old,
            subject=t(locale, "email_changed.subject"),
            name=user.name or old,
            body=t(locale, "email_changed.body", email=user.email, link=link),
            link=link,
            action=t(locale, "email_changed.action"),
        ),
        context="users.email_changed",
    )


__all__ = ["ask_new_email", "set_email", "set_password", "tell_old_email"]
