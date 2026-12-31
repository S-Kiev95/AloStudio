"""What the dashboard is allowed to configure, and how to show it.

A declaration rather than a free-for-all: an admin screen that can write
any key into the settings overlay is an arbitrary-config-injection hole,
and a screen that lists every field of ``Settings`` would offer to edit
the database URL.

Each entry names a real attribute of :class:`app.core.config.Settings`.
The environment stays the default; a row in ``installation_configs``
overrides it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.domains.usage.ai import CHAT_MODELS


@dataclass(frozen=True, slots=True)
class ConfigSpec:
    """One editable installation setting."""

    name: str
    """Uppercase config name — also the env var, and the row's ``name``."""

    setting: str
    """The matching ``Settings`` attribute (lowercase)."""

    title: str
    description: str
    group: str
    kind: Literal["text", "password", "boolean"] = "text"
    secret: bool = False
    """Never echoed back in full — the API returns a masked preview."""
    network: str | None = None
    """The publishing network it belongs to (``tiktok``…): the dashboard
    shows one network's settings at a time."""
    options: tuple[str, ...] = ()
    """The only values it takes, which the dashboard offers in a list instead
    of a text box: the AI models whose price we know."""


META_GROUP = "Meta (Facebook e Instagram)"
WEBHOOK_GROUP = "Webhooks"
BRAND_GROUP = "Marca"
ACCESS_GROUP = "Acceso"
PUBLISHING_GROUP = "Redes para publicar"
MAIL_GROUP = "Correo saliente"
TELEGRAM_GROUP = "Avisos por Telegram"
AI_GROUP = "Inteligencia artificial"
BILLING_GROUP = "Cobros (Polar)"
CALLS_GROUP = "Llamadas"

