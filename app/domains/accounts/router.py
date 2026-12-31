"""``POST /api/v1/accounts`` — account + user signup.

Ports ``Api::V1::AccountsController#create`` from
``reference/chatwoot/app/controllers/api/v1/accounts_controller.rb``.

Chatwoot's controller does three things we mirror 1:1:

  1. Validates ``account_name`` OR ``user_full_name`` is present
     (``ensure_account_name`` before_action) — returns ``InvalidParams``.
  2. Validates the captcha (``validate_captcha``) — currently stubbed; the
     field is accepted for request-shape parity but never asserted in Phase 1
     because local dev has no captcha provider.
  3. Runs ``AccountBuilder`` in a transaction, then on success attaches the
     devise-token-auth headers and renders ``accounts/create.json.jbuilder``.

Chatwoot distinguishes unauthenticated-web-signup (returns only ``{email}``
until the user confirms via email link) from authenticated / api-only signup
(returns full payload with auth headers). In Phase 1 we're the API-only
backend — we always return the full payload.

Branding enrichment + Redis SET for the onboarding flag (lines 73-81 in the
Ruby controller) are queued background work; deferred until ARQ jobs land.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core import throttle
from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.config import get_settings
from app.core.db import get_session
from app.core.deps import AccountContext, account_context, current_user, require_admin
from app.core.errors import ChatwootHTTPException
from app.domains.accounts.exceptions import (
    AccountSignupError,
    InvalidParams,
)
from app.domains.accounts.models import Account
from app.domains.accounts.presenters import present_account_show
from app.domains.accounts.schemas import AccountCreateRequest
from app.domains.accounts.service import (
    BUSINESS_PROFILE_MAX,
    AccountBuilder,
    AccountBuilderParams,
    business_profile,
    set_business_profile,
)
from app.domains.agents.schemas import (
    AgentCreateRequest,
    AgentUpdateRequest,
)
from app.domains.agents.service import (
    AgentAlreadyInAccount,
    LastAdministrator,
    invite_agent,
    remove_account_user,
    update_account_user_role,
)
from app.domains.auth.confirmation import issue_confirmation_token
from app.domains.users.avatar import avatar_link
from app.domains.users.models import AccountUser, User
from app.domains.users.presenters import (
    _availability_status,
    _available_name,
    present_signup_response,
)

router = APIRouter(prefix="/api/v1/accounts", tags=["accounts"])


@router.post("", status_code=status.HTTP_200_OK)
async def create_account(
    payload: AccountCreateRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Chatwoot's ``POST /api/v1/accounts`` — signup.

    Returns the user+account payload plus devise-token-auth session headers.
    Errors map to HTTP 422 with the same JSON envelope Chatwoot emits
    (``{"message": "...", ...payload}``).
    """
    # Chatwoot's ``check_signup_enabled``: a RoutingError, i.e. a plain 404,
    # so a closed installation does not advertise that the route exists.
    # Off by default — this endpoint hands anyone who can reach it a
    # confirmed administrator session, and on a public URL that was the
    # first link of a chain into the server's own network.
    settings = get_settings()
    if not settings.enable_account_signup:
        raise ChatwootHTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "Not Found"},
        )
    # Self-serve signup on a multitenant install (F2): the email has to be
    # confirmed before the account can sign in, and one address can only
    # open a few accounts per hour (each one sends an email).
    confirm_by_email = settings.multitenant
    if confirm_by_email and not await throttle.allow_signup(
        throttle.client_address(request)
    ):
        raise ChatwootHTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"message": "Demasiados registros seguidos. Probá más tarde."},
        )

    # ensure_account_name before_action
    if not (payload.account_name or payload.user_full_name):
        raise _to_http(InvalidParams())

    # h_captcha is accepted but not validated in Phase 1 — noop.

    try:
        result = await AccountBuilder(
            session,
            AccountBuilderParams(
                email=payload.email,
                account_name=payload.account_name,
                user_full_name=payload.user_full_name,
                user_password=payload.password,
                locale=payload.locale,
                # Web-signup flow in Chatwoot does NOT confirm the email until
                # the user clicks the link. A dedicated install behaves like
                # ``api_only_signup?`` (confirmed at once); a multitenant one
                # confirms by email.
                confirmed=not confirm_by_email,
            ),
        ).perform()
    except AccountSignupError as e:
        raise _to_http(e) from e

    if confirm_by_email:
        # No session yet: Chatwoot's web signup answers with the email only,
        # and the sign-in refuses the user until the link is followed.
        await issue_confirmation_token(session, result.user, plan=payload.plan)
        return {"email": result.user.email}

    # send_auth_headers: mint new devise-token-auth session for this user.
    headers, new_tokens = create_new_auth_token(
        user_tokens=result.user.tokens,
        uid=result.user.uid,
    )
    result.user.tokens = new_tokens
    session.add(result.user)
    await session.flush()

    for k, v in headers.as_response_headers().items():
        response.headers[k] = v

    # Preload the user's account_users + account rows for the presenter.
    stmt = (
        select(AccountUser)
        .where(AccountUser.user_id == result.user.id)
        .order_by(AccountUser.id)  # type: ignore[arg-type]
    )
    rows = (await session.exec(stmt)).all()

    return present_signup_response(
        user=result.user,
        account=result.account,
        access_token=result.access_token,
        account_users=list(rows),
    )


