"""``/api/v1/profile`` — the current user's own record.

Ports ``Api::V1::ProfilesController`` from
``reference/chatwoot/app/controllers/api/v1/profiles_controller.rb``.

Chatwoot's route file declares::

    resource :profile, only: [:show, :update]

so the wire contract is *singular* — ``GET /api/v1/profile`` and
``PUT /api/v1/profile`` — not ``/profiles/:id``. The profile always refers
to ``current_user``; ``:id`` is irrelevant.

Request shape: Rails wraps everything under a ``profile:`` key
(``params.require(:profile).permit(...)``). We accept the same envelope
so the frontend doesn't branch on backend.

Phase 1 scope includes only ``show`` + ``update``. The additional
``ProfilesController`` actions (avatar delete, availability, auto_offline,
set_active_account, resend_confirmation, reset_access_token, MFA) are
deferred — each requires a dedicated slice in Phase 1.x or later.
"""

from __future__ import annotations

import mimetypes

import httpx
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import lazyload, selectinload
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core import throttle
from app.core.auth.devise_token_auth import HEADER_CLIENT
from app.core.db import get_session
from app.core.deps import current_user
from app.core.email_code import email_proved
from app.core.errors import ChatwootHTTPException, too_many_requests
from app.core.security import NewPassword, verify_password
from app.core.storage import presigned_put_url, serve_file
from app.domains.uploads.images import ImageConversionError
from app.domains.uploads.service import MAX_IMAGE_BYTES, check_upload_size
from app.domains.users.avatar import avatar_key, is_avatar_link, store_avatar
from app.domains.users.models import AccessToken, AccountUser, User
from app.domains.users.presenters import present_auth_response
from app.domains.users.service import (
    ask_new_email,
    set_email,
    set_password,
    tell_old_email,
)

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])
avatars_router = APIRouter(prefix="/api/v1/users", tags=["profile"])


class _ProfileAttrs(BaseModel):
    """Fields Rails allows inside ``params[:profile]`` — union of every
    permit block in ``profiles_controller.rb`` (profile / password /
    custom_attributes) except for avatar upload and account_id, which
    belong to other actions in Chatwoot.
    """

    email: EmailStr | None = None
    name: str | None = None
    display_name: str | None = None
    job_title: str | None = None
    message_signature: str | None = None
    avatar_url: str | None = None
    ui_settings: dict | None = None
    # password rotation
    current_password: str | None = None
    password: NewPassword | None = None
    password_confirmation: str | None = None
    # custom attributes subset
    phone_number: str | None = None


class ProfileUpdateRequest(BaseModel):
    """``PUT /api/v1/profile`` body — Rails wraps the payload in a
    ``profile`` key (``ActionController::Parameters.require(:profile)``).
    We accept both the wrapped shape *and* a bare object for API-only
    clients; the wrapped form is canonical.
    """

    profile: _ProfileAttrs


class EmailChangeRequest(BaseModel):
    """``POST /api/v1/profile/email``: the email they want."""

    email: EmailStr
    current_password: str


class EmailChangeConfirm(BaseModel):
    """``PUT /api/v1/profile/email``: the code that reached it."""

    challenge: str
    code: str


def _invalid(message: str, code: str) -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"message": message, "code": code},
    )


async def _check_password(user: User, password: str | None) -> None:
    """422 unless it is theirs. The failures count with the ones of the
    sign-in: a session left open somewhere is no way to guess it."""
    email = user.email or ""
    verdict = await throttle.check(email, None)
    if not verdict.allowed:
        raise ChatwootHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": "Too many failed attempts. Try again later.",
                "code": "too_many_attempts",
            },
            headers={"Retry-After": str(verdict.retry_after)},
        )
    if not password or not verify_password(password, user.encrypted_password):
        await throttle.record_failure(email, None)
        raise _invalid("Invalid current password", "wrong_password")


async def _refuse_taken(session: AsyncSession, email: str) -> None:
    if (await session.exec(select(User.id).where(User.email == email))).first():
        raise _invalid("Email has already been taken", "email_taken")


