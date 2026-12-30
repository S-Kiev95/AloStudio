"""People past the ones a plan includes, paid by the month (F2).

In Polar every plan has a price per unit next to its fixed one: the units are
the account's people and the ones the plan includes cost nothing
(``ops/polar/sync_polar_products.py``). Inviting one more raises them, once
the account accepts the price; taking somebody off lowers them from the next
invoice on. There is no limit on a single-tenant install, nor on a plan given
by hand (a ``provider`` other than Polar).
"""

from __future__ import annotations

import logging
from typing import Any

from sqlmodel import col, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.errors import ChatwootHTTPException
from app.domains.billing import polar
from app.domains.billing.catalog import EXTRA_USER_PRICE_USD_CENTS, INCLUDED_USERS_PER_PLAN
from app.domains.billing.models import ACTIVE_STATUSES, AccountSubscription
from app.domains.billing.service import NOTICE_LOCK, subscription_for, whole_number
from app.domains.users.models import AccountUser, User

log = logging.getLogger(__name__)


async def count_people(session: AsyncSession, account_id: int) -> int:
    """Administrators and agents, invited ones too. Not the installation's
    super admin, who comes in to help."""
    return (
        await session.exec(
            select(func.count())
            .select_from(AccountUser)
            .join(User, col(User.id) == col(AccountUser.user_id))
            .where(
                AccountUser.account_id == account_id,
                func.coalesce(User.type, "") != "SuperAdmin",
            )
        )
    ).one()


def _included(sub: AccountSubscription | None) -> int | None:
    """How many people the plan includes, or None for no limit."""
    if sub is None:
        return INCLUDED_USERS_PER_PLAN
    if sub.provider != "polar":
        return None
    return whole_number((sub.plan_features or {}).get("included_users"))


async def people_in_plan(session: AsyncSession, account_id: int) -> dict[str, Any] | None:
    """The account's people, the ones its plan includes and what each one
    more costs, for the panel. None where nobody is charged for them."""
    if not get_settings().multitenant:
        return None
    included = _included(await subscription_for(session, account_id))
    if included is None:
        return None
    return {
        "count": await count_people(session, account_id),
        "included": included,
        "extra_price": EXTRA_USER_PRICE_USD_CENTS / 100,
    }


async def pay_extra_users(session: AsyncSession, account_id: int, *, accepted: bool) -> None:
    """Called with the new person already in the account. Raises, and with
    that undoes the invitation, when they go past the plan and the account
    didn't accept the price or Polar didn't take it."""
    if not get_settings().multitenant:
        return
    # One invitation at a time, so each one counts the one before.
    await session.exec(select(func.pg_advisory_xact_lock(NOTICE_LOCK, account_id)))
    sub = await subscription_for(session, account_id)
    included = _included(sub)
    if sub is None or sub.external_subscription_id is None or included is None:
        return
    people = await count_people(session, account_id)
    if people <= included:
        return
    if not accepted:
        price = EXTRA_USER_PRICE_USD_CENTS / 100
        raise ChatwootHTTPException(
            status_code=409,
            detail={
                "message": f"Your plan includes {included} users and this one makes {people}. Each extra "
                f"user costs USD {price:g} a month: send accept_extra_user to go ahead.",
                "code": "extra_user_price",
                "included": included,
                "people": people,
                "extra_price": price,
            },
        )
    try:
        await polar.set_units(sub.external_subscription_id, people)
    except ChatwootHTTPException as exc:
        # A failed payment, a plan about to end, or Polar down: Facturación says which.
        raise ChatwootHTTPException(
            status_code=422,
            detail={"message": "The extra user could not be added to your plan", "code": "extra_user_failed"},
        ) from exc


async def lower_extra_users(session: AsyncSession, account_id: int) -> None:
    """Somebody left: from the next invoice on, Polar charges for who stays.
    Never raises, since taking a person off can't wait for Polar: the daily
    task (``app/workers/extra_users.py``) tries again."""
    if not get_settings().multitenant:
        return
    sub = await subscription_for(session, account_id)
    included = _included(sub)
    if sub is None or sub.external_subscription_id is None or included is None:
        return
    if sub.status not in ACTIVE_STATUSES or sub.cancel_at_period_end:
        return  # Polar refuses to change it, and there may be no next invoice.
    people = max(await count_people(session, account_id), included)
    try:
        if await polar.next_units(sub.external_subscription_id) > people:
            await polar.set_units(sub.external_subscription_id, people, from_next_invoice=True)
    except ChatwootHTTPException:
        log.warning("billing.extra_users.not_lowered account_id=%s", account_id, exc_info=True)


async def lower_all_extra_users(session: AsyncSession) -> dict[str, int]:
    """What :func:`lower_extra_users` couldn't tell Polar at the time. It
    never raises anybody's bill: that takes the account's yes."""
    # shortcut: asks Polar once a day per paid account; keep the units from
    # the webhooks when there are hundreds.
    accounts = (
        await session.exec(
            select(AccountSubscription.account_id).where(
                AccountSubscription.provider == "polar",
                col(AccountSubscription.status).in_(ACTIVE_STATUSES),
            )
        )
    ).all()
    for account_id in accounts:
        await lower_extra_users(session, account_id)
    return {"accounts": len(accounts)}


__all__ = [
    "count_people",
    "lower_all_extra_users",
    "lower_extra_users",
    "pay_extra_users",
    "people_in_plan",
]
