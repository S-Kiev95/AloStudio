# Paquete para directorios oficiales del conector MCP de AloStudio

Este directorio reúne todo lo necesario para publicar el conector remoto de **AloStudio** (`/mcp`) en los cuatro canales oficiales decididos por el dueño, sin necesidad de escribir código adicional:

1. **Directorio de conectores de Claude** (Anthropic — `claude.ai`, Claude Desktop y Claude Code).
2. **Directorio de Apps / Conectores de ChatGPT** (OpenAI — ChatGPT y Codex).
3. **Google (Antigravity y Gemini CLI / Extensions)**.
4. **Registro Oficial de MCP** (`registry.modelcontextprotocol.io`, del que leen **GitHub Copilot** y **VS Code**).

> **Importante:** ningún formulario ni registro fue enviado. Antes de postular en cualquiera de los directorios, deben estar publicados en el dominio definitivo:
> 1. Las rutas públicas de OAuth y `/mcp` en el proxy inverso (ver [`proxy-y-cors.md`](./proxy-y-cors.md)).
> 2. Las páginas públicas de Política de Privacidad y Términos de Servicio de F2 Paso 7 (textos listos en [`privacidad-y-terminos.md`](./privacidad-y-terminos.md)).

---

## 1. Metadatos comunes (copiar y pegar)

Reemplazar `https://app.alostudio.com` y `https://alostudio.com` por los dominios definitivos de producción cuando se publique la instalación multitenant (F2).

| Campo | Valor (Español) | Valor (English) |
|---|---|---|
| **Nombre / Title** | `AloStudio` | `AloStudio` |
| **Identificador inverso (MCP Registry)** | `com.alostudio/alostudio` *(o `io.github.<organizacion>/alostudio`)* | `com.alostudio/alostudio` |
| **Categorías** | Atención al cliente, CRM y ventas, Redes sociales, Productividad | Customer Support, CRM & Sales, Social Media, Productivity |
| **Descripción corta (≤ 100 car.)** | `Bandeja omnicanal, CRM, cobranzas, agenda y publicaciones en redes para equipos comerciales.` | `Omnichannel inbox, CRM, billing, scheduling, and social publishing for business teams.` |
| **Descripción larga** | Ver bloque abajo | Ver bloque abajo |
| **URL del servidor MCP (Streamable HTTP)** | `https://app.alostudio.com/mcp` | `https://app.alostudio.com/mcp` |
| **Descubrimiento OAuth AS (RFC 8414)** | `https://app.alostudio.com/.well-known/oauth-authorization-server` | `https://app.alostudio.com/.well-known/oauth-authorization-server` |
| **Recurso protegido (RFC 9728)** | `https://app.alostudio.com/.well-known/oauth-protected-resource` | `https://app.alostudio.com/.well-known/oauth-protected-resource` |
| **Registro dinámico OAuth (RFC 7591)** | `https://app.alostudio.com/oauth/register` | `https://app.alostudio.com/oauth/register` |
| **Soporte CIMD** | Sí (`client_id_metadata_document_supported: true`) | Yes (`client_id_metadata_document_supported: true`) |
| **Sitio web** | `https://alostudio.com` | `https://alostudio.com` |
| **Documentación / Guía de conexión** | `https://alostudio.com/docs/conector` *(o Ajustes → Apps OAuth → Conectá tu agente)* | `https://alostudio.com/docs/connector` |
| **Política de privacidad** | `https://alostudio.com/privacidad` | `https://alostudio.com/privacidad` |
| **Términos del servicio** | `https://alostudio.com/terminos` | `https://alostudio.com/terminos` |
| **Correo de soporte / seguridad** | `soporte@alostudio.com` | `soporte@alostudio.com` |