CONFIG_SPECS: tuple[ConfigSpec, ...] = (
    # --- Facebook Login (Messenger + the full Instagram API) -----------
    ConfigSpec(
        name="META_APP_ID",
        setting="meta_app_id",
        title="App ID de Facebook",
        description=(
            "Identifica a AloStudio ante Meta en el flujo de Facebook "
            "Login. Es uno solo para toda la instalación, no uno por "
            "cliente."
        ),
        group=META_GROUP,
    ),
    ConfigSpec(
        name="META_APP_SECRET",
        setting="meta_app_secret",
        title="App Secret de Facebook",
        description="Clave secreta de la misma app. Se usa para el intercambio de tokens.",
        group=META_GROUP,
        kind="password",
        secret=True,
    ),
    # --- Facebook Login for Business (system-user tokens) --------------
    ConfigSpec(
        name="META_CATALOG_CONFIG_ID",
        setting="meta_catalog_config_id",
        title="Configuración de login para empresas: catálogo",
        description=(
            "ID de la configuración (token de usuario del sistema) para "
            "conectar el catálogo de Meta en CRM → Productos. Con ella el "
            "acceso queda a nombre del negocio y no vence. Vacío: login "
            "de usuario."
        ),
        group=META_GROUP,
    ),
    ConfigSpec(
        name="META_PAGES_CONFIG_ID",
        setting="meta_pages_config_id",
        title="Configuración de login para empresas: Páginas",
        description=(
            "Lo mismo para conectar una Página de Facebook como bandeja."
        ),
        group=META_GROUP,
    ),
    ConfigSpec(
        name="META_INSTAGRAM_CONFIG_ID",
        setting="meta_instagram_config_id",
        title="Configuración de login para empresas: Instagram",
        description=(
            "Lo mismo para conectar Instagram con Facebook (no el login de "
            "Instagram)."
        ),
        group=META_GROUP,
    ),
    # --- Instagram Login (no Facebook Page) ----------------------------
    ConfigSpec(
        name="META_INSTAGRAM_APP_ID",
        setting="meta_instagram_app_id",
        title="App ID de Instagram",
        description=(
            "Para el flujo de Instagram Login, que no necesita Página de "
            "Facebook. Es una app distinta de la de Facebook."
        ),
        group=META_GROUP,
    ),
    ConfigSpec(
        name="META_INSTAGRAM_APP_SECRET",
        setting="meta_instagram_app_secret",
        title="App Secret de Instagram",
        description="Clave secreta de la app de Instagram.",
        group=META_GROUP,
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="META_OAUTH_REDIRECT_URI",
        setting="meta_oauth_redirect_uri",
        title="URL de retorno del OAuth",
        description=(
            "Adónde vuelve el navegador después de autorizar. Tiene que "
            "coincidir *exactamente* con la que cargaste en el panel de "
            "Meta, incluido el https y la barra final."
        ),
        group=META_GROUP,
    ),
    # --- WhatsApp Embedded Signup (clients connect their own number) ---
    ConfigSpec(
        name="WHATSAPP_EMBEDDED_SIGNUP_CONFIG_ID",
        setting="whatsapp_embedded_signup_config_id",
        title="Configuración de WhatsApp Embedded Signup",
        description=(
            "El ID de la configuración de Facebook Login for Business que "
            "abre el alta de WhatsApp. Se crea en la app de Meta, en "
            "Facebook Login for Business → Configuraciones."
        ),
        group=META_GROUP,
    ),
    ConfigSpec(
        name="WHATSAPP_VERIFY_TOKEN",
        setting="whatsapp_verify_token",
        title="Token de verificación del webhook de WhatsApp",
        description=(
            "Una clave que inventás vos. Meta la manda al registrar el "
            "webhook único de WhatsApp (/webhooks/whatsapp) de los números "
            "conectados con Embedded Signup."
        ),
        group=META_GROUP,
        kind="password",
        secret=True,
    ),
    # --- Outgoing mail (resets, confirmations, invitations) ------------
    ConfigSpec(
        name="SMTP_HOST",
        setting="smtp_host",
        title="Servidor SMTP",
        description=(
            "Por dónde salen los emails de AloStudio (recuperar contraseña, "
            "confirmaciones, invitaciones, avisos). Con Gmail: smtp.gmail.com."
        ),
        group=MAIL_GROUP,
    ),
    ConfigSpec(
        name="SMTP_PORT",
        setting="smtp_port",
        title="Puerto SMTP",
        description="Con Gmail: 465 (con TLS activado).",
        group=MAIL_GROUP,
    ),
    ConfigSpec(
        name="SMTP_TLS",
        setting="smtp_tls",
        title="Conexión cifrada (TLS)",
        description="Activado para el puerto 465 (Gmail).",
        group=MAIL_GROUP,
        kind="boolean",
    ),
    ConfigSpec(
        name="SMTP_USER",
        setting="smtp_user",
        title="Usuario SMTP",
        description="Con Gmail: la dirección completa de la cuenta que envía.",
        group=MAIL_GROUP,
    ),
    ConfigSpec(
        name="SMTP_PASSWORD",
        setting="smtp_password",
        title="Contraseña SMTP",
        description=(
            "Con Gmail: una contraseña de aplicación de 16 letras "
            "(Cuenta de Google → Seguridad → Contraseñas de aplicaciones; "
            "necesita la verificación en dos pasos). No la de tu cuenta."
        ),
        group=MAIL_GROUP,
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="MAIL_FROM",
        setting="mail_from",
        title="Remitente",
        description=(
            'Quién figura como remitente, por ejemplo "AloStudio '
            '<tucorreo@gmail.com>". Con Gmail tiene que ser la misma cuenta.'
        ),
        group=MAIL_GROUP,
    ),
    # --- Each person's notices on their Telegram ------------------------
    ConfigSpec(
        name="NOTICES_TELEGRAM_BOT_TOKEN",
        setting="notices_telegram_bot_token",
        title="Clave del bot de avisos",
        description=(
            "Con ella, cada persona puede recibir sus avisos en su Telegram "
            "(Ajustes → Notificaciones). Se crea gratis escribiéndole /newbot a "
            "@BotFather en Telegram, que contesta con la clave. Tiene que ser un "
            "bot solo para esto y solo de esta instalación."
        ),
        group=TELEGRAM_GROUP,
        kind="password",
        secret=True,
    ),
    # --- Publishing networks -------------------------------------------
    ConfigSpec(
        name="PUBLISHING_OAUTH_REDIRECT_URI",
        setting="publishing_oauth_redirect_uri",
        title="URL de retorno al conectar redes",
        description=(
            "Una sola URL para todas las redes que se conectan desde el "
            "calendario (Threads, LinkedIn, TikTok, X, YouTube y las que se sumen): adónde vuelve "
            "el navegador después de autorizar. Es "
            "https://<tu dominio>/api/v1/publishing/oauth/callback y se carga "
            "igual en la app de desarrollador de cada red."
        ),
        group=PUBLISHING_GROUP,
    ),
    ConfigSpec(
        name="THREADS_APP_ID",
        setting="threads_app_id",
        title="App ID de Threads",
        description=(
            'El "Threads App ID" de la app de Meta (Configuración básica), '
            "distinto del App ID de Facebook y del de Instagram."
        ),
        group=PUBLISHING_GROUP,
        network="threads",
    ),
    ConfigSpec(
        name="THREADS_APP_SECRET",
        setting="threads_app_secret",
        title="App Secret de Threads",
        description="La clave secreta de Threads de la misma app.",
        group=PUBLISHING_GROUP,
        network="threads",
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="LINKEDIN_CLIENT_ID",
        setting="linkedin_client_id",
        title="Client ID de LinkedIn",
        description="De la app en linkedin.com/developers, pestaña Auth.",
        group=PUBLISHING_GROUP,
        network="linkedin",
    ),
    ConfigSpec(
        name="LINKEDIN_CLIENT_SECRET",
        setting="linkedin_client_secret",
        title="Client Secret de LinkedIn",
        description="El Primary Client Secret de la misma pestaña Auth.",
        group=PUBLISHING_GROUP,
        network="linkedin",
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="TIKTOK_CLIENT_KEY",
        setting="tiktok_client_key",
        title="Client key de TikTok",
        description="De la app en developers.tiktok.com, sección App details → Credentials.",
        group=PUBLISHING_GROUP,
        network="tiktok",
    ),
    ConfigSpec(
        name="TIKTOK_CLIENT_SECRET",
        setting="tiktok_client_secret",
        title="Client secret de TikTok",
        description="El Client secret de la misma sección.",
        group=PUBLISHING_GROUP,
        network="tiktok",
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="TIKTOK_VERIFICATION_FILE",
        setting="tiktok_verification_file",
        title="Archivo de verificación de TikTok: nombre",
        description=(
            "Al verificar el prefijo de URL https://<dominio>/ en la app de TikTok "
            "(URL properties), TikTok da un archivo para descargar. Pegá acá su nombre "
            "tal cual, por ejemplo tiktokAbC123.txt. Producción y cada sandbox dan uno "
            "distinto: separalos con comas."
        ),
        group=PUBLISHING_GROUP,
        network="tiktok",
    ),
    ConfigSpec(
        name="TIKTOK_VERIFICATION_CONTENT",
        setting="tiktok_verification_content",
        title="Archivo de verificación de TikTok: contenido",
        description=(
            "El texto que tiene adentro ese archivo (abrilo con el Bloc de notas). Si hay "
            "varios archivos, pegá el texto de cada uno separado por comas."
        ),
        group=PUBLISHING_GROUP,
        network="tiktok",
    ),
    ConfigSpec(
        name="X_CLIENT_ID",
        setting="x_client_id",
        title="Client ID de X",
        description=(
            "De la app en console.x.com, sección Keys and tokens → OAuth 2.0. "
            "La app tiene que ser de tipo Web App, con permiso de lectura y escritura."
        ),
        group=PUBLISHING_GROUP,
        network="x",
    ),
    ConfigSpec(
        name="X_CLIENT_SECRET",
        setting="x_client_secret",
        title="Client Secret de X",
        description="El OAuth 2.0 Client Secret de la misma sección.",
        group=PUBLISHING_GROUP,
        network="x",
        kind="password",
        secret=True,
    ),
    # --- Webhooks ------------------------------------------------------
    ConfigSpec(
        name="ENABLE_ACCOUNT_SIGNUP",
        setting="enable_account_signup",
        title="Registro abierto de cuentas",
        description=(
            "Deja que cualquiera que llegue a la URL se cree una cuenta y "
            "entre como administrador, sin confirmar el correo. Apagado, "
            "sólo el operador da de alta cuentas. Activalo únicamente si la "
            "instalación es de autoservicio."
        ),
        group=ACCESS_GROUP,
        kind="boolean",
    ),
    ConfigSpec(
        name="GOOGLE_CLIENT_ID",
        setting="google_client_id",
        title="Ingreso con Google: Client ID",
        description=(
            "Del ID de cliente OAuth (aplicación web) en console.cloud.google.com. "
            "Con este dato y el secret, la pantalla de ingreso muestra «Entrar con "
            "Google». Solo entran usuarios ya invitados. URL de redirección "
            "autorizada: https://<dominio>/auth/google/callback. El mismo cliente sirve "
            "para Google Calendar y para publicar en YouTube (sumá también la URL de "
            "retorno al conectar redes y activá YouTube Data API v3)."
        ),
        group=ACCESS_GROUP,
    ),
    ConfigSpec(
        name="GOOGLE_CLIENT_SECRET",
        setting="google_client_secret",
        title="Ingreso con Google: Client secret",
        description="El secret del mismo ID de cliente OAuth.",
        group=ACCESS_GROUP,
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="GOOGLE_ALLOWED_DOMAIN",
        setting="google_allowed_domain",
        title="Ingreso con Google: dominio permitido",
        description=(
            "Opcional. Un dominio de Google Workspace (por ejemplo, miescuela.edu.uy): "
            "solo se aceptan cuentas de ese dominio. Vacío, cualquier cuenta de Google "
            "con el correo de un usuario invitado."
        ),
        group=ACCESS_GROUP,
    ),
    ConfigSpec(
        name="META_VERIFY_WEBHOOK_SIGNATURE",
        setting="meta_verify_webhook_signature",
        title="Verificar la firma de los webhooks",
        description=(
            "Rechaza los webhooks de Meta cuya firma no valide. Necesita "
            "el App Secret cargado. Dejalo activado en producción."
        ),
        group=WEBHOOK_GROUP,
        kind="boolean",
    ),
    ConfigSpec(
        name="FB_VERIFY_TOKEN",
        setting="fb_verify_token",
        title="Token de verificación de Messenger",
        description=(
            "El texto que pusiste en el panel de Meta al dar de alta el "
            "webhook de Messenger. Meta lo repite para comprobar que la "
            "URL es tuya."
        ),
        group=WEBHOOK_GROUP,
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="IG_VERIFY_TOKEN",
        setting="ig_verify_token",
        title="Token de verificación de Instagram",
        description="Lo mismo, para el webhook de Instagram.",
        group=WEBHOOK_GROUP,
        kind="password",
        secret=True,
    ),
    # --- Branding ------------------------------------------------------
    ConfigSpec(
        name="APP_BASE_URL",
        setting="app_base_url",
        title="URL pública del panel",
        description=(
            "Con qué dirección se arman los enlaces de los correos, los "
            "adjuntos y la vuelta del OAuth."
        ),
        group=BRAND_GROUP,
    ),
    ConfigSpec(
        name="LANDING_CHAT_TOKEN",
        setting="landing_chat_token",
        title="Chat de la página de inicio",
        description=(
            "El código del chat web que se muestra en la landing. Está en la línea "
            "para pegar de esa bandeja, entre /widget/ y /chat.js. Vacío, la "
            "landing no tiene chat."
        ),
        group=BRAND_GROUP,
    ),
    # --- AI --------------------------------------------------------------
    ConfigSpec(
        name="OPENAI_API_KEY",
        setting="openai_api_key",
        title="Clave de OpenAI",
        description=(
            "La usan el agente con chat y la búsqueda del Help Center. Se "
            "crea en platform.openai.com y cobra por uso en esa cuenta."
        ),
        group=AI_GROUP,
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="OPENAI_AGENT_MODEL",
        setting="openai_agent_model",
        title="Modelo del agente",
        description=(
            "El modelo de OpenAI que usa el agente con chat, por ejemplo "
            "gpt-6-luna (el más barato), gpt-5.4-mini o gpt-5.5 (más capaz)."
        ),
        group=AI_GROUP,
        options=CHAT_MODELS,
    ),
    ConfigSpec(
        name="LOCAL_LLM_URL",
        setting="local_llm_url",
        title="IA Free: dirección",
        description=(
            "El modelo del modo Free de la Ayuda y de la clasificación. Uno en "
            "este servidor (llama.cpp, por ejemplo http://127.0.0.1:8092) o uno "
            "gratis en internet: https://api.groq.com/openai (Groq) o "
            "https://integrate.api.nvidia.com (NVIDIA). Vacío: apagado."
        ),
        group=AI_GROUP,
    ),
    ConfigSpec(
        name="LOCAL_LLM_API_KEY",
        setting="local_llm_api_key",
        title="IA Free: clave",
        description=(
            "Solo para Groq o NVIDIA: la clave de su consola. Con el modelo "
            "en este servidor queda vacía."
        ),
        group=AI_GROUP,
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="LOCAL_LLM_MODEL",
        setting="local_llm_model",
        title="IA Free: modelo",
        description=(
            "El nombre del modelo en ese proveedor, por ejemplo "
            "openai/gpt-oss-20b en Groq. Con el modelo en este servidor "
            "puede quedar vacío."
        ),
        group=AI_GROUP,
    ),
    ConfigSpec(
        name="LOCAL_LLM_FALLBACK_URL",
        setting="local_llm_fallback_url",
        title="IA Free de respaldo: dirección",
        description=(
            "Otro proveedor que contesta cuando el primero llega a su límite "
            "gratis o falla, por ejemplo https://integrate.api.nvidia.com. "
            "Opcional."
        ),
        group=AI_GROUP,
    ),
    ConfigSpec(
        name="LOCAL_LLM_FALLBACK_API_KEY",
        setting="local_llm_fallback_api_key",
        title="IA Free de respaldo: clave",
        description="La clave del proveedor de respaldo.",
        group=AI_GROUP,
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="LOCAL_LLM_FALLBACK_MODEL",
        setting="local_llm_fallback_model",
        title="IA Free de respaldo: modelo",
        description="El nombre del modelo en el proveedor de respaldo.",
        group=AI_GROUP,
    ),
    ConfigSpec(
        name="AI_WRITING_ASSIST_ENABLED",
        setting="ai_writing_assist_enabled",
        title="Ayuda de IA al escribir",
        description=(
            "Suma a la caja de texto un botón de IA que mejora, corrige, "
            "cambia el tono, acorta o traduce lo que escribe el agente, y "
            "resume la conversación. Usa la clave y el modelo del agente; el "
            "gasto queda en Gastos de cada cuenta. Si la instalación tiene "
            "planes, solo la ven las cuentas cuyo plan la incluye."
        ),
        group=AI_GROUP,
        kind="boolean",
    ),
    ConfigSpec(
        name="DECISIONS_API_KEY",
        setting="decisions_api_key",
        title="Servicio de decisiones: clave",
        description=(
            "Clasifica las conversaciones (intención, sentimiento, urgencia y "
            "equipo). La clave de TypeSafe (Jev) sale de su consola; con Laya "
            "local, la que le hayas puesto al servidor."
        ),
        group=AI_GROUP,
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="DECISIONS_API_URL",
        setting="decisions_api_url",
        title="Servicio de decisiones: dirección",
        description=(
            "https://api.typesafe.ai para Jev. Para Laya, la dirección de su "
            "servidor local; responde lo mismo, así que no cambia nada más."
        ),
        group=AI_GROUP,
    ),
    ConfigSpec(
        name="DECISIONS_MODEL",
        setting="decisions_model",
        title="Servicio de decisiones: modelo",
        description="jev-latest para Jev, o el nombre del modelo de Laya.",
        group=AI_GROUP,
    ),
    ConfigSpec(
        name="GMAIL_MCP_CLIENT_ID",
        setting="gmail_mcp_client_id",
        title="Gmail para el agente: Client ID",
        description=(
            "Deja que el agente busque y lea en el Gmail de cada empresa que lo "
            "conecte (plan Max). Es otro ID de cliente OAuth, no el del ingreso con "
            "Google: al crearlo hay que marcar «Use this client for an AI-powered "
            "agent». URL de redirección autorizada: https://<dominio>/gmail/callback."
        ),
        group=AI_GROUP,
    ),
    ConfigSpec(
        name="GMAIL_MCP_CLIENT_SECRET",
        setting="gmail_mcp_client_secret",
        title="Gmail para el agente: Client secret",
        description="El secret del mismo ID de cliente. Google lo muestra una sola vez.",
        group=AI_GROUP,
        kind="password",
        secret=True,
    ),
    # --- Calls -----------------------------------------------------------
    ConfigSpec(
        name="CALL_RECORDING_ALLOWED",
        setting="call_recording_allowed",
        title="Permitir grabar llamadas",
        description=(
            "Habilita que los administradores de cada cuenta graben y "
            "transcriban las llamadas de WhatsApp. Meta avisa a las dos "
            "partes antes de grabar y guarda el audio 7 días; AloStudio lo "
            "copia en su almacenamiento."
        ),
        group=CALLS_GROUP,
        kind="boolean",
    ),
    ConfigSpec(
        name="AI_CALL_SUMMARY_ENABLED",
        setting="ai_call_summary_enabled",
        title="Resumen de llamadas con IA",
        description=(
            "Cuando una llamada tiene transcripción, la IA escribe un resumen "
            "corto (motivo, qué se acordó y qué sigue) en la burbuja de la "
            "llamada. Usa la clave y el modelo del agente; el gasto queda en "
            "Gastos de cada cuenta."
        ),
        group=CALLS_GROUP,
        kind="boolean",
    ),
    ConfigSpec(
        name="GEMINI_API_KEY",
        setting="gemini_api_key",
        title="Clave de Gemini (agente de voz)",
        description=(
            "La usa el agente de voz que atiende llamadas de WhatsApp cuando el "
            "modelo es de Google. Se crea "
            "en aistudio.google.com con el proyecto de Google Cloud que paga; "
            "cobra por minuto de audio y el gasto queda en Gastos de cada cuenta."
        ),
        group=CALLS_GROUP,
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="META_AI_API_KEY",
        setting="meta_ai_api_key",
        title="Clave de Meta (agente de voz)",
        description=(
            "La usa el agente de voz que atiende llamadas de WhatsApp cuando el "
            "modelo es de Meta (muse-realtime-voice-1.0). Se crea en "
            "dev.meta.ai, en API keys, con la facturación activada; cobra por "
            "minuto de llamada y el gasto queda en Gastos de cada cuenta. No es "
            "el token de la app de Meta ni el de WhatsApp."
        ),
        group=CALLS_GROUP,
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="VOICE_AI_MODEL",
        setting="voice_ai_model",
        title="Agente de voz: modelo",
        description=(
            "Quién habla en las llamadas: los gemini son de Google y muse, de "
            "Meta. Usa la clave que corresponde de las dos de arriba."
        ),
        group=CALLS_GROUP,
        options=("gemini-3.8-live", "gemini-4-live", "muse-realtime-voice-1.0"),
    ),
)

