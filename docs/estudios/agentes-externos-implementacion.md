# Resumen de implementación — «Traé tu agente» (Etapas 1 y 2)

Fecha: `2026-11-28`  
Rama: `feat/agentes-externos` (en `C:\Users\Zeek\Desktop\AloStudio-carbon`, sin `git push`)  
Base: `ENCARGO.agentes-externos.md` y `docs/estudios/agentes-externos.md`  
Autor: Carbon (Antigravity)

---

## 1. Qué se hizo

Se implementaron completas las **Etapas 1 y 2** del estudio (más los arreglos de seguridad de la sección 5.1 y las 5 decisiones del dueño), separadas en commits atómicos por paso y cuidando no pisar la rama `feat/agente-ia` del Agente A (no se tocaron `app/domains/agent/`, `frontend/components/shell/help-button.tsx`, `.env*` ni servidores externos, ni se agregaron dependencias npm o Python).

### Paso 1 — Renombrar el rol humano «Agente» a «Operador» en los 7 idiomas
- Se actualizó únicamente el **texto visible** del rol humano `agent` (`0`) a **«Operador» / «Operadores»** (`es`: Operador, `en`: Operator, `pt`: Operador, `fr`: Opérateur, `de`: Mitarbeiter, `ja`: オペレーター, `ko`: 상담원) en 85 archivos de `frontend/lib/i18n/messages/`, en `app/core/i18n/{es,en,pt,fr,de,ja}.py` (`calls.speaker.business`), en `app/domains/help_assistant/screens.py` y `ayuda.md`, en `ops/llm/casos_ayuda.json` y en los tests afectados.
- El valor en base de datos y API sigue siendo `agent` / `0`, y todas las menciones al **Agente de IA** quedaron intactas.

### Paso 2 — OAuth sin fricción (RFC 7591, CIMD, puertos locales y CORS)
- **Migración `a4c8e1f29b03_oauth_dynamic_clients.py`** (`down_revision = "d9f1b3c5e7a2"`): permite `oauth_applications.account_id` nulo para clientes dinámicos o resueltos por CIMD.
- **`POST /oauth/register` (RFC 7591):** registro dinámico restringido a clientes públicos con PKCE (`token_endpoint_auth_method = "none"`), aceptando únicamente retornos `localhost`/`127.0.0.1` o los retornos HTTPS exactos de Claude, ChatGPT y VS Code (`ALLOWED_DYNAMIC_HTTPS_REDIRECTS`; un documento CIMD solo puede volver a su propio host), con rate limit por IP en Redis (`allow_oauth_register` en `app/core/throttle.py`).
- **CIMD (*Client ID Metadata Documents*):** `client_id_metadata_document_supported: true` en `/.well-known/oauth-authorization-server` y descarga segura con protección anti-SSRF (`guarded_client`) cuando `client_id` es una URL `https://` válida (como usa Google Antigravity).
- **Puertos locales dinámicos (RFC 8252 §7.3):** `redirect_uri_matches` acepta cualquier puerto efímero sobre `http://127.0.0.1:<puerto>/...` o `http://localhost:<puerto>/...` manteniendo coincidencia exacta de ruta.
- **Scopes y CORS:** alcances `read`, `operate` y `admin_write` (manteniendo compatibilidad con `write` y `admin`), más cabeceras CORS y respuestas `OPTIONS` (`204`) en `/oauth/register`, `/oauth/token`, `/oauth/revoke`, `/.well-known/oauth-*` y `/mcp`.

### Paso 3 — Guía de interfaz en MCP y manual de ayuda al día
- Se sumaron `cobranzas`, `ajustes_mcp`, `ajustes_oauth` y `ajustes_facturacion` en `app/domains/help_assistant/screens.py` y sus secciones correspondientes en `app/domains/help_assistant/ayuda.md`.
- Nuevo módulo `app/mcp/tools/help.py`: herramienta de lectura `search_alostudio_help(question)` y recurso `alostudio://help/manual`, devolviendo secciones pertinentes del manual oficial y rutas reales `/accounts/{id}/...` (filtrando pantallas exclusivas de administrador cuando consulta un operador).
- Se enriqueció `INSTRUCTIONS` en `app/mcp/server.py` para que los asistentes externos usen `search_alostudio_help` ante consultas de cómo usar AloStudio sin inventar menús.