### Descripción larga (Español)
> Conectá tu cuenta de AloStudio con tu asistente de IA para consultar y atender conversaciones de WhatsApp, Instagram, Messenger, Telegram, correo y chat web; gestionar contactos, empresas, oportunidades del embudo, actividades, turnos de la agenda y estado de cuenta corriente (cobranzas); consultar reportes; preparar o programar publicaciones multirred; y recibir guía paso a paso sobre cómo usar cada pantalla de AloStudio. Incluye inicio de sesión OAuth 2.1 con PKCE y selector de cuenta, permisos diferenciados para operadores y administradores, modo borrador por defecto para que ningún mensaje salga al cliente sin revisión humana, y confirmación obligatoria en campañas y acciones sensibles.

### Long description (English)
> Connect your AloStudio workspace to your AI assistant to review and reply to WhatsApp, Instagram, Messenger, Telegram, email, and live-chat conversations; manage contacts, companies, sales pipelines, tasks, calendar appointments, and customer account statements (receivables); inspect analytics; schedule multi-network social posts; and get step-by-step guidance on every AloStudio screen. Built with OAuth 2.1 + PKCE and multi-account selection, role-aware scopes for operators vs. administrators, safe draft-by-default messaging so humans review replies before sending, and mandatory confirmation gates on bulk campaigns and destructive operations.

### Íconos oficiales listos en el repositorio
Ya existen en `frontend/public/brand/` y el panel los sirve públicamente en `/brand/`:
- `frontend/public/brand/alostudio-icon-180.png` (`180×180`, PNG, 32 KB)
- `frontend/public/brand/alostudio-icon-192.png` (`192×192`, PNG, 35 KB)
- `frontend/public/brand/alostudio-icon-512.png` (`512×512`, PNG, 178 KB — ideal para Claude y ChatGPT)
- `frontend/public/brand/alostudio-icon-1024.png` (`1024×1024`, PNG, 546 KB — alta resolución)

---

## 2. Cuenta demo y guion de pruebas para revisores

Claude y OpenAI piden credenciales de una **cuenta demo dedicada** con datos ficticios para que sus revisores prueben herramientas de lectura, escritura segura y errores de permiso sin tocar clientes reales.

### Cómo preparar la cuenta demo en AloStudio (5 minutos)
1. Crear una cuenta llamada **«AloStudio Demo Review»** con plan **Pro** o **Max** manual (para que no venza durante la revisión).
2. Crear **dos usuarios** con contraseñas fuertes exclusivas para la revisión:
   - `reviewer-admin@alostudio.com` (rol **Administrador**).
   - `reviewer-operator@alostudio.com` (rol **Operador**).
3. En **Ajustes → Apps OAuth → Conectá tu agente**:
   - Dejar **encendido** *«Los asistentes externos dejan borradores en vez de enviar»* (`draft_mode: true`, viene así de fábrica).
   - Activar *«Permitir que los operadores conecten asistentes externos»* (`allow_operators: true`) para que el revisor pueda probar también el recorte de permisos del rol Operador.
4. Cargar datos de muestra (sin datos reales):
   - 1 bandeja API o chat web («Atención Demo») con el operador asignado como miembro.
   - 3 contactos ficticios (`Lucía Pereira`, `Martín Gómez`, ` Estudio Sur SRL`), 1 empresa, 2 conversaciones abiertas con mensajes recientes, 1 oportunidad en el embudo y 1 cargo pendiente en Cobranzas.

### Casos de prueba sugeridos para pegar en el formulario de revisión
1. **Identidad y guía del producto (solo lectura, `readOnlyHint: true`):**
   - Prompt: *«¿Con qué usuario y cuenta estoy conectado en AloStudio y cómo activo el modo borrador en el panel?»*
   - Esperado: invoca `whoami` y `search_alostudio_help`, devuelve cuenta/rol y el enlace directo a `/accounts/<id>/settings/oauth_apps`.
2. **Lectura de bandeja y cobranzas (`readOnlyHint: true`):**
   - Prompt: *«Mostrame las conversaciones abiertas y el estado de cuenta corriente de Lucía Pereira.»*
   - Esperado: invoca `list_conversations` y `get_contact_account_statement`.