class AccountUpdateRequest(BaseModel):
    """Body permitted by ``PATCH /api/v1/accounts/:id``.

    Corresponds to ``account_params.slice(:name, :locale, :domain, :support_email)``
    plus ``custom_attributes_params.permit(:industry, :company_size, :timezone)``
    and ``settings_params`` (auto-resolve knobs, audio transcriptions).

    Chatwoot merges ``custom_attributes`` and ``settings`` (not replace) and
    assigns the top-level scalars directly. We mirror that here.
    """

    name: str | None = None
    locale: int | None = None
    domain: str | None = None
    support_email: str | None = None
    # custom_attributes_params — only these three keys are permitted by Rails.
    industry: str | None = None
    company_size: str | None = None
    timezone: str | None = None
    # settings_params — auto-resolve bundle.
    auto_resolve_after: int | None = None
    auto_resolve_message: str | None = None
    auto_resolve_ignore_waiting: bool | None = None
    audio_transcriptions: bool | None = None
    auto_resolve_label: str | None = None


@router.get("/{account_id}")
async def show_account(
    account_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """``GET /api/v1/accounts/:id`` — account detail.

    Rails' ``fetch_account`` before_action scopes the lookup to the
    current user's accounts (``current_user.accounts.find(params[:id])``)
    so a 404 is the correct response for both "account doesn't exist" and
    "account exists but user is not a member". We preserve that behaviour
    — don't leak account existence to non-members.
    """
    account = await _find_authorised_account(session, user, account_id)
    # latest_chatwoot_version comes from Redis in Chatwoot (::Redis::Alfred).
    # Phase 1 has no Redis-backed release-check; return None so the key is
    # omitted from the response (matches "no value in cache" on reference).
    return present_account_show(account)


@router.patch("/{account_id}")
async def update_account(
    payload: AccountUpdateRequest,
    ctx: AccountContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """``PATCH /api/v1/accounts/:id`` — partial update.

    Mirrors ``AccountsController#update``::

        @account.assign_attributes(account_params.slice(...))
        @account.custom_attributes.merge!(custom_attributes_params)
        @account.settings.merge!(settings_params)
        @account.custom_attributes['onboarding_step'] = 'invite_team' if
          @account.custom_attributes['onboarding_step'] == 'account_update'
        @account.save!

    That last line advances the onboarding_step state machine — any
    client update that leaves ``custom_attributes.onboarding_step`` at
    'account_update' implicitly transitions it to 'invite_team'. We
    preserve it verbatim.
    """
    account = ctx.account

    # Scalars — only touch what the client sent.
    if payload.name is not None:
        account.name = payload.name
    if payload.locale is not None:
        account.locale = payload.locale
    if payload.domain is not None:
        account.domain = payload.domain
    if payload.support_email is not None:
        account.support_email = payload.support_email

    # custom_attributes merge
    custom_updates = {
        k: v
        for k, v in {
            "industry": payload.industry,
            "company_size": payload.company_size,
            "timezone": payload.timezone,
        }.items()
        if v is not None
    }
    if custom_updates:
        merged = dict(account.custom_attributes or {})
        merged.update(custom_updates)
        account.custom_attributes = merged

    # settings merge
    setting_updates = {
        k: v
        for k, v in {
            "auto_resolve_after": payload.auto_resolve_after,
            "auto_resolve_message": payload.auto_resolve_message,
            "auto_resolve_ignore_waiting": payload.auto_resolve_ignore_waiting,
            "audio_transcriptions": payload.audio_transcriptions,
            "auto_resolve_label": payload.auto_resolve_label,
        }.items()
        if v is not None
    }
    if setting_updates:
        merged_settings = dict(account.settings or {})
        merged_settings.update(setting_updates)
        account.settings = merged_settings

    # Onboarding step auto-advance — preserve the Rails line verbatim.
    if (account.custom_attributes or {}).get("onboarding_step") == "account_update":
        merged_ca = dict(account.custom_attributes or {})
        merged_ca["onboarding_step"] = "invite_team"
        account.custom_attributes = merged_ca

    session.add(account)
    await session.flush()

    return present_account_show(account)


class BusinessProfileBody(BaseModel):
    text: str


@router.get("/{account_id}/business_profile")
async def show_business_profile(
    ctx: AccountContext = Depends(account_context),
) -> dict:
    """Ajustes → Sobre el negocio: what every AI of the account reads about
    the business (AloStudio)."""
    return {"text": business_profile(ctx.account), "max": BUSINESS_PROFILE_MAX}


@router.put("/{account_id}/business_profile")
async def update_business_profile(
    body: BusinessProfileBody,
    ctx: AccountContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict:
    try:
        set_business_profile(ctx.account, body.text)
    except ValueError as exc:
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "business_profile", "code": "accounts.business_profile_too_long"},
        ) from exc
    session.add(ctx.account)
    await session.flush()
    return {"text": business_profile(ctx.account), "max": BUSINESS_PROFILE_MAX}


@router.get("/{account_id}/agents")
async def list_agents(
    account_id: int,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    """``GET /api/v1/accounts/:id/agents`` — list of users in the account.

    Ports ``Api::V1::Accounts::AgentsController#index`` + the partial
    ``_agent.json.jbuilder``. Chatwoot's scope is
    ``Current.account.users.order_by_full_name.includes(:account_users, ...)``
    — every User with an AccountUser row in this account, ordered by
    full name ascending.

    We emit the union of User + AccountUser fields for the specific
    ``(user, account)`` row (``role``, ``availability_status``,
    ``auto_offline`` come from ``AccountUser``).
    """
    # Authorise: current_user must be a member of this account.
    await _find_authorised_account(session, user, account_id)

    # Pull (AccountUser, User) pairs for this account.
    stmt = (
        select(AccountUser, User)
        .join(User, User.id == AccountUser.user_id)  # type: ignore[arg-type]
        .where(AccountUser.account_id == account_id)
        .order_by(User.name, User.id)  # type: ignore[arg-type]
    )
    rows = (await session.exec(stmt)).all()

    return [_agent_view(account_id, au, u) for (au, u) in rows]


def _agent_view(account_id: int, au: AccountUser, u: User) -> dict:
    """Shape of a single entry in the agents index response.

    Mirrors ``_agent.json.jbuilder``. ``custom_attributes`` is only emitted
    when non-empty (matches Rails ``if resource.custom_attributes.present?``);
    enterprise-only ``custom_role_id`` is omitted in Phase 1.
    """
    body = {
        "id": u.id,
        "account_id": account_id,
        "availability_status": _availability_status(au.availability),
        "auto_offline": au.auto_offline,
        "confirmed": u.confirmed_at is not None,
        "email": u.email,
        "provider": u.provider,
        "available_name": _available_name(u),
        "name": u.name,
        "role": au.role,
        "thumbnail": avatar_link(u),
        # Permissions are not in the jbuilder partial but useful to match
        # frontend expectations — Chatwoot emits them from the User model
        # via the enterprise prepend. Keep out for strict parity.
    }
    if u.custom_attributes:
        body["custom_attributes"] = u.custom_attributes
    return body


# ===========================================================================
# Agent admin: invite, role-change, remove
# ===========================================================================
async def _find_account_user(
    session: AsyncSession, account_id: int, user_id: int
) -> tuple[AccountUser, User]:
    """Account-scoped lookup for an agent. 404 on miss."""
    stmt = (
        select(AccountUser, User)
        .join(User, User.id == AccountUser.user_id)  # type: ignore[arg-type]
        .where(
            AccountUser.account_id == account_id,
            AccountUser.user_id == user_id,
        )
    )
    row = (await session.exec(stmt)).first()
    if row is None:
        raise ChatwootHTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": "Resource could not be found"},
        )
    return row


def _last_administrator() -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={
            "message": "The account needs at least one administrator",
            "code": "last_administrator",
        },
    )


