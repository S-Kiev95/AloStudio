"""Sales pipeline endpoints (F11).

Route map, under ``/api/v1/accounts/{account_id}/crm``:
  * ``GET    /pipelines``                  — pipelines with their stages
  * ``POST   /pipelines``                  — admin
  * ``PATCH  /pipelines/{id}``             — admin (name, rotten_days, stages)
  * ``DELETE /pipelines/{id}``             — admin, not the default one
  * ``GET    /opportunities``              — filters: pipeline_id, contact_id,
    owner_id, status (open/won/lost), q
  * ``POST   /opportunities``
  * ``GET    /opportunities/{id}``
  * ``PATCH  /opportunities/{id}``         — includes moving it (stage_id)
  * ``DELETE /opportunities/{id}``
  * ``GET    /activities``                 — filters: owner_id, contact_id,
    opportunity_id, status (pending/overdue/done)
  * ``POST   /activities``
  * ``PATCH  /activities/{id}``            — ``done: true`` marks it done
  * ``DELETE /activities/{id}``
  * ``GET    /companies``                  — filters: q, contact_id (its company)
  * ``POST   /companies``, ``GET|PATCH|DELETE /companies/{id}``
  * ``POST   /companies/{id}/contacts``    — ``{contact_id}`` joins it
  * ``DELETE /companies/{id}/contacts/{contact_id}``
  * ``GET    /quotes``                     — filters: opportunity_id, contact_id, status
  * ``POST   /quotes``, ``GET|PATCH|DELETE /quotes/{id}`` — presupuestos;
    ``items`` replaces every line
  * ``POST   /quotes/{id}/send``           — ``{conversation_display_id, locale?}``:
    the quote as a PDF in that conversation

Selling is every agent's work: any member reads and edits opportunities;
shaping the pipeline is for administrators.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.db import get_session
from app.core.deps import AccountContext, account_context, require_admin
from app.core.errors import ChatwootHTTPException
from app.domains.contacts.models import Contact
from app.domains.crm import activities as act
from app.domains.crm import billing as bill
from app.domains.crm import companies as comp
from app.domains.crm import meta_catalog as catalog
from app.domains.crm import meta_catalog_connect as catalog_login
from app.domains.crm import origin as org
from app.domains.crm import quotes as quo
from app.domains.crm import service as svc
from app.domains.crm.models import (
    CrmActivity,
    CrmCompany,
    CrmOpportunity,
    CrmPayment,
    CrmPipeline,
)
from app.domains.crm.presenters import (
    present_activities,
    present_company,
    present_company_contact,
    present_opportunities,
    present_pipeline,
)
from app.domains.crm.schemas import (
    ActivityBody,
    CompanyBody,
    CompanyContactBody,
    ContactOriginBody,
    InstallmentPatchBody,
    MetaCatalogBody,
    OpportunityBillingBody,
    OpportunityBody,
    PaymentBody,
    PaymentPreviewBody,
    PipelineBody,
    QuoteBody,
    QuoteSendBody,
)

router = APIRouter(prefix="/api/v1/accounts/{account_id}/crm", tags=["crm"])

_NOT_FOUND = {"error": "Resource could not be found"}


def _account_id(ctx: AccountContext) -> int:
    assert ctx.account.id is not None
    return ctx.account.id


async def _pipeline(session: AsyncSession, ctx: AccountContext, pipeline_id: int) -> CrmPipeline:
    row = await svc.get_pipeline(session, account_id=_account_id(ctx), pipeline_id=pipeline_id)
    if row is None:
        raise ChatwootHTTPException(status_code=404, detail=_NOT_FOUND)
    return row


async def _opportunity(
    session: AsyncSession, ctx: AccountContext, opportunity_id: int
) -> CrmOpportunity:
    row = await svc.get_opportunity(
        session, account_id=_account_id(ctx), opportunity_id=opportunity_id
    )
    if row is None:
        raise ChatwootHTTPException(status_code=404, detail=_NOT_FOUND)
    return row


async def _present_pipeline(session: AsyncSession, pipeline: CrmPipeline) -> dict[str, Any]:
    assert pipeline.id is not None
    return present_pipeline(pipeline, await svc.stages_for(session, [pipeline.id]))


# ---------------------------------------------------------------------------
# Pipelines
# ---------------------------------------------------------------------------
@router.get("/pipelines")
async def index_pipelines(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[dict[str, Any]]:
    pipelines = await svc.list_pipelines(session, account_id=_account_id(ctx))
    stages = await svc.stages_for(session, [p.id for p in pipelines if p.id is not None])
    return [present_pipeline(p, stages) for p in pipelines]


@router.post("/pipelines")
async def create_pipeline(
    body: PipelineBody,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    pipeline = await svc.save_pipeline(
        session,
        account_id=_account_id(ctx),
        pipeline=None,
        payload=body.model_dump(exclude_unset=True),
    )
    return await _present_pipeline(session, pipeline)


@router.patch("/pipelines/{pipeline_id}")
async def update_pipeline(
    pipeline_id: Annotated[int, Path()],
    body: PipelineBody,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    pipeline = await _pipeline(session, ctx, pipeline_id)
    pipeline = await svc.save_pipeline(
        session,
        account_id=_account_id(ctx),
        pipeline=pipeline,
        payload=body.model_dump(exclude_unset=True),
    )
    return await _present_pipeline(session, pipeline)


@router.delete("/pipelines/{pipeline_id}")
async def destroy_pipeline(
    pipeline_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    await svc.delete_pipeline(session, pipeline=await _pipeline(session, ctx, pipeline_id))
    return {}


# ---------------------------------------------------------------------------
# Opportunities
# ---------------------------------------------------------------------------
@router.get("/opportunities")
async def index_opportunities(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    pipeline_id: int | None = None,
    contact_id: int | None = None,
    owner_id: int | None = None,
    status: str | None = None,
    q: str | None = None,
    company_id: int | None = None,
) -> list[dict[str, Any]]:
    rows = await svc.list_opportunities(
        session,
        account_id=_account_id(ctx),
        pipeline_id=pipeline_id,
        contact_id=contact_id,
        owner_id=owner_id,
        status=status,
        q=q,
        company_id=company_id,
    )
    return await present_opportunities(session, rows)


@router.post("/opportunities")
async def create_opportunity(
    body: OpportunityBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    payload = body.model_dump(exclude_unset=True)
    # Whoever creates it works it, unless they say otherwise.
    payload.setdefault("owner_id", ctx.user.id)
    row = await svc.save_opportunity(
        session, account_id=_account_id(ctx), opportunity=None, payload=payload
    )
    return (await present_opportunities(session, [row]))[0]


@router.get("/opportunities/{opportunity_id}")
async def show_opportunity(
    opportunity_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await _opportunity(session, ctx, opportunity_id)
    return (await present_opportunities(session, [row]))[0]


@router.patch("/opportunities/{opportunity_id}")
async def update_opportunity(
    opportunity_id: Annotated[int, Path()],
    body: OpportunityBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await _opportunity(session, ctx, opportunity_id)
    row = await svc.save_opportunity(
        session,
        account_id=_account_id(ctx),
        opportunity=row,
        payload=body.model_dump(exclude_unset=True),
    )
    return (await present_opportunities(session, [row]))[0]


@router.delete("/opportunities/{opportunity_id}")
async def destroy_opportunity(
    opportunity_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    release_allocations: bool = False,
) -> dict[str, Any]:
    await svc.delete_opportunity(
        session,
        opportunity=await _opportunity(session, ctx, opportunity_id),
        release_allocations=release_allocations,
    )
    return {}


# ---------------------------------------------------------------------------
# Collections (cobranzas): billing terms, installments, payments & receivables
# ---------------------------------------------------------------------------
async def _payment(session: AsyncSession, ctx: AccountContext, payment_id: int) -> CrmPayment:
    row = await bill.get_payment(session, account_id=_account_id(ctx), payment_id=payment_id)
    if row is None:
        raise ChatwootHTTPException(status_code=404, detail=_NOT_FOUND)
    return row


@router.get("/opportunities/{opportunity_id}/billing")
async def show_opportunity_billing(
    opportunity_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    as_of: str | None = None,
) -> dict[str, Any]:
    opp = await _opportunity(session, ctx, opportunity_id)
    parsed_as_of = bill.parse_date(as_of, "as_of") if as_of else None
    return await bill.get_opportunity_billing(session, opportunity=opp, as_of=parsed_as_of)


@router.put("/opportunities/{opportunity_id}/billing")
async def save_opportunity_billing(
    opportunity_id: Annotated[int, Path()],
    body: OpportunityBillingBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    opp = await _opportunity(session, ctx, opportunity_id)
    billing_data, created_payment = await bill.set_opportunity_billing(
        session,
        account_id=_account_id(ctx),
        opportunity=opp,
        payload=body.model_dump(exclude_unset=True),
        user_id=ctx.user.id,
    )
    if created_payment is not None:
        billing_data["created_payment"] = (await bill.present_payments(session, [created_payment]))[
            0
        ]
    else:
        billing_data["created_payment"] = None
    return billing_data


@router.patch("/opportunities/{opportunity_id}/installments/{installment_id}")
async def patch_installment(
    opportunity_id: Annotated[int, Path()],
    installment_id: Annotated[int, Path()],
    body: InstallmentPatchBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    opp = await _opportunity(session, ctx, opportunity_id)
    return await bill.update_installment(
        session,
        account_id=_account_id(ctx),
        opportunity=opp,
        installment_id=installment_id,
        payload=body.model_dump(exclude_unset=True),
    )


@router.get("/payments")
async def index_payments(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    contact_id: int | None = None,
    opportunity_id: int | None = None,
    method: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    rows = await bill.list_payments(
        session,
        account_id=_account_id(ctx),
        contact_id=contact_id,
        opportunity_id=opportunity_id,
        method=method,
        from_date=bill.parse_date(from_date, "from_date") if from_date else None,
        to_date=bill.parse_date(to_date, "to_date") if to_date else None,
        limit=limit,
        offset=offset,
    )
    return await bill.present_payments(session, rows)


@router.post("/payments/preview")
async def preview_payment_endpoint(
    body: PaymentPreviewBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    return await bill.preview_payment(
        session,
        account_id=_account_id(ctx),
        payload=body.model_dump(exclude_unset=True),
    )


@router.post("/payments")
async def create_payment_endpoint(
    body: PaymentBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await bill.create_payment(
        session,
        account_id=_account_id(ctx),
        payload=body.model_dump(exclude_unset=True),
        user_id=ctx.user.id,
    )
    return (await bill.present_payments(session, [row]))[0]


@router.get("/payments/{payment_id}")
async def show_payment_endpoint(
    payment_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await _payment(session, ctx, payment_id)
    return (await bill.present_payments(session, [row]))[0]


@router.patch("/payments/{payment_id}")
async def update_payment_endpoint(
    payment_id: Annotated[int, Path()],
    body: PaymentBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await bill.update_payment(
        session,
        account_id=_account_id(ctx),
        payment=await _payment(session, ctx, payment_id),
        payload=body.model_dump(exclude_unset=True),
    )
    return (await bill.present_payments(session, [row]))[0]


@router.delete("/payments/{payment_id}")
async def destroy_payment_endpoint(
    payment_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    await bill.delete_payment(session, payment=await _payment(session, ctx, payment_id))
    return {}


@router.get("/contacts/{contact_id}/statement")
async def show_contact_statement(
    contact_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    as_of: str | None = None,
) -> dict[str, Any]:
    parsed_as_of = bill.parse_date(as_of, "as_of") if as_of else None
    return await bill.get_contact_statement(
        session,
        account_id=_account_id(ctx),
        contact_id=contact_id,
        as_of=parsed_as_of,
    )


@router.get("/receivables/summary")
async def show_receivables_summary(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    as_of: str | None = None,
) -> dict[str, Any]:
    parsed_as_of = bill.parse_date(as_of, "as_of") if as_of else None
    return await bill.get_receivables_summary(
        session, account_id=_account_id(ctx), as_of=parsed_as_of
    )


@router.get("/receivables")
async def index_receivables(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    status: str | None = None,
    owner_id: int | None = None,
    q: str | None = None,
    sort: str = "overdue",
    order: str = "desc",
    page: int = 1,
    per_page: int = 25,
    as_of: str | None = None,
) -> dict[str, Any]:
    parsed_as_of = bill.parse_date(as_of, "as_of") if as_of else None
    return await bill.list_receivables(
        session,
        account_id=_account_id(ctx),
        status=status,
        owner_id=owner_id,
        q=q,
        sort=sort,
        order=order,
        page=page,
        per_page=per_page,
        as_of=parsed_as_of,
    )


# ---------------------------------------------------------------------------
# Activities and tasks
# ---------------------------------------------------------------------------
async def _activity(session: AsyncSession, ctx: AccountContext, activity_id: int) -> CrmActivity:
    row = await act.get_activity(session, account_id=_account_id(ctx), activity_id=activity_id)
    if row is None:
        raise ChatwootHTTPException(status_code=404, detail=_NOT_FOUND)
    return row


@router.get("/activities")
async def index_activities(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    owner_id: int | None = None,
    contact_id: int | None = None,
    opportunity_id: int | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    rows = await act.list_activities(
        session,
        account_id=_account_id(ctx),
        owner_id=owner_id,
        contact_id=contact_id,
        opportunity_id=opportunity_id,
        status=status,
    )
    return await present_activities(session, rows)


@router.post("/activities")
async def create_activity(
    body: ActivityBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    payload = body.model_dump(exclude_unset=True)
    payload.setdefault("owner_id", ctx.user.id)
    row = await act.save_activity(
        session, account_id=_account_id(ctx), activity=None, payload=payload, user_id=ctx.user.id
    )
    return (await present_activities(session, [row]))[0]


@router.patch("/activities/{activity_id}")
async def update_activity(
    activity_id: Annotated[int, Path()],
    body: ActivityBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await act.save_activity(
        session,
        account_id=_account_id(ctx),
        activity=await _activity(session, ctx, activity_id),
        payload=body.model_dump(exclude_unset=True),
    )
    return (await present_activities(session, [row]))[0]


@router.delete("/activities/{activity_id}")
async def destroy_activity(
    activity_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    await act.delete_activity(session, activity=await _activity(session, ctx, activity_id))
    return {}


# ---------------------------------------------------------------------------
# Companies
# ---------------------------------------------------------------------------
async def _company(session: AsyncSession, ctx: AccountContext, company_id: int) -> CrmCompany:
    row = await comp.get_company(session, account_id=_account_id(ctx), company_id=company_id)
    if row is None:
        raise ChatwootHTTPException(status_code=404, detail=_NOT_FOUND)
    return row


async def _present_company(session: AsyncSession, company: CrmCompany) -> dict[str, Any]:
    assert company.id is not None
    counts = await comp.contact_counts(session, [company.id])
    return present_company(company, counts.get(company.id, 0))


@router.get("/companies")
async def index_companies(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    q: str | None = None,
    contact_id: int | None = None,
) -> list[dict[str, Any]]:
    rows = await comp.list_companies(
        session, account_id=_account_id(ctx), q=q, contact_id=contact_id
    )
    counts = await comp.contact_counts(session, [r.id for r in rows if r.id is not None])
    return [present_company(r, counts.get(r.id or 0, 0)) for r in rows]


@router.post("/companies")
async def create_company(
    body: CompanyBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await comp.save_company(
        session,
        account_id=_account_id(ctx),
        company=None,
        payload=body.model_dump(exclude_unset=True),
    )
    return await _present_company(session, row)


@router.get("/companies/{company_id}")
async def show_company(
    company_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    company = await _company(session, ctx, company_id)
    body = await _present_company(session, company)
    body["contacts"] = [
        present_company_contact(c) for c in await comp.company_contacts(session, company)
    ]
    return body


@router.patch("/companies/{company_id}")
async def update_company(
    company_id: Annotated[int, Path()],
    body: CompanyBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await comp.save_company(
        session,
        account_id=_account_id(ctx),
        company=await _company(session, ctx, company_id),
        payload=body.model_dump(exclude_unset=True),
    )
    return await _present_company(session, row)


@router.delete("/companies/{company_id}")
async def destroy_company(
    company_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    await comp.delete_company(session, company=await _company(session, ctx, company_id))
    return {}


@router.post("/companies/{company_id}/contacts")
async def add_company_contact(
    company_id: Annotated[int, Path()],
    body: CompanyContactBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    company = await _company(session, ctx, company_id)
    contact = await comp.set_contact_company(
        session, account_id=_account_id(ctx), contact_id=body.contact_id, company=company
    )
    return present_company_contact(contact)


@router.delete("/companies/{company_id}/contacts/{contact_id}")
async def remove_company_contact(
    company_id: Annotated[int, Path()],
    contact_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    company = await _company(session, ctx, company_id)
    members = {c.id for c in await comp.company_contacts(session, company)}
    if contact_id not in members:
        raise ChatwootHTTPException(status_code=404, detail=_NOT_FOUND)
    await comp.set_contact_company(
        session, account_id=_account_id(ctx), contact_id=contact_id, company=None
    )
    return {}


@router.put("/contacts/{contact_id}/origin")
async def set_contact_origin(
    contact_id: Annotated[int, Path()],
    body: ContactOriginBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Set (or clear, with ``source: null``) how a contact first came."""
    contact = await session.get(Contact, contact_id)
    if contact is None or contact.account_id != _account_id(ctx):
        raise ChatwootHTTPException(status_code=404, detail=_NOT_FOUND)
    try:
        org.set_origin(contact, source=body.source, channel=body.channel, detail=body.detail)
    except ValueError as exc:
        raise ChatwootHTTPException(status_code=422, detail={"message": str(exc)}) from exc
    session.add(contact)
    await session.flush()
    return {"origin": org.present_origin(contact)}