### Paso 4 — Seguridad MCP, pool reutilizado, scopes, auditoría y planes Polar
- **Migración `b7d2f9e14c88_mcp_security_and_audit.py`** (`down_revision = "a4c8e1f29b03"`): convierte tokens existentes de `mcp_tokens` a `'sha256:' || encode(sha256(...), 'hex')` sin invalidar tokens ya emitidos, y crea la tabla `mcp_audit_logs` con índice por `(account_id, created_at)`.
- **Pool de conexiones reutilizado (`app/mcp/context.py`):** reemplaza la doble apertura con `NullPool` por un `AsyncEngine` con pool acotado por event loop + `dispose_mcp_engines()`, reutilizando el contexto autenticado entre `BearerGate` y `AuthMiddleware`.
- **Tokens con hash SHA-256 (`app/mcp/service.py`):** los nuevos tokens llevan prefijo `alo_mcp_` y se guardan solo hasheados en base (el secreto crudo se devuelve únicamente al crear o rotar).
- **Rate limit, scopes y auditoría (`app/core/throttle.py`, `app/mcp/scopes.py`, `app/mcp/audit.py`, `app/mcp/server.py`):**
  - Tope en Redis por cuenta y credencial (`allow_mcp_call`: `60` lecturas/min y `15` escrituras/min).
  - Separación `read` / `operate` / `admin_write`: un operador nunca obtiene `admin_write`, y solo puede conectar asistentes externos si un administrador activó `allow_operators` en la cuenta (**apagado por defecto**).
  - Anotaciones MCP automáticas (`readOnlyHint`, `destructiveHint`, `idempotentHint`) y `_meta: {"anthropic/requiresUserInteraction": true}` obligatorio en `create_campaign`, `send_whatsapp_template` y `merge_contacts` sin importar el modo borrador.
  - Registro en `mcp_audit_logs` en cada invocación (herramienta, estado `ok`/`error`, mensaje recortado, app/token, sin guardar secretos) y endpoints de administración `GET/PUT /api/v1/accounts/{id}/external_agents` + `GET .../external_agents/audit_logs`.
- **Planes de Polar (Decisión 1):** disponible en todos los planes pagos (`has_paid_access`), sumando controles `plan_allows_network` y `plan_allows_inbox_channel` en publicaciones, Instagram, campañas, conversaciones y mensajes por MCP.

### Paso 5 — Herramientas de Etapa 2, modo borrador y autoría `via: "mcp"`
- **Cobranzas (`app/mcp/tools/billing.py`, 8 herramientas):** `get_billing_summary`, `get_contact_account_statement`, `create_billing_charge`, `record_billing_payment`, `void_billing_entry`, `list_payment_promises`, `create_payment_promise` y `update_payment_promise`.
- **Empresas, etapas y origen (`app/mcp/tools/companies.py`, 11 herramientas):** `list_companies`, `get_company`, `create_company`, `update_company`, `delete_company`, `assign_contact_company`, `list_lifecycle_stages`, `set_contact_lifecycle_stage`, `get_lifecycle_report`, `get_contact_origin` y `set_contact_origin`.
- **Arreglos puntuales de Etapa 2:**
  - Notas de cierre (`closing_reason`, `closing_note`) en `resolve_conversation` (validando cuando son obligatorias en la cuenta).
  - Adjuntos desde la biblioteca de medios (`media_ids` / `media_id`) en `send_message`.
  - `get_working_hours` habilitado con alcance `read`.
  - Corrección de `ctx.user.id is None` en `list_macros` y `execute_macro` para tokens de cuenta sin usuario asociado.
- **Modo borrador y autoría visible (Decisión 3):**
  - Nuevas cuentas nacen con `draft_mode: true` (`AccountBuilder`). Las cuentas existentes sin la clave lo tienen apagado, así sus envíos por MCP siguen como antes; un administrador puede encenderlo (corregido en la revisión del 2026-11-29).
  - Herramienta `draft_message` + intercepción automática en `send_message` / `create_conversation` cuando `draft_mode` está activo: guarda el borrador en `conversation.additional_attributes["mcp_draft"]` sin despachar nada al canal externo.
  - Endpoint `DELETE /api/v1/accounts/{id}/conversations/{display_id}/draft` y limpieza automática de `mcp_draft` cuando el humano envía un mensaje saliente.
  - Cuando el envío directo está habilitado, el mensaje guarda `additional_attributes = {"via": "mcp", "app_name": "..."}` (expuesto en `conversations/presenters.py`).
  - Total actual del servidor MCP: **121 herramientas** + **1 recurso** (`alostudio://help/manual`).

