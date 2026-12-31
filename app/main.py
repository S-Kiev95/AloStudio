from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, Request
from fastmcp.utilities.lifespan import combine_lifespans
from starlette.routing import Route

from app.api.client_errors import router as client_errors_router
from app.api.health import router as health_router
from app.core.cable import router as cable_router
from app.core.config import get_settings
from app.core.db import dispose_engine
from app.core.error_tracking import init_error_tracking
from app.core.errors import ChatwootHTTPException, chatwoot_http_exception_handler
from app.core.logging import configure_logging, get_logger
from app.domains.accounts.router import router as accounts_router
from app.domains.agent.router import router as agent_router
from app.domains.agent_bots.router import (
    inbox_set_agent_bot_router,
)
from app.domains.agent_bots.router import (
    router as agent_bots_router,
)
from app.domains.ai_agent.router import all_to_ai_router
from app.domains.ai_agent.router import router as ai_agent_router
from app.domains.appointments.router import router as appointments_router
from app.domains.assignment_policies.router import (
    inbox_router as inbox_assignment_policy_router,
)
from app.domains.assignment_policies.router import (
    router as assignment_policies_router,
)
from app.domains.auth.google import router as auth_google_router
from app.domains.auth.router import resend_confirmation_router
from app.domains.auth.router import router as auth_router
from app.domains.auth.sso import router as auth_sso_router
from app.domains.automation.router import router as automation_rules_router
from app.domains.billing.router import public_router as billing_public_router
from app.domains.billing.router import router as billing_router
from app.domains.billing.router import webhook_router as billing_webhook_router
from app.domains.bulk_actions.router import router as bulk_actions_router
from app.domains.calls.router import router as calls_router
from app.domains.campaigns.router import router as campaigns_router
from app.domains.canned_responses.router import router as canned_responses_router
from app.domains.closing.router import router as closing_router
from app.domains.complaints.router import router as complaints_router
from app.domains.contacts.router import actions_router as contact_actions_router
from app.domains.contacts.router import router as contacts_router
from app.domains.conversations.attachments_router import (
    public_router as public_attachments_router,
)
from app.domains.conversations.attachments_router import (
    router as attachments_router,
)
from app.domains.conversations.router import messages_router as conversations_messages_router
from app.domains.conversations.router import (
    participants_router as conversations_participants_router,
)
from app.domains.conversations.router import router as conversations_router
from app.domains.conversations.search_router import router as message_search_router
from app.domains.conversions.router import router as conversions_router
from app.domains.crm.router import router as crm_router
from app.domains.csat.public_router import router as csat_public_router
from app.domains.csat.router import router as csat_router
from app.domains.custom_attributes.router import router as custom_attributes_router
from app.domains.custom_views.router import router as custom_views_router
from app.domains.data_export.router import router as data_export_router
from app.domains.data_graph.router import router as data_graph_router
from app.domains.decisions.router import router as decisions_router
from app.domains.email.signatures_router import router as email_signatures_router
from app.domains.email.templates_router import router as email_templates_router
from app.domains.facebook.connect_router import router as facebook_connect_router
from app.domains.facebook.router import router as facebook_webhook_router
from app.domains.flows.router import router as flows_router
from app.domains.forecasts.router import router as forecasts_router
from app.domains.forms.router import router as forms_router
from app.domains.gmail_mcp.router import router as gmail_mcp_router
from app.domains.google_calendar.router import router as google_calendar_router
from app.domains.guardian.router import router as guardian_router
from app.domains.handoff.router import router as handoff_router
from app.domains.help_assistant.router import router as help_assistant_router
from app.domains.inboxes.router import inbox_members_router
from app.domains.inboxes.router import router as inboxes_router
from app.domains.instagram.autoreply_router import (
    router as instagram_autoreply_router,
)
from app.domains.instagram.comments_router import router as instagram_comments_router
from app.domains.instagram.connect_router import (
    callback_router as instagram_oauth_callback_router,
)
from app.domains.instagram.connect_router import (
    router as instagram_connect_router,
)
from app.domains.instagram.products import router as instagram_products_router
from app.domains.instagram.profile import router as instagram_profile_router
from app.domains.instagram.publishing_router import router as instagram_publishing_router
from app.domains.instagram.router import router as instagram_webhook_router
from app.domains.instagram.web_form import public_router as instagram_form_public_router
from app.domains.instagram.web_form import router as instagram_form_router
from app.domains.installation.router import router as installation_router
from app.domains.integrations.router import router as integrations_router
from app.domains.knowledge.router import router as knowledge_router
from app.domains.labels.router import router as labels_router
from app.domains.lifecycle.router import router as lifecycle_router
from app.domains.macros.router import router as macros_router
from app.domains.media_library.router import router as media_library_router
from app.domains.notifications.router import (
    router as notifications_router,
)
from app.domains.notifications.router import (
    settings_router as notification_settings_router,
)
from app.domains.notifications.subscriptions_router import (
    router as notification_subscriptions_router,
)
from app.domains.oauth.router import apps_router as oauth_apps_router
from app.domains.oauth.router import authorizations_router as oauth_authorizations_router
from app.domains.oauth.router import consent_router as oauth_consent_router
from app.domains.oauth.router import protocol_router as oauth_protocol_router
from app.domains.polls.router import router as polls_router
from app.domains.portals.public_router import public_router as portals_public_router
from app.domains.portals.router import router as portals_router
from app.domains.products.router import router as products_router
from app.domains.publishing.router import (
    callback_router as publishing_oauth_callback_router,
)
from app.domains.publishing.router import router as publishing_router
from app.domains.raffles.router import router as raffles_router
from app.domains.reporting.router import (
    live_reports_router,
    summary_reports_router,
)
from app.domains.reporting.router import (
    router as reports_router,
)
from app.domains.scheduled_messages.router import router as scheduled_messages_router
from app.domains.sms_bandwidth.router import router as bandwidth_webhook_router
from app.domains.teams.router import router as teams_router
from app.domains.teams.router import team_members_router
from app.domains.telegram.router import router as telegram_webhook_router
from app.domains.twilio.router import router as twilio_webhook_router
from app.domains.uploads.email_assets_router import router as email_assets_router
from app.domains.uploads.public_router import router as public_media_router
from app.domains.uploads.public_router import (
    verification_router as public_media_verification_router,
)
from app.domains.uploads.router import router as uploads_router
from app.domains.usage.router import router as usage_router
from app.domains.users.router import avatars_router
from app.domains.users.router import router as profile_router
from app.domains.web_widget.router import router as web_widget_router
from app.domains.webhooks.router import router as outbound_webhooks_router
from app.domains.whatsapp.business_router import (
    router as whatsapp_business_router,
)
from app.domains.whatsapp.catalog_router import router as whatsapp_catalog_router
from app.domains.whatsapp.embedded_signup_router import (
    router as whatsapp_embedded_signup_router,
)
from app.domains.whatsapp.router import router as whatsapp_webhook_router
from app.domains.whatsapp.templates_router import (
    router as whatsapp_templates_router,
)
from app.domains.working_hours.router import (
    inbox_router as working_hours_inbox_router,
)
from app.domains.working_hours.router import (
    single_router as working_hours_single_router,
)
from app.domains.writing_assist.router import router as writing_assist_router
from app.mcp.http import MCP_PATH
from app.mcp.http import build_http_app as build_mcp_http_app
from app.mcp.router import external_agents_router
from app.mcp.router import router as mcp_tokens_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    log = get_logger("app.lifespan")
    # Settings stored in the database override the environment. Load them
    # before anything reads config, and never let a database that isn't
    # up yet stop the app from booting — an installation with no configs
    # at all is the normal starting state.
    try:
        from app.core.db import get_session_factory
        from app.domains.installation.service import apply_overlay

        async with get_session_factory()() as session:
            overlay = await apply_overlay(session)
        log.info("installation_config.loaded", count=len(overlay))
    except Exception as exc:  # noqa: BLE001 — boot must not depend on this
        log.warning("installation_config.load_failed", error=type(exc).__name__)

    settings = get_settings()
    log.info("startup", env=settings.app_env)
    app.state.started_at = datetime.now(UTC)
    try:
        yield
    finally:
        from app.core.after_commit import drain
        from app.mcp.context import dispose_mcp_engines

        await drain()
        await dispose_mcp_engines()
        await dispose_engine()
        # The realtime broadcaster's underlying ``redis.asyncio.Redis``
        # client is bound to the event loop active at first-use. Our
        # per-test fixture spins up a new loop each time, so we must
        # close+forget the singleton here to avoid "Future attached to
        # a different loop" on the next test.
        from app.core.realtime import reset_broadcaster

        await reset_broadcaster()
        log.info("shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    init_error_tracking("backend")
    # The MCP server is served by this same app at /mcp (app.mcp.http); its
    # session manager starts and stops with our lifespan.
    mcp_http_app = build_mcp_http_app()
    app = FastAPI(
        title=settings.app_name,
        version="0.0.1",
        lifespan=combine_lifespans(lifespan, mcp_http_app.lifespan),
        # The API's own docs are for developing; /docs and /redoc go with it.
        openapi_url="/openapi.json" if settings.app_env in ("local", "test") else None,
    )
    # Controllers raise ChatwootHTTPException for error envelopes that
    # must match the Ruby ``render json: {...}`` body byte-for-byte —
    # i.e. unwrapped (no FastAPI ``"detail"`` key). See the docstring
    # on the marker class for context.
    app.add_exception_handler(
        ChatwootHTTPException,
        chatwoot_http_exception_handler,  # type: ignore[arg-type]
    )
    # Request-id middleware (Phase 10.3) — reads/mints ``X-Request-Id``
    # and binds it onto the structured-log context so every log entry
    # carries the correlation id. Mirrors Rails'
    # ``ActionDispatch::RequestId``.
    from app.core.middleware import BodyLimitMiddleware, RequestIdMiddleware

    app.add_middleware(BodyLimitMiddleware)
    app.add_middleware(RequestIdMiddleware)
    if settings.app_env != "test":
        # Ajustes → Instalación saved in another uvicorn worker (tests
        # set their own settings).
        from app.domains.installation.service import keep_fresh

        @app.middleware("http")
        async def _fresh_installation_config(request: Request, call_next: Any) -> Any:
            await keep_fresh()
            return await call_next(request)

    app.include_router(health_router)
    app.include_router(client_errors_router)
    app.include_router(accounts_router)
    app.include_router(auth_router)
    # SSO bridge from Postiz (own extension, not a Chatwoot mirror).
    # ``POST /auth/sso`` exchanges a Postiz-minted HS256 JWT for a devise
    # session; disabled (404) unless SSO_SHARED_SECRET is set.
    app.include_router(auth_sso_router)
    app.include_router(auth_google_router)
    app.include_router(resend_confirmation_router)
    app.include_router(profile_router)
    app.include_router(avatars_router)
    app.include_router(inboxes_router)
    app.include_router(inbox_members_router)
    app.include_router(teams_router)
    app.include_router(team_members_router)
    app.include_router(contacts_router)
    app.include_router(contact_actions_router)
    app.include_router(conversations_router)
    app.include_router(conversations_messages_router)
    # Conversation participants — the agent "watcher" set (show/create/
    # update/destroy). A participant must be an assignable agent of the
    # conversation's inbox (inbox member or account admin).
    app.include_router(conversations_participants_router)
    # F8: search by message, with the hit highlighted and a way to jump to it.
    app.include_router(message_search_router)
    app.include_router(bulk_actions_router)
    app.include_router(custom_attributes_router)
    # Saved views (``custom_filters``). Per-user named filter-DSL views;
    # any account member manages their own. Backs the conversation list's
    # "save this filter" affordance.
    app.include_router(custom_views_router)
    # Attachment uploads — mint a pre-signed direct-upload URL (MinIO/S3)
    # the dashboard composer PUTs the file to before sending the message.
    app.include_router(uploads_router)
    # Label CRUD (Phase 6.1). admin-only on writes; admin OR agent on
    # index. The Label model + ConversationLabel join landed in 4a so
    # ``update_labels`` could write through them — 6.1 promotes them
    # to a first-class CRUD surface and adds the rename cascade.
    app.include_router(labels_router)
    # CannedResponse CRUD (Phase 6.x). ``/short_code`` reply snippets any
    # account member manages; ``?search=`` ranks short_code prefix > substring
    # > content substring. Backs the composer's ``/`` quick-insert.
    app.include_router(canned_responses_router)
    # MCP token admin CRUD (own extension, not a Chatwoot mirror).
    # Account-scoped Bearer tokens consumed by the MCP server for AI
    # agents; this is the dashboard side admins use to manage them.
    app.include_router(mcp_tokens_router)
    app.include_router(external_agents_router)
    # OAuth 2.0 (AloStudio as authorization server): an account's apps,
    # each user's approved apps, the consent, and the endpoints the apps
    # call (token, revoke, discovery). The tokens work on /mcp.
    app.include_router(oauth_apps_router)
    app.include_router(oauth_authorizations_router)
    app.include_router(oauth_consent_router)
    app.include_router(oauth_protocol_router)
    # Macro CRUD + execute (Phase 6.2). Personal vs global visibility,
    # author/admin policy gates, ``POST /macros/:id/execute`` runs the
    # action plan against a given set of conversation_ids.
    app.include_router(macros_router)
    # AutomationRule CRUD + clone (Phase 6.3). Admin-only. The actual
    # listener wiring (which dispatcher event_name fires which rule)
    # lands in 6.4 — for now the model + condition evaluator + action
    # executor are exposed as a runnable surface that the listener can
    # plug into without further refactoring.
    app.include_router(automation_rules_router)
    # CSAT survey dashboard + public submit (Phase 6.5).
    # Dashboard: index + metrics (admin OR agent).
    # Public:    show + submit, keyed on the conversation UUID.
    app.include_router(csat_router)
    app.include_router(csat_public_router)
    # V2 reports surface (Phase 7.2-7.5). admin OR agent. Summary
    # cards, timeseries, live conversation metrics, per-entity summaries.
    app.include_router(reports_router)
    app.include_router(live_reports_router)
    app.include_router(summary_reports_router)
    # AgentBot CRUD (Phase 8.1). admin OR agent on read; admin-only on
    # writes + reset_secret. The inbox-side attach/detach lives under
    # ``/inboxes/{iid}/set_agent_bot`` per Chatwoot's member action.
    app.include_router(agent_bots_router)
    app.include_router(inbox_set_agent_bot_router)
    # Outbound Webhook CRUD (Phase 8.3). admin-only. Listener auto-
    # delivers subscribed events to each row's URL.
    app.include_router(outbound_webhooks_router)
    # Integration hooks scaffold (Phase 8.4). admin OR agent on read;
    # admin-only on writes. Per-vendor adapters (Slack/Dialogflow/etc.)
    # defer to vendor-specific follow-up commits.
    app.include_router(integrations_router)
    # Working hours (Phase 9.1). admin-only. Bulk schedule update
    # under the inbox + single-row update at the account level.
    # Powers Phase 7's value_in_business_hours math.
    app.include_router(working_hours_single_router)
    app.include_router(working_hours_inbox_router)
    # Help Center (Phase 9.3). admin-only. Portal + Category + Article
    # CRUD.
    app.include_router(portals_router)
    # Public Help Center surface (Phase 10.2) — no auth, slug-keyed,
    # only published articles surface.
    app.include_router(portals_public_router)
    # Campaigns (Phase 9.4). admin-only. CRUD only — scheduler runtime
    # (one_off fire on scheduled_at + ongoing widget triggers) defers
    # to Phase 10 hardening.
    app.include_router(campaigns_router)
    # Public widget surface (Phase 5a). Lives under ``/api/v1/widget``
    # — no devise auth, just the website_token + JWT scheme.
    app.include_router(web_widget_router)
    # WhatsApp webhook surface (Phase 5c). ``/webhooks/whatsapp/*``
    # — verify-token handshake (GET) + payload receive (POST). Auth
    # is per-channel via ``provider_config['webhook_verify_token']``.
    app.include_router(whatsapp_webhook_router)
    app.include_router(billing_router)
    app.include_router(billing_public_router)
    app.include_router(billing_webhook_router)
    # WhatsApp template listing + sync — the campaign composer picks an
    # approved template + fills its {{n}} variables.
    app.include_router(whatsapp_templates_router)
    # WhatsApp Embedded Signup (F2): a client connects its own number.
    app.include_router(whatsapp_embedded_signup_router)
    app.include_router(whatsapp_business_router)
    app.include_router(whatsapp_catalog_router)
    app.include_router(usage_router)
    app.include_router(forecasts_router)
    # Facebook Messenger webhook (Phase 5d). ``/webhooks/fb_messenger``
    # — installation-wide verify token via ``settings.fb_verify_token``
    # (env var FB_VERIFY_TOKEN), single endpoint shared across every
    # FB page.
    app.include_router(facebook_webhook_router)
    app.include_router(facebook_connect_router)
    # Instagram DM webhook (Phase 5e). ``/webhooks/instagram`` —
    # installation-wide verify token via ``settings.ig_verify_token``
    # (env IG_VERIFY_TOKEN). Body must carry ``object: instagram``.
    app.include_router(instagram_webhook_router)
    # Instagram publishing surface (feat/instagram-graph I.2). admin-only.
    # Create/list/show posts; scheduling via ``scheduled_for``.
    app.include_router(instagram_publishing_router)
    # Instagram comment moderation (feat/instagram-graph I.7). admin-only.
    # List/post/reply/hide/delete comments on owned media.
    app.include_router(email_templates_router)
    app.include_router(email_signatures_router)
    app.include_router(installation_router)
    app.include_router(guardian_router)
    app.include_router(instagram_comments_router)
    # Comment auto-reply config + prepared-answer library. admin-only.
    app.include_router(instagram_autoreply_router)
    # Instagram connection (feat/instagram-graph I.10). admin-only.
    # Manual/advanced connect (paste token) + channel capability view +
    # OAuth start. The OAuth callback is account-less (state-authed).
    app.include_router(instagram_connect_router)
    app.include_router(instagram_profile_router)
    app.include_router(instagram_products_router)
    app.include_router(instagram_form_router)
    app.include_router(instagram_form_public_router)
    app.include_router(instagram_oauth_callback_router)
    # Product catalogue (feat/instagram-graph I.11). Account-scoped CRUD;
    # posts/stories link to products for AI/CRM context.
    app.include_router(products_router)
    app.include_router(appointments_router)
    # Sales pipeline: pipelines, stages, opportunities (F11).
    app.include_router(crm_router)
    # Voice calls: WhatsApp calls answered from the browser (F7).
    app.include_router(calls_router)
    # Decisions about conversations, in shadow mode (F10).
    app.include_router(decisions_router)
    # Why conversations close: categories and notes (F17).
    app.include_router(closing_router)
    app.include_router(complaints_router)
    # Each agent's Agenda in their Google Calendar (F17).
    app.include_router(google_calendar_router)
    # The company's Gmail for the Agent, through Google's MCP (F24).
    app.include_router(gmail_mcp_router)
    # F12, the data graph: how contacts, products, campaigns… are related.
    app.include_router(data_graph_router)
    # The Ayuda button: a local model that guides through AloStudio.
    app.include_router(help_assistant_router)
    # The composer's AI button: rewrite the draft, summarize the chat (F17).
    app.include_router(writing_assist_router)
    # Ad conversations that became leads or sales, reported to Meta (F17).
    app.include_router(conversions_router)
    # Where each contact stands, from new lead to customer (F17).
    app.include_router(lifecycle_router)
    # Who takes a handed-off conversation: chat, label, inbox or account
    # (agente-ia, paso 2a).
    app.include_router(handoff_router)
    app.include_router(knowledge_router)
    # An account's data in a ZIP (F19, multitenant paso 5).
    app.include_router(data_export_router)
    app.include_router(ai_agent_router)
    app.include_router(all_to_ai_router)
    # Messages scheduled in a conversation, sent at their time (F5).
    app.include_router(scheduled_messages_router)
    app.include_router(polls_router)
    app.include_router(flows_router)
    app.include_router(raffles_router)
    app.include_router(forms_router)
    # Multi-network publishing: one publication, many channels, each
    # published by its network adapter.
    app.include_router(publishing_router)
    app.include_router(publishing_oauth_callback_router)
    # Agent chat: an AI that drafts and schedules publications through the
    # publishing MCP tools, every write confirmed by the user.
    app.include_router(agent_router)
    # Account media library, reused by publications.
    app.include_router(media_library_router)
    # Twilio SMS webhook (Phase 5f). ``/twilio/callback`` —
    # form-encoded payload, channel resolved by MessagingServiceSid
    # then (AccountSid, To). Twilio's WhatsApp medium ships in 5f.6.
    app.include_router(twilio_webhook_router)
    # Bandwidth SMS webhook (Phase 5f). ``/webhooks/sms/{phone}`` —
    # JSON array payload, channel resolved by URL phone.
    app.include_router(bandwidth_webhook_router)
    # Telegram webhook (Phase 5g). ``/webhooks/telegram/{bot_token}``
    # — bot token in URL path acts as the credential, no verify-token
    # handshake. Body is a JSON Bot API Update object.
    app.include_router(telegram_webhook_router)
    # In-app notifications inbox (v2.5). Per-user rows produced by the
    # listener on CONVERSATION_CREATED / ASSIGNEE_CHANGED /
    # MESSAGE_CREATED; the bell badge polls /unread_count and the
    # cable channel emits notification.created for live updates.
    app.include_router(notifications_router)
    app.include_router(notification_settings_router)
    # Web-push subscriptions (RFC 8291) — the current user's browser push
    # endpoints + the VAPID public key the browser subscribes with.
    app.include_router(notification_subscriptions_router)
    # Assignment policies (auto-assignment config). admin-only CRUD +
    # the singular per-inbox link (one policy per inbox). Runtime
    # enforcement of the fair-distribution cap is a follow-up stage.
    app.include_router(assignment_policies_router)
    app.include_router(inbox_assignment_policy_router)
    # Authenticated media proxy — serves stored attachment bytes to the
    # dashboard (the object store is internal-only).
    app.include_router(attachments_router)
    # Signed, unauthenticated media links — Meta downloads outbound
    # attachments from its own side, so it can't use the proxy above.
    app.include_router(public_attachments_router)
    # Signed public links for post media — Meta fetches image_url/video_url
    # itself at publish time, which may be days after a scheduled upload.
    app.include_router(email_assets_router)
    app.include_router(public_media_router)
    app.include_router(public_media_verification_router)
    # ActionCable-compatible WebSocket endpoint (Phase 4b.2). Mounted
    # last so HTTP routes take precedence in any path-overlap edge.
    app.include_router(cable_router)
    # MCP over HTTP at exactly /mcp: a Mount would answer a POST to /mcp
    # with a 307 to /mcp/, which MCP clients do not follow.
    app.router.routes.append(Route(MCP_PATH, endpoint=mcp_http_app))
    return app


app = create_app()