# ---------------------------------------------------------------------------
# Meta catalogue (products → Commerce Manager)
# ---------------------------------------------------------------------------
def _catalog_error(exc: catalog.CatalogError) -> ChatwootHTTPException:
    return ChatwootHTTPException(
        status_code=422,
        detail={"message": str(exc), "code": f"meta_catalog.{exc.code}"},
    )


@router.get("/meta-catalog")
async def show_meta_catalog(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    return catalog.present_link(await catalog.get_link(session, _account_id(ctx)))


@router.put("/meta-catalog")
async def connect_meta_catalog(
    body: MetaCatalogBody,
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    try:
        hook = await catalog.connect(
            session,
            account_id=_account_id(ctx),
            catalog_id=body.catalog_id,
            access_token=body.access_token,
        )
    except catalog.CatalogError as exc:
        raise _catalog_error(exc) from exc
    return catalog.present_link(hook)


@router.delete("/meta-catalog")
async def disconnect_meta_catalog(
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    await catalog.disconnect(session, _account_id(ctx))
    return catalog.present_link(None)


@router.get("/meta-catalog/connect/start")
async def start_meta_catalog_login(
    ctx: Annotated[AccountContext, Depends(require_admin)],
) -> dict[str, Any]:
    """The Facebook dialog URL to connect the catalogue by logging in;
    Facebook sends the browser back to the shared Meta callback."""
    try:
        return {"authorize_url": catalog_login.start_oauth(_account_id(ctx))}
    except catalog.CatalogError as exc:
        raise _catalog_error(exc) from exc


@router.get("/meta-catalog/pending/{nonce}")
async def pending_meta_catalogs(
    nonce: Annotated[str, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
) -> list[dict[str, Any]]:
    """The catalogues to choose from after logging in (no token)."""
    try:
        return await catalog_login.pending_catalogs(account_id=_account_id(ctx), nonce=nonce)
    except catalog.CatalogError as exc:
        raise _catalog_error(exc) from exc


@router.post("/meta-catalog/pending/{nonce}/{catalog_id}")
async def connect_pending_meta_catalog(
    nonce: Annotated[str, Path()],
    catalog_id: Annotated[str, Path()],
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    try:
        hook = await catalog_login.connect_pending(
            session, account_id=_account_id(ctx), nonce=nonce, catalog_id=catalog_id
        )
    except catalog.CatalogError as exc:
        raise _catalog_error(exc) from exc
    return catalog.present_link(hook)


@router.post("/meta-catalog/sync")
async def sync_meta_catalog(
    ctx: Annotated[AccountContext, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """Send the products now; waits a few seconds for Meta's validation."""
    try:
        result = await catalog.sync(session, _account_id(ctx))
    except catalog.CatalogError as exc:
        raise _catalog_error(exc) from exc
    return {
        **catalog.present_link(await catalog.get_link(session, _account_id(ctx))),
        "result": result.as_dict(),
    }


# ---------------------------------------------------------------------------
# Quotes (presupuestos)
# ---------------------------------------------------------------------------
async def _quote(session: AsyncSession, ctx: AccountContext, quote_id: int):
    row = await quo.get_quote(session, account_id=_account_id(ctx), quote_id=quote_id)
    if row is None:
        raise ChatwootHTTPException(status_code=404, detail=_NOT_FOUND)
    return row


@router.get("/quotes")
async def index_quotes(
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
    opportunity_id: int | None = None,
    contact_id: int | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    rows = await quo.list_quotes(
        session,
        account_id=_account_id(ctx),
        opportunity_id=opportunity_id,
        contact_id=contact_id,
        status=status,
    )
    return await quo.present_quotes(session, rows)


@router.post("/quotes")
async def create_quote(
    body: QuoteBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await quo.save_quote(
        session,
        account_id=_account_id(ctx),
        quote=None,
        payload=body.model_dump(exclude_unset=True),
        user_id=ctx.user.id,
    )
    return (await quo.present_quotes(session, [row]))[0]


@router.get("/quotes/{quote_id}")
async def show_quote(
    quote_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    return (await quo.present_quotes(session, [await _quote(session, ctx, quote_id)]))[0]


@router.patch("/quotes/{quote_id}")
async def update_quote(
    quote_id: Annotated[int, Path()],
    body: QuoteBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    row = await quo.save_quote(
        session,
        account_id=_account_id(ctx),
        quote=await _quote(session, ctx, quote_id),
        payload=body.model_dump(exclude_unset=True),
    )
    return (await quo.present_quotes(session, [row]))[0]


@router.post("/quotes/{quote_id}/send")
async def send_quote(
    quote_id: Annotated[int, Path()],
    body: QuoteSendBody,
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    from app.domains.conversations.router import _load_conversation_by_display_id

    quote = await _quote(session, ctx, quote_id)
    # Only a conversation this person may see.
    conversation = await _load_conversation_by_display_id(
        session, ctx=ctx, display_id=body.conversation_display_id
    )
    message = await quo.send_quote(
        session,
        quote=quote,
        conversation=conversation,
        user_id=ctx.user.id,
        locale=body.locale,
    )
    return {
        "message_id": message.id,
        "quote": (await quo.present_quotes(session, [quote]))[0],
    }


@router.delete("/quotes/{quote_id}")
async def destroy_quote(
    quote_id: Annotated[int, Path()],
    ctx: Annotated[AccountContext, Depends(account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    await quo.delete_quote(session, quote=await _quote(session, ctx, quote_id))
    return {"ok": True}


__all__ = ["router"]
