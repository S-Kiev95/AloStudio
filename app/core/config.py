from collections.abc import Mapping
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # ``.env.local`` is layered AFTER ``.env`` so machine-local
        # secrets (Meta app credentials, etc.) override the committed
        # defaults without ever being checked in. pydantic-settings
        # applies later files with higher precedence.
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- core
    app_env: Literal["local", "test", "staging", "prod"] = "local"
    app_name: str = "alostudio"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    secret_key: str = Field(min_length=16)
    # GlitchTip (Sentry-compatible) project DSN. Empty: errors are only logged.
    sentry_dsn: str = ""

    # --- db
    database_url: str
    database_url_sync: str

    # --- redis
    redis_url: str
    arq_redis_url: str

    # --- auth
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_seconds: int = 3600
    jwt_refresh_ttl_seconds: int = 60 * 60 * 24 * 30

    # --- SSO (Postiz bridge)
    # HS256 shared secret for ``POST /auth/sso`` tokens minted by Postiz.
    # Deliberately distinct from ``secret_key`` (which signs AloStudio's own
    # tokens) so a leak of one can't forge the other. Empty = the endpoint
    # answers 404 (feature off, fail closed). MUST match the secret Postiz
    # signs with.
    sso_shared_secret: str = ""
    # Sign in with Google (only for invited users): a Google Cloud OAuth
    # client; the optional domain limits it to one Google Workspace.
    google_client_id: str = ""
    google_client_secret: str = ""
    google_allowed_domain: str = ""
    # Gmail for the Agent (F24): the Google OAuth client, marked as one for
    # an AI agent, that reaches Google's Gmail MCP server. Apart from the one
    # above, which Google doesn't let in there.
    gmail_mcp_client_id: str = ""
    gmail_mcp_client_secret: str = ""

    # --- mail
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_tls: bool = False
    mail_from: str = "noreply@alostudio.local"

    # Public origin of the dashboard — used to build links inside
    # transactional emails (password reset, agent invitations). Override
    # in production via env (``APP_BASE_URL=https://app.midominio.com``).
    app_base_url: str = "http://localhost:3000"

    # --- integrations OAuth (Connect flow)
    # OAuth-based integration apps (Slack, Linear) are only "connectable"
    # when their client id is configured; the dashboard hides the Connect
    # link otherwise. Secrets + the callback token-exchange land with each
    # vendor's follow-up.
    slack_client_id: str | None = None
    linear_client_id: str | None = None

    # --- OpenAI (Help Center embedding search — Captain-style)
    # When ``openai_api_key`` is set, Help-Center article search switches
    # from ILIKE to semantic vector search: on save an article is expanded
    # into search terms by the chat model, each term is embedded, and the
    # public search embeds the query and does cosine nearest-neighbour.
    # Empty key → the feature is off and search falls back to ILIKE.
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com"
    # 1536-dim; must match the ``vector(1536)`` column. Mirrors Chatwoot's
    # ``LlmConstants::DEFAULT_EMBEDDING_MODEL``.
    openai_embedding_model: str = "text-embedding-3-small"
    # Chat model used to expand an article into diverse search terms.
    openai_chat_model: str = "gpt-4o"
    # Model behind the agent chat (``app.domains.agent``): it calls the
    # publishing MCP tools, so it has to be good at function calling.
    openai_agent_model: str = "gpt-5.4-mini"
    # AI help while writing (F17): the composer's AI button rewrites the
    # agent's draft and summarizes the conversation with the agent model.
    # Off until the operator turns it on, since every use costs money.
    ai_writing_assist_enabled: bool = False
    # F12, the code graph: the ``graph.json`` Graphify builds
    # (``graphify extract . --code-only``) and its CLI, which answers the
    # MCP's ``code_graph_*`` tools (super admin only). Relative to the repo.
    code_graph_path: str = "graphify-out/graph.json"
    graphify_bin: str = "graphify"
    # A small model on this server (llama.cpp's llama-server, OpenAI-style
    # API), for the help assistant: free, nothing leaves the server. Empty
    # → off. ``local_llm_model`` only names it in the logs.
    local_llm_url: str = ""
    local_llm_model: str = ""
    # With a key, ``local_llm_url`` is a free hosted API instead (Groq:
    # https://api.groq.com/openai, NVIDIA NIM: https://integrate.api.nvidia.com)
    # and ``local_llm_model`` is required. The fallback provider answers when
    # the main one refuses (rate limit, error).
    local_llm_api_key: str = ""
    local_llm_fallback_url: str = ""
    local_llm_fallback_api_key: str = ""
    local_llm_fallback_model: str = ""

    # --- local embeddings (EmbeddingGemma 2, F9)
    # Base URL of the embeddings service (``app.embeddings_service``), a
    # separate process that holds the model so neither the API nor the
    # worker pays its ~2 GB. Empty → the local model is off and only OpenAI
    # (if configured) is used. Measurements: docs/experimentos/embeddinggemma.md.
    embeddings_service_url: str = ""
    embeddings_service_timeout: float = 15.0
    # What a person typed in a search (``task=query``): they are waiting, and
    # every such search already falls back to plain text. Short, so a busy
    # service (a worker batch holds the model for a few seconds) costs a few
    # seconds instead of 15 (audit of 2026-11-26, H4).
    embeddings_service_query_timeout: float = 4.0

    # --- forecasts (F18, TimesFM 2.5)
    # Python of the separate environment with torch and timesfm
    # (``.venv-forecast``, installed by ops/forecast/instalar.sh). The worker
    # runs it at night as a child process that loads the model (~2 GB),
    # predicts and exits. Empty → no forecasts: the panel shows only the past.
    forecast_python: str = ""
    forecast_threads: int = 2
    forecast_timeout_seconds: float = 1800.0
    # The days of an account that set no time zone and whose inboxes are all
    # on UTC (CTC, for one): their days are the installation's.
    forecast_default_timezone: str = "UTC"

    # --- voice-note transcription (F8)
    # Read by the transcription worker only (``arq app.workers.transcription
    # .WorkerSettings``, dependency group ``transcription``); without that
    # worker running nothing is transcribed. Measured on the VPS
    # (docs/operacion/transcripcion.md): large-v3-turbo, int8, greedy, ~0.7x
    # real time on 4 threads, 1.7 GB while loaded.
    transcription_model: str = "large-v3-turbo"
    transcription_threads: int = 4
    # Which model answers when an account has no override in
    # ``accounts.internal_attributes["embedding_read_model"]``. While both
    # providers are configured, every save writes both vectors, so flipping
    # this (or the per-account override) back is the rollback.
    embedding_read_model: Literal["openai", "gemma"] = "openai"
    # Shadow mode: also run the model that is *not* answering and log where
    # the two disagree. Never changes what is published.
    embedding_shadow: bool = False

    # --- web push (VAPID)
    # Generate a keypair once with ``app.core.webpush.generate_vapid_keys()``
    # and set these via env. Empty ``vapid_private_key`` disables web-push
    # delivery (the send task no-ops and the frontend hides the toggle).
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:ops@alostudio.local"

    # --- storage
    storage_backend: Literal["s3", "local"] = "s3"
    s3_endpoint_url: str = "http://localhost:9100"
    s3_region: str = "us-east-1"
    s3_bucket: str = "alostudio"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"

    # --- parity reference
    chatwoot_ref_base_url: str = "http://localhost:3001"
    chatwoot_ref_api_access_token: str = ""
    chatwoot_ref_admin_email: str = "admin@alostudio.local"
    chatwoot_ref_admin_password: str = "Password123!"

    # --- channels: Facebook Messenger (Phase 5d)
    # Mirrors Rails' ``FB_VERIFY_TOKEN`` env var. Set this to the same
    # value Meta has in the page's webhook subscription so the GET
    # handshake matches. Empty = no Facebook channel will accept the
    # verification (intentional — fail closed).
    fb_verify_token: str = ""
    # Graph API version Meta accepts for ``/me/messages`` calls. Bump
    # in lock-step with what the Chatwoot reference uses so a real
    # Meta-side validation passes against the same schema.
    facebook_api_version: str = "v17.0"

    # --- channels: Instagram DM (Phase 5e)
    # Mirrors Rails' ``IG_VERIFY_TOKEN`` / ``INSTAGRAM_VERIFY_TOKEN``
    # env vars (Chatwoot reads either; we ship one canonical name).
    # Same fail-closed behaviour as ``fb_verify_token``.
    ig_verify_token: str = ""

    # --- Instagram Graph publishing (feat/instagram-graph)
    # App-level credentials from the Meta Developer Dashboard. The
    # per-account Page access token + IG Business Account id live on
    # the ``channel_instagram`` row (Phase 5e), NOT here — these are
    # only the app identity used for the OAuth code exchange (I.10) +
    # the X-Hub-Signature-256 webhook verification (I.8).
    #
    # Loaded from ``.env.local`` (gitignored). Empty defaults keep the
    # app bootable without them; the publishing endpoints fail closed
    # with a clear error when unset.
    meta_app_id: str = ""
    meta_app_secret: str = ""
    # The user keeps a separate secret for the FB-Login app variant
    # ("login" app) distinct from the main app secret. Optional.
    meta_app_secret_login: str = ""
    # Graph API version pinned for all Instagram publishing calls.
    # Verified current-stable in the feat/instagram-graph research
    # (see PLAN.instagram-graph.md). Bump deliberately.
    meta_graph_api_version: str = "v23.0"
    # HMAC verification of inbound IG webhooks (I.8).
    # SECURITY: leave this ON in production. With it OFF, anyone who
    # learns the webhook URL can POST forged Instagram events that the
    # receiver will process. ``.env.example`` ships it as ``true`` so
    # fresh deployments are secure by default; the *code* default is
    # ``False`` only for backward-compat with the original unsigned
    # Phase 5e DM mirror (whose tests POST unsigned payloads). When ON,
    # the ``X-Hub-Signature-256`` header must validate against
    # ``meta_app_secret`` or the POST 401s (fails closed if unset).
    meta_verify_webhook_signature: bool = False
    # WhatsApp call recording and transcription (F7). Off unless the
    # installation's operator turns it on: recording people has legal weight,
    # so an account admin can only use it once the operator allowed it.
    call_recording_allowed: bool = False
    # AI summary of each transcribed call (F17), written into the call's
    # bubble. Off until the operator turns it on: it spends AI credits.
    ai_call_summary_enabled: bool = False
    # Voice AI for calls (F7 paso 3): Gemini Live or Meta's Muse, by the
    # name in ``voice_ai_model``, behind the voice process
    # (``python -m app.voice``), which listens on ``voice_service_url``
    # (localhost) and only takes requests carrying ``voice_service_token``.
    # No key for that model or no URL: the AI never answers and calls ring
    # as always.
    gemini_api_key: str = ""
    meta_ai_api_key: str = ""
    voice_ai_model: str = "gemini-3.8-live"
    voice_service_url: str = ""
    voice_service_token: str = ""
    # The public token of the website chat (F22) our own landing page shows;
    # empty, the landing has none.
    landing_chat_token: str = ""
    # Vigilante's Guardian (PLAN.vigilante.md, etapa 3a): a daily read-only
    # report of the server, from the observability stack on the same host,
    # summarized by Gemini with ``gemini_api_key``. Off until turned on.
    guardian_enabled: bool = False
    guardian_prometheus_url: str = "http://127.0.0.1:9090"
    guardian_loki_url: str = "http://127.0.0.1:3100"
    # The backup script's log (``ops/respaldo``), when the server has one.
    guardian_backup_log: str = ""
    guardian_model: str = "gemini-flash-latest"
    # The daily report also goes to this Telegram chat when both are set
    # (ops/observabilidad/cargar-telegram.sh writes them).
    guardian_telegram_bot_token: str = ""
    guardian_telegram_chat_id: str = ""
    # Etapa 4: actions from Telegram, each confirmed by the owner. Off
    # until set; the restore test needs the script's path on the server.
    guardian_actions_enabled: bool = False
    guardian_restore_test_script: str = ""
    # Decisions service (F10): intent, sentiment, urgency and team of each
    # conversation. TypeSafe's Jev today; a local Laya later answers the same
    # ``POST /v1/systemone``, so switching is changing these three.
    decisions_api_url: str = "https://api.typesafe.ai"
    decisions_api_key: str = ""
    decisions_model: str = "jev-latest"
    # Anonymous ``POST /api/v1/accounts``. OFF by default: when on, anyone
    # who can reach the URL gets a confirmed account and an administrator
    # session — no captcha, no email check. The operator turns it on from
    # Ajustes → Instalación if the deployment really is self-serve.
    enable_account_signup: bool = False
    # F2 multitenant (branch ``feat/multitenant``): one installation, many
    # client accounts. When on, Meta channels (WhatsApp, Instagram,
    # Facebook) are connected only through Embedded Signup / OAuth, never
    # typed in by hand; the installation settings need a super admin; and
    # signup confirms the email before the account can sign in. Off for a
    # dedicated install such as CTC's. Environment only: it is a property
    # of the deployment, not something to toggle from the dashboard.
    multitenant: bool = False
    # WhatsApp Embedded Signup: the "Facebook Login for Business"
    # configuration that opens the WhatsApp onboarding popup.
    whatsapp_embedded_signup_config_id: str = ""
    # Verify token of the app-level WhatsApp webhook (``/webhooks/whatsapp``),
    # where Embedded Signup points every connected number.
    whatsapp_verify_token: str = ""
    # F2 paso 3: subscriptions charged through Polar (Merchant of Record).
    # ``polar_server`` is ``sandbox`` while testing, ``production`` live.
    polar_access_token: str = ""
    polar_webhook_secret: str = ""
    polar_server: str = "sandbox"
    # Outbound requests to user-supplied URLs (webhooks, bot endpoints,
    # attachment fetches) refuse loopback, private, link-local and
    # carrier-grade (Tailscale) addresses. Local development pointing a
    # webhook at ``localhost`` sets this to true; nothing else should.
    allow_private_outbound_urls: bool = False
    # HMAC verification of inbound Twilio webhooks (CH-1).
    # SECURITY: leave this ON in production. With it OFF, anyone who
    # learns the /twilio/callback URL can POST forged SMS events.
    # When ON, the ``X-Twilio-Signature`` header must validate against
    # the resolved channel's ``auth_token`` or the POST 403s (fails
    # closed when the channel/secret can't be resolved). ``.env.example``
    # ships it ON; code default OFF for backward-compat with the
    # original unsigned receiver.
    twilio_verify_signature: bool = False
    # Opt-in pre-publish quota check (I.9). When ON, the publisher
    # queries ``content_publishing_limit`` before creating a container
    # and fails the post ``quota_exceeded`` if the 24h cap is reached
    # (saves a doomed container create). Default OFF so the publish
    # path stays a single round-trip unless an operator enables it.
    meta_check_publishing_quota: bool = False
    # OAuth redirect URI (I.10) — the callback registered in the Meta
    # app. Must match byte-for-byte between the login dialog and the
    # code exchange. Same URI serves both Facebook + Instagram Login.
    meta_oauth_redirect_uri: str = ""
    # Facebook Login for Business configurations (App Dashboard >
    # Facebook Login for Business > Configurations), one per connect
    # flow. With one set, that flow asks for it instead of a scope list and
    # gets the business's system-user token, which doesn't expire; empty
    # keeps the user-token login.
    meta_catalog_config_id: str = ""
    meta_pages_config_id: str = ""
    meta_instagram_config_id: str = ""
    # Instagram Login flow (I.10c) — the *Instagram* app id + secret
    # (under the app's "Instagram > API setup with Instagram login"),
    # distinct from the Facebook app id/secret. Lets clients without a
    # Facebook Page connect (host ``graph.instagram.com``).
    meta_instagram_app_id: str = ""
    meta_instagram_app_secret: str = ""
    # Threads — the *Threads* app id + secret of the same Meta app
    # (App settings > Basic > Threads App ID), distinct from both above.
    threads_app_id: str = ""
    threads_app_secret: str = ""
    # Where every publishing network sends the browser back after the
    # owner authorizes an account (``/api/v1/publishing/oauth/callback``
    # on the public host). Registered as-is in each network's app.
    publishing_oauth_redirect_uri: str = ""
    # LinkedIn — the app's Client ID and Client Secret (Developer Portal >
    # Auth), and the Posts API version sent as ``Linkedin-Version``
    # (YYYYMM; LinkedIn retires each one about a year later).
    linkedin_client_id: str = ""
    linkedin_client_secret: str = ""
    linkedin_api_version: str = "202610"
    tiktok_client_key: str = ""
    tiktok_client_secret: str = ""
    # Signature file TikTok asks to serve under the media links' prefix.
    tiktok_verification_file: str = ""
    tiktok_verification_content: str = ""
    # X: the OAuth 2.0 Client ID and Client Secret of the app (console.x.com).
    x_client_id: str = ""
    x_client_secret: str = ""


# Values from ``installation_configs`` that override the environment.
# Populated by ``app.domains.installation.service`` — kept here, and
# deliberately dependency-free, because ``Settings`` must not import a
# domain (and because a deployment with no database rows has to work).
_overlay: dict[str, Any] = {}


def set_settings_overlay(values: Mapping[str, Any]) -> None:
    """Replace the DB-sourced overrides and invalidate the cache.

    Whole-replace rather than merge: a config deleted from the dashboard
    has to fall back to the environment, and a merge would keep serving
    the value that is no longer there.
    """
    global _overlay
    _overlay = dict(values)
    get_settings.cache_clear()


def clear_settings_overlay() -> None:
    global _overlay
    _overlay = {}
    get_settings.cache_clear()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    for field, value in _overlay.items():
        # The registry only ever names real fields, but a rename would
        # otherwise plant an attribute nothing reads and hide the drift.
        if hasattr(settings, field):
            setattr(settings, field, value)
    return settings