def _ensure_path_matches_ctx(account_id: int, ctx: AccountContext) -> None:
    """Defensive 404 when the URL account_id doesn't match the auth
    context's account (account_context already vouches for the pair —
    this is belt-and-suspenders so an off-account id never leaks)."""
    if ctx.account.id != account_id:
        raise ChatwootHTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": "Resource could not be found"},
        )


@router.post("/{account_id}/agents", status_code=status.HTTP_200_OK)
async def create_agent(
    account_id: int,
    payload: AgentCreateRequest,
    ctx: AccountContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """``POST /api/v1/accounts/:account_id/agents`` — invite an agent.

    Mirrors Chatwoot's ``AgentBuilder`` flow but collapses confirm +
    password-reset into one click via a reset_password_token in the
    invitation email.
    """
    _ensure_path_matches_ctx(account_id, ctx)
    body = payload.agent
    try:
        user, au, _raw = await invite_agent(
            session,
            account=ctx.account,
            inviter=ctx.user,
            email=body.email,
            name=body.name,
            role=body.role,
            accept_extra_user=payload.accept_extra_user,
        )
    except AgentAlreadyInAccount:
        raise ChatwootHTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"message": "Email has already been taken"},
        ) from None
    return _agent_view(account_id, au, user)


@router.patch("/{account_id}/agents/{user_id}")
async def update_agent(
    account_id: int,
    user_id: int,
    payload: AgentUpdateRequest,
    ctx: AccountContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """``PATCH /api/v1/accounts/:account_id/agents/:id``."""
    _ensure_path_matches_ctx(account_id, ctx)
    au, u = await _find_account_user(session, account_id, user_id)
    body = payload.agent
    try:
        u, au = await update_account_user_role(
            session,
            account_user=au,
            name=body.name,
            role=body.role,
            availability=None,
            auto_offline=body.auto_offline,
            user=u,
        )
    except LastAdministrator:
        raise _last_administrator() from None
    return _agent_view(account_id, au, u)


@router.delete(
    "/{account_id}/agents/{user_id}", status_code=status.HTTP_200_OK
)
async def destroy_agent(
    account_id: int,
    user_id: int,
    ctx: AccountContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """``DELETE /api/v1/accounts/:account_id/agents/:id`` — remove the
    account membership. The User row stays (it may belong to other
    accounts; orphan sweep is a follow-up worker)."""
    _ensure_path_matches_ctx(account_id, ctx)
    au, _u = await _find_account_user(session, account_id, user_id)
    try:
        await remove_account_user(session, account_user=au)
    except LastAdministrator:
        raise _last_administrator() from None
    return {}


async def _find_authorised_account(
    session: AsyncSession, user: User, account_id: int
) -> Account:
    """``current_user.accounts.find(id)`` equivalent.

    Joins through :class:`AccountUser`; 404s if the (user, account) pair
    doesn't exist, matching Rails' ``ActiveRecord::RecordNotFound`` →
    Chatwoot's global handler renders 404.
    """
    stmt = (
        select(Account)
        .join(AccountUser, AccountUser.account_id == Account.id)  # type: ignore[arg-type]
        .where(Account.id == account_id, AccountUser.user_id == user.id)
    )
    account = (await session.exec(stmt)).first()
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": "Resource not found"},
        )
    return account


def _to_http(exc: AccountSignupError) -> HTTPException:
    """Translate a domain exception to Chatwoot's error-body shape.

    Chatwoot's ``render_error_response`` emits::

        { "message": exc.message, **exc.data }

    with the exception's HTTP status. We replicate that envelope so parity
    tests don't diverge on error paths.
    """
    body = {"message": exc.message, **exc.payload}
    return HTTPException(status_code=exc.status_code, detail=body)