3. **Escritura segura en modo borrador (`operate`):**
   - Prompt: *«Dejale lista una respuesta a Lucía Pereira confirmando que recibimos su comprobante.»*
   - Esperado: invoca `draft_message` (o `send_message`, que con `draft_mode` activo guarda borrador sin enviar al exterior) y devuelve `status: "draft"`; el borrador aparece arriba del cuadro de respuesta en la Bandeja para enviarlo con un clic.
4. **Freno de confirmación obligatoria (`destructiveHint: true` + `anthropic/requiresUserInteraction: true`):**
   - Prompt: *«Unificá el contacto duplicado #3 dentro del #2.»* (o *«Creá una campaña masiva»*).
   - Esperado: el cliente exige siempre confirmación interactiva explícita del usuario antes de llamar a `merge_contacts`, `create_campaign` o `send_whatsapp_template`.
5. **Caso negativo — frontera de permisos por rol:**
   - Conectarse con `reviewer-operator@alostudio.com` (scope máximo `operate`) y pedir: *«Listá o creá una campaña masiva»* o *«Creá un webhook»*.
   - Esperado: el servidor MCP rechaza la llamada con error claro indicando que la herramienta requiere el alcance `'admin_write'`.

---

## 3. Paso a paso por directorio

### 3.1 Directorio de conectores de Claude (Anthropic)
Dónde se gestiona: portal de conectores de Anthropic (`https://claude.ai/directory/manage` / formulario oficial de *Remote MCP Connectors*).

**Qué verifica Anthropic y ya está implementado en AloStudio:**
- Transporte **Streamable HTTP** sobre HTTPS en `POST /mcp` sin redirección `307`.
- **OAuth 2.1 + PKCE (`S256`)**, metadatos `/.well-known/oauth-protected-resource` (con header `WWW-Authenticate` en `401`), `/.well-known/oauth-authorization-server`, soporte de **DCR (`POST /oauth/register`)** y **CIMD**, y URLs de retorno de Claude (`https://claude.ai/api/mcp/auth_callback` y `https://claude.com/api/mcp/auth_callback`) ya incluidas en la lista blanca de DCR.
- Anotaciones en todas las herramientas (`readOnlyHint`, `destructiveHint`, `idempotentHint`) y `_meta: {"anthropic/requiresUserInteraction": true}` en `create_campaign`, `send_whatsapp_template` y `merge_contacts`.

**Pasos para el dueño:**
1. Verificar en producción que `curl -i https://app.alostudio.com/.well-known/oauth-authorization-server` y `curl -i -X POST https://app.alostudio.com/mcp` respondan `200` y `401` con `WWW-Authenticate` respectivamente.
2. Probar primero como conector personalizado en `claude.ai` → *Settings → Connectors → Add custom connector* pegando `https://app.alostudio.com/mcp` y completando el login OAuth con la cuenta demo.
3. Entrar al portal de conectores de Anthropic, cargar los metadatos de la sección 1, subir `alostudio-icon-512.png`, pegar las URLs de `/privacidad` y `/terminos`, y adjuntar las credenciales de la cuenta demo con los 5 casos de prueba de la sección 2.

---

### 3.2 ChatGPT Apps / Conectores MCP (OpenAI)
Dónde se gestiona: **OpenAI Platform** (`https://platform.openai.com` → *Settings / Organization verification* y sección de conectores/apps MCP).

**Qué verifica OpenAI y ya está implementado en AloStudio:**
- Servidor remoto HTTPS con Streamable HTTP en `/mcp`.
- Descubrimiento OAuth 2.1 estándar (RFC 9728 + RFC 8414), PKCE `S256` y rotación de `refresh_token`. ChatGPT se identifica con su ficha **CIMD** (`https://chatgpt.com/oauth/client.json`), de la que se usa el método `none` (cliente público con PKCE); por DCR vuelve a `https://chatgpt.com/connector_platform_oauth_redirect`.
- Separación clara entre herramientas de solo lectura (`readOnlyHint: true`) y acciones de escritura/destructivas (`destructiveHint: true`).