@router.get("")
async def show_profile(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """``GET /api/v1/profile`` — renders ``_user.json.jbuilder`` for the
    current user. Same body as the ``/auth/sign_in`` response sans the
    rotated auth headers (no token rotation on read).
    """
    return await _render_user(session, user)


@router.put("")
async def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """``PUT /api/v1/profile`` — partial update.

    Mirrors the Ruby action: password rotation runs first and requires
    ``current_password`` to match; then ``profile_params`` get assigned
    (including ``ui_settings`` merge); finally ``custom_attributes`` are
    *merged* into the JSONB column (Chatwoot uses ``merge!``, not
    replace).
    """
    attrs = payload.profile

    # Password rotation branch — runs before other assignments so a
    # failed current_password check aborts cleanly with 422.
    if attrs.password:
        await _check_password(user, attrs.current_password)
        if (
            attrs.password_confirmation is not None
            and attrs.password != attrs.password_confirmation
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"message": "Password confirmation doesn't match password"},
            )
        # Whoever is changing it stays in; every other session ends.
        client = request.headers[HEADER_CLIENT]
        this_session = user.tokens[client]
        set_password(user, attrs.password)
        user.tokens = {client: this_session}

    if attrs.email is not None and attrs.email.lower() != user.email:
        raise _invalid(
            "A new email has to be confirmed first: POST /api/v1/profile/email",
            "email_unconfirmed",
        )

    # Profile field assignment — only touch fields the client actually sent.
    if attrs.name is not None:
        user.name = attrs.name
    if attrs.display_name is not None:
        user.display_name = attrs.display_name
    if attrs.job_title is not None:
        user.job_title = attrs.job_title or None
    if attrs.message_signature is not None:
        user.message_signature = attrs.message_signature
    # The link we gave for their photo, sent back, is no change.
    if attrs.avatar_url is not None and not is_avatar_link(user, attrs.avatar_url):
        # Empty string clears the avatar (the presenter maps None → "").
        user.avatar_url = attrs.avatar_url or None
    if attrs.ui_settings is not None:
        # Rails behaviour: `json.ui_settings resource.ui_settings` serialises
        # the full hash, and `assign_attributes(ui_settings: ...)` replaces
        # it. We mirror that (replace, not merge) for ui_settings.
        user.ui_settings = attrs.ui_settings

    # custom_attributes merge (not replace) — matches `custom_attributes.merge!`
    if attrs.phone_number is not None:
        current = dict(user.custom_attributes or {})
        current["phone_number"] = attrs.phone_number
        user.custom_attributes = current

    session.add(user)
    await session.flush()

    return await _render_user(session, user)


@router.post("/avatar")
async def upload_avatar(
    file: UploadFile = File(),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Set their photo. Removing it is ``PUT`` with an empty ``avatar_url``."""
    check_upload_size(file, limit=MAX_IMAGE_BYTES)
    try:
        await store_avatar(user, await file.read())
    except ImageConversionError as exc:
        raise _invalid("The picture could not be read", "picture_unreadable") from exc
    session.add(user)
    await session.flush()
    return await _render_user(session, user)


@avatars_router.get("/{user_id}/avatar")
async def show_avatar(
    user_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Somebody's photo, for them and for whoever shares an account with
    them. ``avatar_url`` and ``thumbnail`` link here."""
    not_found = ChatwootHTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"error": "Resource could not be found"},
    )
    key = await avatar_key(session, user_id=user_id, viewer_id=user.id)
    if key is None:
        raise not_found
    try:
        response = await serve_file(
            presigned_put_url(key, method="GET"),
            part=None,
            content_type=mimetypes.guess_type(key)[0],
            only="image/",
        )
    except httpx.HTTPError as exc:
        raise not_found from exc
    # The connection goes back to the pool before the file is sent.
    await session.commit()
    return response


@router.post("/email")
async def start_email_change(
    payload: EmailChangeRequest,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    """Send a code to the email they want to sign in with. Nothing changes
    until ``PUT`` brings it back."""
    await _check_password(user, payload.current_password)
    email = payload.email.strip().lower()
    if not await throttle.allow_account_mail(
        "email_change", email, throttle.client_address(request)
    ):
        raise too_many_requests()
    await _refuse_taken(session, email)
    return {"challenge": await ask_new_email(user, email)}


@router.put("/email")
async def finish_email_change(
    payload: EmailChangeConfirm,
    response: Response,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """The code came back right: it is their email from now on. The session
    is named after it, so the answer brings a new one in its headers."""
    assert user.id is not None
    email = await email_proved(
        payload.challenge[:64], payload.code.strip()[:16], user_id=user.id
    )
    if email is None:
        raise _invalid("The code is wrong or expired", "wrong_code")
    # Somebody may have signed up with it while the code was on its way.
    await _refuse_taken(session, email)

    old = user.email
    headers = set_email(user, email)
    session.add(user)
    # Before answering: the panel uses the new session right away.
    await session.commit()
    if old:
        tell_old_email(user, old)

    for name, value in headers.as_response_headers().items():
        response.headers[name] = value
    return await _render_user(session, user)


# ---------------------------------------------------------------- helpers


async def _render_user(session: AsyncSession, user: User) -> dict:
    """Assemble the ``{data: {...}}`` envelope without rotating auth.

    Reuses :func:`present_auth_response` from the auth router — the
    jbuilder partial is literally the same (``_user.json.jbuilder``), so
    keeping a single presenter avoids drift between profile and sign_in.
    """
    memberships = (
        await session.exec(
            select(AccountUser)
            .where(AccountUser.user_id == user.id)
            .order_by(AccountUser.id)  # type: ignore[arg-type]
            .options(
                lazyload("*"),
                selectinload(AccountUser.account).lazyload("*"),
            )
        )
    ).all()

    access_token = (
        await session.exec(
            select(AccessToken).where(
                AccessToken.owner_type == "User",
                AccessToken.owner_id == user.id,
            )
        )
    ).first()
    if access_token is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"errors": ["access token missing for user"]},
        )

    return present_auth_response(
        user=user,
        access_token=access_token,
        account_users=list(memberships),
    )