CONFIG_SPECS = (
    *CONFIG_SPECS,
    ConfigSpec(
        name="POLAR_ACCESS_TOKEN",
        setting="polar_access_token",
        title="Token de Polar",
        description=(
            "Token de organización de Polar (polar.sh → Settings → Developers), "
            "con permisos de checkouts, productos, clientes y suscripciones."
        ),
        group=BILLING_GROUP,
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="POLAR_WEBHOOK_SECRET",
        setting="polar_webhook_secret",
        title="Secreto del webhook de Polar",
        description=(
            "El whsec_… del webhook que apunta a https://<dominio>/webhooks/polar "
            "(eventos de suscripciones y pedidos)."
        ),
        group=BILLING_GROUP,
        kind="password",
        secret=True,
    ),
    ConfigSpec(
        name="POLAR_SERVER",
        setting="polar_server",
        title="Entorno de Polar",
        description="sandbox para probar, production para cobrar de verdad.",
        group=BILLING_GROUP,
    ),
)

SPECS_BY_NAME: dict[str, ConfigSpec] = {s.name: s for s in CONFIG_SPECS}


def spec_for(name: str) -> ConfigSpec | None:
    return SPECS_BY_NAME.get(name)


__all__ = ["CONFIG_SPECS", "SPECS_BY_NAME", "ConfigSpec", "spec_for"]