**Pasos para el dueño:**
1. Completar la verificación de identidad/empresa en la organización de OpenAI Platform (requisito previo de OpenAI para publicar conectores públicos).
2. Probar el conector en modo desarrollador desde ChatGPT (*Settings → Connectors → Create*) con `https://app.alostudio.com/mcp` y verificar los 5 casos de la sección 2.
3. Completar la ficha de envío con los metadatos en español e inglés, ícono `alostudio-icon-512.png`, enlaces a `/privacidad` y `/terminos`, y la cuenta demo.

---

### 3.3 Google (Antigravity y Gemini CLI)
Google consume conectores MCP remotos por dos vías complementarias:

1. **Conexión directa en Antigravity App / IDE / CLI (`agy`):**
   - Antigravity usa **CIMD** (`https://antigravity.google/oauth/client-metadata.json`), **DCR** (`POST /oauth/register`) y callback local con puerto dinámico (`http://127.0.0.1:<puerto>/...`), los tres soportados en AloStudio.
   - Configuración lista para documentación pública y clientes:
     ```json
     {
       "mcpServers": {
         "alostudio": {
           "serverUrl": "https://app.alostudio.com/mcp"
         }
       }
     }
     ```
2. **Extensión instalable para Gemini CLI y galerías de extensiones (`gemini extensions install`):**
   - Si se desea publicar una extensión liviana en un repositorio público (p. ej. `github.com/alostudio/alostudio-gemini-extension`) para que aparezca en listados de extensiones de Gemini CLI sin entregar código del producto, basta un repositorio con `gemini-extension.json`:
     ```json
     {
       "name": "alostudio",
       "version": "1.0.0",
       "description": "Conectá tu cuenta de AloStudio (bandeja omnicanal, CRM, cobranzas, agenda y redes).",
       "mcpServers": {
         "alostudio": {
           "httpUrl": "https://app.alostudio.com/mcp"
         }
       }
     }
     ```
   - Los usuarios la instalan con `gemini extensions install https://github.com/alostudio/alostudio-gemini-extension` y autentican por OAuth en el navegador.

---

### Grok (xAI)
Sin directorio propio al que postularse: cada persona lo agrega en `https://grok.com/connectors` → *New Connector* → *Custom* con la URL de `/mcp`. Se registra solo (DCR, público con PKCE) y vuelve a `https://grok.com/connectors-oauth-exchange-code/`, que está en la lista blanca de `app/domains/oauth/service.py`. xAI no documenta esa URL: si la cambia, Grok avisa que no pudo conectar.

---

### 3.4 Registro Oficial de MCP (`registry.modelcontextprotocol.io` — GitHub Copilot y VS Code)
GitHub Copilot y Visual Studio Code alimentan su buscador de servidores MCP (`@mcp` en la vista de extensiones de VS Code y galería de GitHub) directamente desde el **Registro Oficial de MCP**.

El manifiesto validado ya está listo en [`docs/conector/server.json`](./server.json).

**Pasos para el dueño (cuando `app.alostudio.com/mcp` esté en línea):**
1. Instalar la herramienta oficial `mcp-publisher` (binario de `modelcontextprotocol/registry`).
2. Verificar propiedad del dominio `alostudio.com` por DNS (recomendado porque deja el nombre limpio `com.alostudio/alostudio`):
   - Generar par de claves Ed25519 según pide `mcp-publisher login dns --help` y cargar el registro TXT `v=MCPv1; k=ed25519; p=<clave-publica-base64>` en el DNS de `alostudio.com`.
   - *(Alternativa rápida sin tocar DNS: cambiar `"name"` en `server.json` a `"io.github.<tu-org>/alostudio"` y correr `mcp-publisher login github`).*
3. Desde la carpeta `docs/conector/`, revisar que `websiteUrl`, `icons[].src` y `remotes[0].url` apunten al dominio final en `server.json`.
4. Publicar:
   ```bash
   mcp-publisher login dns --domain alostudio.com --private-key <clave-hex>
   mcp-publisher publish
   ```
5. Verificar que aparezca en `https://registry.modelcontextprotocol.io/v0.1/servers?search=alostudio`. VS Code y GitHub Copilot lo indexan automáticamente desde ahí.