### Paso 6 — Panel web («Conectá tu agente», avisos de privacidad y Bandeja)
- Traducciones completas en los **7 idiomas** (`es`, `en`, `pt`, `fr`, `de`, `ja`, `ko`) para `oauth.ts`, `settingsOauth.ts`, `settingsMcp.ts` y `conversations.ts`.
- **Ajustes → Apps OAuth (`oauth-apps-view.tsx`):** nueva pestaña **«Conectá tu agente»** con comandos y configuración listos para copiar para **Claude** (`claude.ai`, Desktop y Claude Code), **ChatGPT y Codex**, **Google Antigravity** y **GitHub Copilot / VS Code**, más la tarjeta de controles del administrador (`draft_mode` y `allow_operators`).
- **Ocultar «API y MCP» (`settings-sidebar.tsx`):** los usuarios con rol Operador ya no ven la entrada `API y MCP` en el menú lateral ni en el selector móvil de Ajustes.
- **Avisos de privacidad (`oauth-consent.tsx`, `mcp-tokens-view.tsx`, `oauth-apps-view.tsx`):** aviso explícito sobre el envío de mensajes/contactos al proveedor del asistente externo y recomendación de desactivar el entrenamiento de modelos en planes personales; además, `/oauth/authorize` ofrece los tres alcances (`read`, `operate`, `admin_write`).
- **Bandeja (`message-bubble.tsx`, `conversation-view.tsx`):** leyenda *«Enviado por X vía App»* / *«Enviado vía App»* en burbujas creadas por MCP, y banner de borrador pendiente arriba del compositor con botones **«Enviar ahora»** (1 clic), **«Editar antes de enviar»** y **«Descartar»**.

### Paso 7 — Paquete para directorios oficiales (`docs/conector/`) y `PENDIENTES-POR-FASE.md`
- `docs/conector/server.json`: manifiesto validado contra `server.schema.json` (`2025-12-11`) para `registry.modelcontextprotocol.io`.
- `docs/conector/README.md`: metadatos en español e inglés, referencias a los íconos existentes en `frontend/public/brand/alostudio-icon-{180,192,512,1024}.png`, cómo armar la cuenta demo con 5 casos de prueba (positivos y negativos) y guía paso a paso para **Claude**, **ChatGPT**, **Google (Antigravity / Gemini)** y **Registro Oficial de MCP (Copilot / VS Code)**.
- `docs/conector/proxy-y-cors.md`: mapa exacto de rutas públicas y ejemplos para Tailscale Serve/Funnel, Caddy y Nginx (enviando `/mcp`, `/oauth/register`, `/oauth/token`, `/oauth/revoke` y `/.well-known/oauth-*` al backend sin buffering, y dejando `/oauth/authorize` en Next.js).
- `docs/conector/privacidad-y-terminos.md`: cláusulas en español e inglés listas para sumar a `/privacidad` y `/terminos` en F2 Paso 7.
- `PENDIENTES-POR-FASE.md`: actualizado en la tabla general, F2 Paso 7 y F4.

---

## 2. Qué se probó

1. **Estática y migraciones de backend:**
   - `uv run ruff check` sobre todos los archivos nuevos y modificados de `app/`, `alembic/` y `tests/`: **0 errores**.
   - `uv run alembic heads`: una sola cabeza lineal (`d9f1b3c5e7a2 -> a4c8e1f29b03 -> b7d2f9e14c88 (head)`).
   - `uv run alembic upgrade head` contra **PostgreSQL real** (`127.0.0.1:5433/alostudio_test`): ambas migraciones (`a4c8e1f29b03` y `b7d2f9e14c88`) aplicadas sin errores.
2. **Tests unitarios de backend (`pytest`):**
   - `tests/unit/test_i18n_catalogs.py` y `tests/unit/test_help_assistant.py`: **76 passed** (valida también que todas las rutas de `screens.py` existan en `frontend/app/`).
   - Nuevos tests unitarios `tests/unit/test_oauth_dcr_cimd.py`, `tests/unit/test_mcp_help.py`, `tests/unit/test_mcp_security.py`, `tests/unit/test_mcp_stage2_tools.py` + `tests/unit/test_models_registry.py`: **todos en verde** (DCR RFC 7591, CIMD, puertos dinámicos RFC 8252, filtro de pantallas de admin en ayuda MCP, hash SHA-256, scopes `read`/`operate`/`admin_write`, anotaciones `requiresUserInteraction`, herramientas de Cobranzas/Empresas/Etapas/Origen y modo borrador).
3. **Tests de integración contra PostgreSQL real (`127.0.0.1:5433/alostudio_test`):**
   - Suite existente + nueva (`tests/integration/test_oauth_apps.py`, `test_mcp_tokens_router.py`, `test_mcp_server.py`, `test_mcp_f4_admin_tools.py`, `test_mcp_message_tools.py`, `test_mcp_e2e_scenario.py`, `test_mcp_f4_tools.py` y el nuevo `tests/integration/test_external_agents.py`): **49 tests de integración en verde**.
   - *Nota transparente sobre Redis en el entorno local:* PostgreSQL en `127.0.0.1:5433` estaba activo, pero **Redis en `127.0.0.1:6380` no estaba levantado** durante la corrida local. `app/core/throttle.py` operó en su modo previsto de *fail-open* (`throttle.unavailable`), y la lógica de conteo/bloqueo del rate limit quedó cubierta con tests unitarios simulando Redis.
4. **Frontend (`frontend/`):**
   - `npx tsc --noEmit`: **0 errores**.
   - `npx vitest run` sobre `lib/i18n/i18n.test.ts` (verifica paridad de todas las claves en los 7 idiomas), `oauth-consent.test.tsx`, `oauth-apps-view.test.tsx`, `mcp-tokens-view.test.tsx`, `settings-sidebar.test.tsx`, `conversation-view.test.tsx` y los 5 tests afectados por el renombre a «Operador»: **todos en verde (86 tests en 11 archivos)**.
   - `npx eslint` sobre todos los archivos TypeScript/TSX tocados: **0 errores y 0 warnings**.

---

## 3. Qué falta o quedó fuera de alcance

1. **Etapa 3 (API Key comercial propia del cliente / BYOK):** **no implementada**, tal como indicó la Decisión 4 del encargo.
2. **Filtrado por bandeja asignada (`user_scoped`):** no se reimplementó acá para no chocar con `feat/agente-ia` del Agente A, donde ya está desarrollado. `app/mcp/scopes.py` quedó desacoplado para convivir limpio al mezclar ambas ramas.
3. **Al mezclar con `feat/agente-ia`:** encadenar la cabeza de Alembic de esa rama con `b7d2f9e14c88` para mantener una única cabeza en `develop`.
4. **Herramientas menores fuera de Etapas 1–2:** crear autoposts/plugs por MCP, categorías/portales de Help Center y comentarios de YouTube por MCP siguen anotados como opcionales futuros en `PENDIENTES-POR-FASE.md`.

---

## 4. Qué tiene que hacer el dueño

1. **Revisar y mezclar `feat/agentes-externos`** en `develop` (y coordinar el `down_revision` de Alembic cuando entre `feat/agente-ia`).
2. **Actualizar el proxy inverso en staging y producción** siguiendo [`docs/conector/proxy-y-cors.md`](../conector/proxy-y-cors.md):
   - Enrutar `/mcp` (sin barra final ni buffering), `/oauth/register`, `/oauth/token`, `/oauth/revoke` y `/.well-known/oauth-*` al backend (`127.0.0.1:8000`).
   - Mantener `/oauth/authorize` apuntando al frontend Next.js (`127.0.0.1:3000`).
   - Confirmar `FRONTEND_URL=https://<dominio>` y que Redis esté activo.
3. **Probar una conexión real de punta a punta en staging (HTTPS):**
   - Ejecutar `claude mcp add --transport http alostudio https://<staging>/mcp` (o conectar desde Antigravity / ChatGPT) y verificar login OAuth, modo borrador en la Bandeja y bloqueo de rate limit con Redis arriba.
4. **Publicar `/privacidad` y `/terminos` (F2 Paso 7)** incorporando las cláusulas listas en [`docs/conector/privacidad-y-terminos.md`](../conector/privacidad-y-terminos.md).
5. **Enviar a los cuatro directorios oficiales** cuando el dominio definitivo esté en línea, siguiendo el paso a paso y la cuenta demo de [`docs/conector/README.md`](../conector/README.md):
   - **Claude Connectors Directory** (`claude.ai/directory/manage`).
   - **ChatGPT Apps / Connectors** (OpenAI Platform, previa verificación de organización).
   - **Google** (documentar el snippet de Antigravity y, opcionalmente, publicar el repo liviano `gemini-extension.json`).
   - **Registro Oficial de MCP** (`mcp-publisher publish` con [`docs/conector/server.json`](../conector/server.json), que habilita la búsqueda directa en **GitHub Copilot** y **VS Code**).
