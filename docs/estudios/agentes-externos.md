# Estudio de factibilidad: conectar agentes externos del cliente en AloStudio

Fecha del estudio: `2026-11-28`  
Rama: `docs/estudio-agentes-externos` (base `develop`, commit `8ed4879`)  
Autor: Carbon (Antigravity) — solo lectura sobre el código actual, sin modificar la aplicación.

---

## 1. Resumen ejecutivo (qué se puede, qué no y recomendación)

La idea central del pedido —que cada cliente aproveche la IA que ya paga en **Claude, ChatGPT/Codex, Google Antigravity o GitHub Copilot** tanto para **entender cómo usar AloStudio** como para **operar su cuenta** (responder mensajes, etiquetar, agendar citas, publicar en redes, cargar oportunidades en el CRM)— **es viable**, pero hay una línea legal y técnica tajante entre dos maneras opuestas de hacerlo:

### Qué NO se puede hacer
- **AloStudio no puede pedir, guardar ni usar en sus servidores el inicio de sesión (tokens OAuth) de las suscripciones personales del cliente** (Claude Pro/Max, ChatGPT Plus/Pro, Google AI Pro/Ultra con Antigravity, GitHub Copilot).
- **Los cuatro proveedores lo prohíben expresamente en sus términos vigentes a noviembre de 2026** y aplican bloqueos técnicos o cierre de cuentas:
  - **Anthropic** prohíbe ofrecer «Iniciar sesión con Claude.ai» en apps de terceros o enrutar pedidos con suscripciones Free/Pro/Max/Ultra.
  - **Google (Antigravity / Gemini CLI)** declara incumplimiento contractual (*breach of Agreement*) acceder al servicio desde software de terceros con OAuth de Antigravity/Gemini, con suspensión de cuenta.
  - **OpenAI** lanzó el 4 de noviembre de 2026 *Sign in with ChatGPT*, pero sus términos **prohíben guardar tokens en servidores remotos/administrados**, exigen que los pedidos salgan del equipo del usuario, prohíben compartir cuota entre empleados y **prohíben cobrar por la app** para usar esa conexión (incompatible con los planes pagos de AloStudio en Polar).
  - **GitHub Copilot** prohíbe revender o explotar el servicio sin permiso escrito y suspende cuentas que extraen tokens OAuth (`gho_`) fuera de clientes oficiales.
- **Tampoco se puede copiar código de OpenBot**: su repositorio usa la licencia **PolyForm Noncommercial 1.0.0**, que prohíbe todo uso comercial sin pagar licencia a sus dueños (`Synthetify Labs`).

### Qué SÍ se puede hacer (100 % legal y alineado con lo que AloStudio ya construyó)
1. **Camino A — «Traé tu agente» por MCP (recomendado como paso 1 inmediato):**  
   AloStudio **no toca la suscripción del cliente**. Es el agente oficial del cliente (Claude Desktop, Claude Code, `claude.ai`, ChatGPT, Codex CLI, Antigravity o GitHub Copilot) el que se conecta a AloStudio como **servidor MCP**. Lo mejor es que **AloStudio ya tiene hecho el 80 % de este camino**: ya tiene **100 herramientas MCP** en `/mcp` y un **servidor OAuth 2.0 propio** con pantalla de consentimiento y selector de cuenta. Solo faltan ajustes puntuales (registro automático de clientes OAuth RFC 7591/CIMD, puertos locales dinámicos, sumar la guía de interfaz al MCP, permisos finos para agentes no administradores, auditoría y límites por minuto) para que conectar lleve **un clic o un comando**, sin copiar tokens a mano y con **costo USD 0 de IA para AloStudio**.
2. **Para dudas de interfaz («¿cómo hago tal cosa?») adentro mismo del panel web:**  
   No hace falta instalar un puente tipo OpenBot en la PC del cliente. AloStudio **ya resolvió esto en casa** con el botón **«?»** (y la unificación en curso en `feat/agente-ia`), que responde en español, acepta capturas y audios, no inventa pantallas y cuesta **USD 0** en modo *Free* (Qwen local en la VPS o Groq/NVIDIA) o centavos en modo *Fast*. Además, exponiendo esa misma guía (`ayuda.md` + mapa de pantallas) en el servidor MCP, el agente externo del cliente también sabrá guiarlo paso a paso con enlaces directos a cada pantalla.
3. **Camino D — Clave de API comercial propia del cliente (opcional, etapa 3 para cuentas grandes):**  
   Para empresas o agencias que quieran usar **adentro del panel web de AloStudio** su propia cuenta comercial de OpenAI, Anthropic o Google sin comprar créditos de IA en Polar, se puede permitir cargar su **API Key oficial** (pago por uso comercial, no suscripción personal), cifrada por cuenta.

### Recomendación concreta
- **Hacer primero (Etapa 1, ~5–7 días):** cerrar la «última milla» del **Camino A (MCP + OAuth sin fricción + guía de interfaz en MCP)** y endurecer su seguridad (auditoría de qué hizo el agente, permisos separados para rol agente vs. administrador, confirmación en acciones sensibles y tope de pedidos por minuto).
- **Hacer después (Etapa 2, ~4–6 días):** completar las herramientas de negocio que hoy faltan en el MCP (**Cobranzas**, **Empresas**, **Etapas del contacto**, **Notas de cierre**) e integrar un modo **«Borrador / Propuesta pendiente»** para que un agente externo pueda preparar respuestas o envíos sin mandarlos al cliente final hasta que un humano confirme.
- **Dejar como opcional comercial (Etapa 3, ~5–8 días):** **Camino D (API Key propia por cuenta)** solo si clientes del plan **Max** o **Enterprise** lo piden, para no canibalizar la venta de créditos de IA en Polar.
- **No hacer:** **Camino C** (usar tokens OAuth de suscripciones en servidores de AloStudio: ilegal en los 4 proveedores) ni **Camino B** (app de escritorio «puente» tipo OpenBot en la PC del cliente: cara de mantener, riesgosa con Google/Anthropic e incómoda para comercios y equipos que usan celular o varias PCs).

---

## 2. Cómo funciona OpenBot (arquitectura, licencia y experiencia)

**OpenBot** ([openbot.run](https://openbot.run/), repositorio en [github.com/nightly-labs/openbot](https://github.com/nightly-labs/openbot), desarrollado por la empresa polaca *Synthetify Labs sp. z o.o.*) es una aplicación de escritorio «local-first» (Electron + Bun + TypeScript, con apps compañeras para iOS/Android, extensión de navegador y cliente web en `/app`) pensada para tener «compañeros de IA persistentes» trabajando en carpetas locales, canales compartidos y colas de tareas.

### 2.1 Cómo conecta las suscripciones (sin guardar credenciales en una nube propia)
OpenBot **no actúa como un servidor web tradicional que guarda tokens OAuth de todos los usuarios en una base central para llamar a las APIs de IA**. En cambio, **descarga o ejecuta el programa oficial de línea de comandos (CLI) de cada proveedor directamente en la computadora del usuario** (como proceso hijo) y delega el inicio de sesión en esa herramienta oficial (`README.md`, `docs/provider-terms.md`, `docs/architecture/providers.md` y `src/backend/provider-drivers.ts`):

1. **Claude Code (`claude`):** usa el paquete oficial `@anthropic-ai/claude-agent-sdk`, que descarga el binario oficial `claude` sin modificarlo (verifica el hash de integridad de npm). Cuando el usuario toca *Connect*, OpenBot corre `claude auth login --claudeai`, que abre el navegador en la página oficial de Anthropic; el token queda guardado por el propio `claude` en la máquina del usuario y OpenBot solo consulta `claude auth status`.
2. **ChatGPT / Codex (`codex`):** lanza en segundo plano el **Codex App Server** oficial de OpenAI ([learn.chatgpt.com/docs/app-server](https://learn.chatgpt.com/docs/app-server)) en la máquina local y usa el login en navegador o código de dispositivo (`codex-device`) de la propia CLI.
3. **Google Antigravity / Gemini (`agy`), GitHub Copilot (`copilot`), Cursor, Cline, Kimi, Devin, Mistral Vibe y Hermes:** los conecta hablando **ACP (Agent Client Protocol)** ([agentclientprotocol.com](https://agentclientprotocol.com/)), un estándar abierto basado en JSON-RPC por entrada/salida estándar (`stdio`, impulsado originalmente por Zed y adoptado por varios agentes de código, incluido `agy acp` instalado en este equipo):
   - Para **Gemini** (suscripción Google AI Pro o Ultra), OpenBot descarga el ejecutable `agy` de Google Antigravity en la PC del usuario (aclara en su `README.md` que la licencia de Google no les permite incluirlo en su instalador) y lo arranca en modo ACP (`agy acp --stdio` / `--login`). Exige sí o sí navegador en esa misma máquina porque Google devuelve el login a `127.0.0.1`.
   - Para **GitHub Copilot**, descarga la CLI oficial `@github/copilot` y la inicia con `copilot --acp`; la CLI guarda el inicio de sesión en el llavero del sistema operativo.
4. **Cómo le da herramientas al agente:** OpenBot levanta un puente **MCP** local (`McpOAuthProxy` en `127.0.0.1:<puerto>/mcp/<ruta>/<agente>`, `docs/architecture/integrations.md`) que le pasa herramientas al agente sin entregarle siquiera los tokens OAuth crudos de las apps externas conectadas.

> **Advertencia de seguridad del propio OpenBot:** en el encabezado de su `README.md` avisa que corre todos los agentes con `danger-full-access` y `approvalPolicy: never` (pueden leer y borrar archivos, ejecutar comandos y usar el navegador integrado sin pedir permiso en cada paso después del primer cartel).

### 2.2 ¿Corre en local, en un servidor, o los dos?
Corre en **los dos**, pero **siempre en una máquina aislada por cliente**, nunca mezclado en un backend SaaS compartido:
- **En la PC del usuario (modo principal):** instalador `.exe` (Windows), `.dmg` (macOS) o `.AppImage` (Linux). Si el usuario apaga la PC, los agentes se detienen.
- **En un VPS o servidor propio del usuario (*Self-hosted*):** paquete Linux/Docker (`openbot login`) que el usuario instala en su propio servidor y maneja desde el celular o `openbot.run/app` (`docs/self-hosted-server.md`). Aun ahí, Google/Gemini no puede iniciar sesión si el servidor no tiene escritorio gráfico.
- **En un servidor alquilado a OpenBot (*Hosted servers*):** OpenBot cobra aparte por alquilarle a cada cliente una máquina virtual aislada en `boat.dev` que se duerme tras 15–30 minutos sin uso (`docs/hosted-servers.md`). Es decir, alquilan infraestructura por cliente, no usan un servidor multitenant compartido. Incluso así, en su propio documento [`docs/provider-terms.md`](https://github.com/nightly-labs/openbot/blob/main/docs/provider-terms.md) OpenBot admite que **Anthropic no les confirmó que iniciar sesión con suscripción desde OpenBot esté permitido** y califica como de **riesgo alto** que varios miembros de un equipo usen el agente conectado con la suscripción de una sola persona.

### 2.3 Licencia y qué se podría reutilizar
- **No es código abierto (*Open Source*):** el repositorio está bajo **PolyForm Noncommercial License 1.0.0** (`LICENSE`), propiedad de *Synthetify Labs sp. z o.o.* Solo permite uso personal, educativo o sin fines de lucro; **cualquier uso en una empresa comercial exige comprar una licencia comercial** (`licenses@openbot.run`). Solo versiones viejas hasta la `0.1.11` fueron Apache-2.0.
- **Qué podemos reutilizar:** **cero líneas de código de OpenBot**. Sí podemos (y conviene) usar los **protocolos y librerías abiertas estándar** que existen debajo:
  - **MCP (Model Context Protocol):** especificación abierta y librería `fastmcp` (Apache-2.0), que **AloStudio ya usa en producción**.
  - **Estándares OAuth 2.0 / 2.1 para MCP:** RFC 8414, RFC 9728, PKCE S256 (ya implementados en AloStudio), más RFC 7591 (*Dynamic Client Registration*) y CIMD (*Client ID Metadata Documents*).
  - **ACP (Agent Client Protocol):** especificación abierta Apache-2.0, útil como referencia, aunque como veremos en la sección 4 no le conviene a AloStudio obligar a sus clientes a instalar un programa de escritorio.

### 2.4 Cómo es la experiencia del usuario en OpenBot
1. Baja e instala la aplicación de escritorio en su computadora (~cientos de MB, Electron).
2. En la configuración inicial elige qué proveedor tiene (Claude, ChatGPT, Gemini, Copilot…), pulsa **Download** (espera a que baje la CLI oficial) y luego **Connect / Sign in**.
3. Se abre su navegador en la web oficial del proveedor, inicia sesión (o pega un código) y vuelve a OpenBot.
4. Crea agentes con nombre e instrucciones propias y chatea con ellos desde la app de escritorio o, si deja su PC prendida (o paga un servidor alojado), desde el teléfono.

---

## 3. Condiciones de uso de cada proveedor (análisis legal y riesgo)

Para evaluar a cada proveedor separamos con claridad las **dos situaciones**:
- **Uso por herramienta oficial del cliente (Camino A — MCP):** la persona usa su propio Claude, ChatGPT/Codex, Antigravity o Copilot oficial y le conecta el servidor MCP de AloStudio. AloStudio **solo recibe llamadas a sus propias herramientas**; jamás ve credenciales ni tokens del proveedor de IA.
- **AloStudio usa los tokens o envuelve la suscripción del cliente (Caminos B y C):** AloStudio guarda/usa el token OAuth de la suscripción de consumo en sus servidores (C) o distribuye un software propio que envuelve la CLI del cliente para darle IA al panel de AloStudio (B).

### 3.1 Tabla resumen por proveedor

| Proveedor y planes | ¿Cliente conecta su app/CLI oficial al MCP de AloStudio? (Camino A) | ¿AloStudio usa tokens OAuth de la suscripción en sus servidores? (Camino C) | ¿Puente local de AloStudio lanzando la CLI del cliente? (Camino B) | Alternativa oficial para dar IA integrada dentro de AloStudio (Camino D) | Nivel de riesgo si AloStudio toca la suscripción (B / C) |
|---|---|---|---|---|---|
| **Anthropic**<br>*(Claude Free, Pro, Max, Ultra, Team, Enterprise / Claude Code)* | **Sí, permitido.** Soporte oficial nativo (`claude mcp add` y conectores en `claude.ai`). | **Prohibido expresamente.** Prohibido ofrecer login de Claude.ai, guardar tokens de sesión o enrutar planes Pro/Max/Ultra. | **No claro / Riesgo medio-alto.** Exige aceptar *Commercial Terms*, binario intacto y «uso individual ordinario»; prohibido compartir entre empleados. | **API Key** de Claude Console (`Commercial Terms`) o *Claude Platform OAuth (Linked Billing)* **solo** para empresas con organización de API prepaga/facturada (excluye suscripciones). | **Crítico** en servidor (bloqueo técnico + cierre de cuenta) / **Medio-Alto** en puente local. |
| **OpenAI**<br>*(ChatGPT Plus, Pro, Go, Business / Codex CLI)* | **Sí, permitido.** Soporte oficial nativo (`codex mcp add` / `codex mcp login` y conectores). | **Prohibido expresamente.** *Sign in with ChatGPT Terms* (§1 y §3.1) prohíbe guardar tokens en servidores remotos/administrados. | **Restringido e incompatible con cobro.** *SIWC* exige ejecución controlada por el usuario, prohíbe que otro usuario dispare pedidos y **exige que sea gratis (*No charge*)** sin plan pago en la app. | **API Key** de OpenAI Platform bajo *Business Terms* (pago por uso; no entrena modelos con datos del cliente). | **Crítico** en servidor / **Alto** comercialmente (viola cláusula *No charge* con planes Polar). |
| **Google**<br>*(Google Antigravity / Gemini CLI / Google AI Pro y Ultra)* | **Sí, permitido.** Soporte oficial nativo en Antigravity App, IDE y CLI (`agy mcp`, OAuth PKCE, CIMD y DCR). | **Prohibido expresamente.** Usar software o servicios de terceros con OAuth de Antigravity o Gemini CLI viola el acuerdo y suspende la cuenta. | **Prohibido / Riesgo alto.** Los términos prohíben usar el servicio *«in connection with products not provided by us»* o acceder vía herramientas de terceros. | **API Key** de **Google AI Studio** (*Gemini Developer API Paid*) o **Vertex AI** (Google Cloud). | **Crítico** (suspensión de cuenta de Antigravity/Gemini CLI y errores `403`). |
| **GitHub**<br>*(Copilot Free, Pro, Pro+, Business, Enterprise / Copilot CLI)* | **Sí, permitido.** Soporte oficial nativo de servidores MCP personalizados en VS Code, GitHub.com y `copilot` CLI. | **Prohibido.** Extraer tokens OAuth (`gho_`), compartir tokens o revender/explotar el servicio viola *AUP §6* y *API Terms §H* (suspensiones automáticas). | **No claro / Riesgo alto.** Aunque `copilot --acp` y el modo contenedor oficial aceptan PAT por usuario con licencia propia, no autorizan usar Copilot como motor de IA general de un SaaS ajeno ni compartirlo en un equipo. | Modelos por **API comercial** (OpenAI, Azure AI Foundry / GitHub Models con facturación comercial, Anthropic o Google). | **Crítico** con tokens `gho_` en servidor / **Alto** como motor embebido de SaaS. |

### 3.2 Detalle de cláusulas, citas y fechas verificadas

#### 1. Anthropic (Claude Pro / Max / Ultra y Claude Code)
- **Documentos y fechas:** *Consumer Terms of Service* ([anthropic.com/legal/consumer-terms](https://www.anthropic.com/legal/consumer-terms), vigente desde el **8 de octubre de 2025**), *Claude Code — Legal and compliance* ([code.claude.com/docs/en/legal-and-compliance](https://code.claude.com/docs/en/legal-and-compliance), consultado el **28/11/2026**) y *Claude Platform OAuth / Linked billing* ([platform.claude.com/docs/en/manage-claude/oauth-apps/linked-billing](https://platform.claude.com/docs/en/manage-claude/oauth-apps/linked-billing), beta `2026-10-01`, consultado el **28/11/2026**).
- **Qué dicen textualmente:**
  - *Consumer Terms (§2 y §3)*: prohíbe compartir credenciales o hacer disponible la cuenta a otra persona, revender el servicio y acceder por medios automatizados salvo con una clave de API comercial (*«Except when you are accessing our Services via an Anthropic API Key or where we otherwise explicitly permit it, to access the Services through automated or non-human means, whether through a bot, script, or otherwise»*).
  - *Claude Code — Legal and compliance*:
    > *«OAuth authentication is intended exclusively for purchasers of Claude Free, Pro, Max, Ultra, Team, and Enterprise subscription plans and is designed to support ordinary use of Claude Code and other native Anthropic applications.»*  
    > *«Anthropic does not permit third-party developers to offer Claude.ai login into their own applications, or to route requests through Free, Pro, Max, or Ultra plan credentials on behalf of their users. Moreover, developers may not collect, store, or intermediate Claude.ai credentials or session tokens — sign-in to a Claude account must complete through Anthropic's own flow.»*
  - Sobre *Claude Platform OAuth (Linked billing)*: permite que una app comercial facture el consumo de Claude a la cuenta de su cliente, pero **excluye taxativamente las suscripciones**: *«An organization that has only a Claude subscription can't link your app»* (tampoco acepta los créditos promocionales incluidos en planes Max/Ultra/Team; exige una organización de API con prepago o facturación directa en Claude Console).

#### 2. OpenAI (ChatGPT y Codex)
- **Documentos y fechas:** *Terms of Use* ([openai.com/policies/terms-of-use/](https://openai.com/policies/terms-of-use/), vigente desde el **1 de enero de 2026**) y *Sign in with ChatGPT Terms* ([openai.com/policies/sign-in-with-chatgpt-terms/](https://openai.com/policies/sign-in-with-chatgpt-terms/), vigente desde el **4 de noviembre de 2026**, consultados el **28/11/2026**).
- **Qué dicen textualmente:**
  - Los *Terms of Use* generales prohíben compartir credenciales, vender/distribuir los servicios, extraer salidas de forma automática fuera de interfaces permitidas o saltear límites.
  - Los nuevos *Sign in with ChatGPT Terms (SIWC)* —creados justamente para apps que quieren usar el plan de ChatGPT del usuario— fijan **tres candados** que descartan su uso en el backend de AloStudio:
    1. **Prohibido guardar tokens en servidores (§1):** *«Any persistent storage of Authentication Tokens must be local and under the user’s control, not in a remote or managed environment.»*
    2. **Pedidos solo desde el entorno del usuario y sin uso cruzado (§3.1):** *«Requests must originate from the user’s local runtime or a remote runtime only that user controls»* y *«Another user’s activity must not trigger requests to the authenticated user’s account»* (por ejemplo, un mensaje entrante de un contacto o la consulta de otro vendedor del negocio no pueden consumir el plan personal del dueño).
    3. **Prohibido cobrar o exigir suscripción paga en la app (§3.1 *No charge*):** *«Users must be able to use their ChatGPT plan through SIWC without paying you or upgrading to a paid version of your application.»* En AloStudio multitenant (F2), donde la cuenta requiere pagar un plan Basic/Pro/Max en Polar, esta cláusula choca de frente con el modelo comercial.

#### 3. Google (Antigravity, Gemini CLI y Google AI Pro / Ultra)
- **Documentos y fechas:** *Google Antigravity Additional Terms of Service* ([antigravity.google/terms/](https://antigravity.google/terms/), consultado el **28/11/2026**) y *Gemini CLI: License, Terms of Service, and Privacy Notices* ([geminicli.com/docs/resources/tos-privacy/](https://geminicli.com/docs/resources/tos-privacy/), actualizado el **10 de abril de 2026** con nota del **18 de junio de 2026**, consultado el **28/11/2026**).
- **Qué dicen textualmente:**
  - *Google Antigravity Additional Terms of Service*:
    > *«You must not abuse, harm, interfere with, or disrupt the Service. This includes, but is not limited to, using the Service in connection with products not provided by us. Using third party software, tools, or services to access the Service (e.g. using OpenClaw with Antigravity OAuth) is a breach of this Agreement. Such actions may be grounds for suspension or termination of your Antigravity and/or Gemini CLI accounts.»*
  - *Gemini CLI Terms*: repite la misma prohibición expresa (*«Directly accessing the services powering Gemini CLI… using third-party software, tools, or services… is a violation of applicable terms and policies»*) e indica que para herramientas propias o de terceros se debe usar una **API Key de Gemini Developer API (Google AI Studio)** o **Vertex AI**.

#### 4. GitHub Copilot (Copilot Individual / Pro / Business / Enterprise y Copilot CLI)
- **Documentos y fechas:** *GitHub Terms of Service* ([docs.github.com/en/site-policy/github-terms/github-terms-of-service](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service), vigente desde el **27 de abril de 2026**), *GitHub Terms for Additional Products and Features — GitHub Copilot* ([docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#github-copilot](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#github-copilot), vigente desde el **27 de agosto de 2026**), *GitHub Acceptable Use Policies* ([docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies), actualizado el **11 de marzo de 2026**) y repositorio oficial `github/copilot-cli` (consultados el **28/11/2026**).
- **Qué dicen textualmente:**
  - *AUP §6 (Services Usage Limits)*: *«You will not reproduce, duplicate, copy, sell, resell or exploit any portion of the Service, use of the Service, or access to the Service without our express written permission.»*
  - *Terms of Service §H (API Terms)*: *«Abuse or excessively frequent requests to GitHub via the API may result in the temporary or permanent suspension of your Account's access to the API… You may not share API tokens to exceed GitHub's rate limitations.»*
  - En la práctica, reutilizar tokens internos de Copilot (`gho_`) en aplicaciones web ajenas dispara bloqueos automáticos de cuenta. En cambio, usar Copilot desde sus clientes oficiales (VS Code, GitHub.com o `@github/copilot` CLI) conectado al servidor MCP de AloStudio está soportado oficialmente en la documentación de GitHub Copilot CLI (*«ships with GitHub's MCP server by default and supports custom MCP servers to extend capabilities»*).

---

## 4. Punto de partida en AloStudio y comparación de caminos

### 4.1 Qué tiene hoy AloStudio en el código (sin tocar nada)

AloStudio está mucho más adelantado de lo habitual para resolver esto sin copiar a OpenBot:

1. **Servidor MCP propio ya andando en `/mcp` ([app/mcp/](../../app/mcp/)):**
   - Corre embebido dentro de FastAPI en `POST /mcp` usando Streamable HTTP sin estado ([app/mcp/http.py](../../app/mcp/http.py), [app/main.py](../../app/main.py#L427-L429)).
   - Ya registra **100 herramientas** en 11 módulos ([app/mcp/tools/](../../app/mcp/tools/)): conversaciones (15), mensajes y plantillas/catálogo de WhatsApp (9), contactos (8), CRM de oportunidades y actividades (7), citas y productos (7), publicaciones multirred (14), Instagram (9), campañas (3), reportes/etiquetas/bandejas/equipos/macros (10), salud `whoami` (1) y configuración administrativa (17).
   - En modo multitenant (F2), [app/mcp/service.py](../../app/mcp/service.py#L134-L159) **ya verifica que la cuenta tenga un plan activo en Polar** (`has_paid_access`) antes de aceptar cualquier llamada MCP, y el envío de plantillas de WhatsApp ya respeta el tope mensual de gasto en [app/domains/conversations/service.py](../../app/domains/conversations/service.py#L1423-L1426).
2. **Servidor OAuth 2.0 propio ya integrado con el MCP ([app/domains/oauth/](../../app/domains/oauth/)):**
   - Implementa autorización con PKCE (`S256`), tokens `alo_at_` guardados con hash SHA-256, rotación de refresh tokens (`alo_rt_`, 30 días), revocación (RFC 7009), metadatos de descubrimiento (`/.well-known/oauth-authorization-server` y `/.well-known/oauth-protected-resource/mcp`), pantalla de consentimiento con **selector de cuenta** ([frontend/components/oauth/oauth-consent.tsx](../../frontend/components/oauth/oauth-consent.tsx)) y pantallas en **Ajustes → API y MCP** ([mcp-tokens-view.tsx](../../frontend/components/settings/mcp-tokens/mcp-tokens-view.tsx)) y **Ajustes → Apps OAuth** ([oauth-apps-view.tsx](../../frontend/components/settings/oauth-apps/oauth-apps-view.tsx)).
3. **Asistente de Ayuda «?» y Agente del panel ([app/domains/help_assistant/](../../app/domains/help_assistant/), [app/domains/agent/](../../app/domains/agent/)):**
   - El botón **«?»** ([help-button.tsx](../../frontend/components/shell/help-button.tsx)) ya responde «¿cómo hago tal cosa?» sabiendo en qué pantalla está parada la persona, acepta texto, capturas pegadas y audios de hasta 60 s, valida contra las 48 pantallas reales ([screens.py](../../app/domains/help_assistant/screens.py)) para no inventar menús, oculta enlaces de administrador a los agentes, y funciona **gratis** con el modelo *Free* (`llama-server` Qwen3 4B local o Groq/NVIDIA en [app/core/local_llm.py](../../app/core/local_llm.py)) o en 1–3 s con *Fast* (OpenAI, si un administrador lo habilita).
   - El **Agente** ([app/domains/agent/service.py](../../app/domains/agent/service.py)) ya tiene el mecanismo ideal de confirmación humana: prueba cada escritura dentro de un `SAVEPOINT` de base de datos con `rollback` y deja la acción como `pending` hasta que la persona toca **Confirmar** en [pending-action-card.tsx](../../frontend/components/agent/pending-action-card.tsx). En `develop` hoy solo maneja publicaciones (6 herramientas); en la rama paralela `feat/agente-ia` ya se avanzó en unificar el «?» con el Agente y extender ese esquema al resto de dominios.

#### Qué le falta hoy al MCP de AloStudio para que un agente externo se conecte «sin fricción»
1. **Registro automático OAuth (RFC 7591 / CIMD):** en [PLAN.oauth-apps.md](../../PLAN.oauth-apps.md#L166) se dejó fuera el registro dinámico de clientes. Por eso, si hoy alguien ejecuta `claude mcp add --transport http alostudio https://…/mcp`, `codex mcp add` o agrega la URL en Antigravity o VS Code, **el login OAuth automático falla** porque esos clientes buscan `registration_endpoint` (RFC 7591) o `client_id_metadata_document_supported` (CIMD, como usa `https://antigravity.google/oauth/client-metadata.json`).
2. **Puertos locales dinámicos (RFC 8252 §7.3):** [app/domains/oauth/service.py](../../app/domains/oauth/service.py#L388) compara la `redirect_uri` como texto exacto. Las CLIs locales (`claude`, `codex`) abren un puerto libre al azar (`http://127.0.0.1:54321/callback`) en cada login y hoy reciben rechazo.
3. **Rutas públicas en el proxy del servidor:** como anota [PLAN.oauth-apps.md](../../PLAN.oauth-apps.md#L186), falta publicar en el proxy de producción `/mcp`, `/oauth/token`, `/oauth/revoke` y `/.well-known/oauth-*` hacia el backend (y CORS para clientes web).
4. **El MCP todavía no conoce la ayuda de la interfaz:** `/mcp` no expone [ayuda.md](../../app/domains/help_assistant/ayuda.md) ni [screens.py](../../app/domains/help_assistant/screens.py) (que además todavía no incluyen las secciones nuevas de *Cobranzas*, *API y MCP*, *Apps OAuth* y *Facturación*).
5. **Huecos puntuales de negocio en herramientas MCP:** faltan herramientas para **Cobranzas / cuenta corriente** (`app/domains/crm/billing.py`), **Empresas** (`crm/companies.py`), **Etapas y origen del contacto** (`lifecycle/`, `crm/origin.py`), **Notas de cierre** en `resolve_conversation` (si son obligatorias en la cuenta), adjuntos desde la biblioteca de medios (`media_id`) en `send_message`, comentarios de YouTube, y permitir que un token `write` consulte `get_working_hours` antes de agendar una cita.
6. **Fricción en Ajustes y rol de agente:** en Ajustes falta una tarjeta simple *«Conectá tu agente en 1 paso»* con los comandos/botones listos. Además, un usuario con rol **agente** (no administrador) ve *API y MCP* en el menú pero recibe error `401` al abrirlo, y por OAuth solo puede pedir permiso de lectura (`read`), por lo que hoy un vendedor o telefonista no puede usar su propio agente para responder sus conversaciones ni agendar citas.

---

### 4.2 Tabla comparativa de caminos posibles (A–E)

| Camino | Legalidad con proveedores | Seguridad y privacidad | Experiencia del usuario (UX) | Esfuerzo estimado | Dependencia de terceros |
|---|---|---|---|---|---|
| **A. «Traé tu agente» por MCP remoto**<br>*(1 clic / OAuth sobre `/mcp` actual)* | **Alta (100 % legal)** en los 4 proveedores. AloStudio no toca la suscripción. | **Alta** (con los ajustes de la sección 5: scopes por rol, auditoría, rate limit y aviso de datos). | **Muy buena** para quien ya usa Claude, ChatGPT, Antigravity o Copilot (funciona en PC, web y móvil del agente). El chat ocurre en la app del agente, no dentro del panel de AloStudio. | **Bajo: 5 a 7 días** *(80 % ya construido)*. | **Baja:** estándar abierto MCP + OAuth 2.1. Si cambia un agente, el servidor no cambia. |
| **B. Puente local tipo OpenBot / ACP**<br>*(App en la PC del cliente que lanza su CLI y habla con el panel)* | **Riesgosa / Zona gris.** Prohibido en Google Antigravity; dudoso en Anthropic; choca con cláusula *No charge* en OpenAI SIWC. | **Media-Baja.** Exponer un puente local al navegador abre vectores en la PC del usuario y las CLIs tienen acceso al sistema local. | **Mala para clientes de AloStudio.** Obliga a instalar un programa por PC, no anda en el celular ni con la PC apagada, y genera mucho soporte. | **Muy alto: 20 a 35 días** + mantenimiento constante de instaladores Windows/Mac/Linux. | **Muy alta:** se rompe cada vez que `claude`, `codex`, `agy` o `copilot` cambian flags o bloquean wrappers. |
| **C. Usar tokens OAuth de la suscripción en servidores de AloStudio** | **Ilegal / Prohibido** en los 4 proveedores (incumplimiento directo de ToS). | **Crítica.** Custodiar sesiones personales ajenas en el servidor expone cuentas completas de clientes y a AloStudio. | Aparentemente simple el primer día; **pésima** cuando los proveedores bloquean el token (`403`) o suspenden la cuenta personal del cliente. | **No aplica (descartado).** | **Extrema:** sujeto a bloqueos sin aviso previo. |
| **D. Clave de API propia del cliente (BYOK)**<br>*(API Key comercial de OpenAI, Anthropic o Google en Ajustes)* | **Alta (100 % legal)** bajo términos comerciales de API de cada proveedor. | **Alta** si se cifra en base por cuenta, nunca se muestra en claro y solo la toca el administrador. *(Además, por API comercial los proveedores no entrenan con datos).* | **Muy buena dentro del panel** (anda en web y celular para todo el equipo 24/7). Pero **paga por consumo de API**, no usa la suscripción mensual de USD 20. | **Medio: 5 a 8 días** *(adaptar `llm.py` multi-proveedor por cuenta + pantalla en Ajustes)*. | **Baja:** APIs comerciales oficiales y estables. |
| **E. Complemento sobre A: Guía de interfaz en MCP + Modo Borrador** *(Recursos/Prompts MCP + propuestas pendientes)* | **Alta (100 % legal).** Extiende el Camino A con capacidades estándar de MCP. | **Muy alta:** permite que un agente externo proponga respuestas o acciones sin enviarlas al contacto hasta que un humano las apruebe en AloStudio. | **Excelente:** resuelve «¿cómo uso la interfaz?» desde el agente externo con links directos al panel y evita el miedo a que el agente mande un WhatsApp equivocado. | **Bajo: 3 a 4 días** adicionales sobre A. | **Baja:** usa primitivas nativas del protocolo MCP. |

---

### 4.3 Evaluación llana de cada camino

- **Por qué gana A + E (y el «?» actual adentro del panel):**  
  El pedido del dueño tiene dos mitades: *(1)* entender la interfaz y *(2)* que los agentes del cliente gestionen cosas en AloStudio.  
  Adentro del navegador de AloStudio, la mitad *(1)* **ya funciona gratis y rápido** con el botón «?» (modelo Free local/Groq/NVIDIA), sin pedirle ninguna suscripción al cliente. Y para la mitad *(2)* —más responder dudas de interfaz desde afuera—, el cliente que ya paga Claude Pro/Max, ChatGPT Plus/Pro, Antigravity o GitHub Copilot conecta su agente al MCP de AloStudio en medio minuto con OAuth: puede pedirle desde su computadora o desde la app móvil de Claude/ChatGPT *«fijate qué conversaciones urgentes quedaron sin responder hoy, dejame borradores listos y agendame a Juan Pérez mañana a las 15»*, pagando **cero pesos extra** en AloStudio y costándole **cero pesos de IA** a AloStudio.
- **Por qué no conviene copiar la arquitectura de escritorio de OpenBot (Camino B):**  
  OpenBot nació para programadores que trabajan todo el día frente a una computadora con herramientas de código abiertas. Los clientes de AloStudio son negocios, instituciones (como CTC), equipos de ventas y atención al público que entran desde un navegador o un celular. Pedirles que instalen un «Puente AloStudio.exe» en cada máquina, lidien con carteles de seguridad de Windows/macOS y además quedar expuestos a que Google o Anthropic suspendan sus cuentas por usar un wrapper de terceros suma mucho costo y riesgo para ganar muy poco.
- **Dónde sí tiene sentido el Camino D (API Key propia):**  
  No reemplaza la suscripción personal de USD 20/mes, pero es la única vía **100 % legal** para que una empresa mediana o agencia diga: *«quiero que el Agente interno del panel de AloStudio y las autorespuestas corran con mi propia facturación de OpenAI/Anthropic/Google sin límites de créditos de AloStudio»*. Conviene dejarlo para una etapa posterior y pensado para planes altos (Max o Enterprise), porque para cuentas chicas y medianas AloStudio ya tiene armada la venta de **Créditos de IA por Polar** con margen propio del 25 % al 50 %.

---

## 5. Seguridad, multitenant y plan recomendado por etapas

### 5.1 Seguridad, privacidad de contactos y encaje con F2 (Polar)

Antes de promocionar «Conectá tu agente» a clientes reales en multitenant, hay seis puntos de seguridad y negocio que debemos cubrir (varios surgieron al auditar el código actual):

1. **Separar permisos de «Agente de atención» vs. «Administrador»:**
   - Hoy en `develop` hay dos extremos: por OAuth un usuario con rol `agent` solo puede pedir `read` (no puede responder ni agendar), pero si alguien tiene `write` puede publicar en redes o lanzar campañas masivas, y además las herramientas MCP leen **todas las bandejas de la cuenta** sin filtrar a qué bandejas pertenece ese agente (`InboxMember`). *(Nota: en la rama `feat/agente-ia` ya se adelantó el filtrado por bandeja `user_scoped` y la distinción `panel_admin=True`; conviene llevar esa misma regla a todo `/mcp` y OAuth).*
   - **Regla propuesta:** dividir los permisos OAuth/MCP en tres niveles claros:
     - `read`: solo consultar (respetando las bandejas asignadas si el usuario es agente).
     - `inbox_write` (o `operate`): responder conversaciones de sus bandejas, notas privadas, etiquetas, contactos, oportunidades y citas. Un agente puede usarlo **si un administrador de la cuenta activó la opción «Permitir que los agentes conecten asistentes externos»**.
     - `admin_write` (solo administradores): publicaciones en redes, campañas masivas, productos, etiquetas globales y configuración.
2. **Confirmación humana antes de hablarle a un cliente real:**
   - Que un agente externo cree una nota privada o mueva una oportunidad es reversible; que le mande un WhatsApp equivocado a un cliente o dispare una campaña a 500 contactos **no tiene vuelta atrás** (y además cuesta dinero en Meta).
   - **Doble barrera recomendada:**
     1. Marcar cada herramienta MCP con las **anotaciones oficiales del protocolo** (`readOnlyHint: true` en consultas, `destructiveHint: true` en envíos externos/borrados y `_meta: {"anthropic/requiresUserInteraction": true}` en `create_campaign`, `send_whatsapp_template` y `merge_contacts`). Con eso, Claude Code, Antigravity y los clientes compatibles **obligan siempre a que una persona confirme en pantalla**, incluso si tenía el agente en modo automático.
     2. Sumar un modo **«Solo borradores / Con aprobación»** por cuenta o por conexión: cuando está activo, si el agente externo intenta responder una conversación o crear una campaña, AloStudio **no envía el mensaje afuera**, sino que lo guarda como **borrador / propuesta pendiente** en la conversación (o como nota interna) para que el operador humano lo revise y envíe con un clic desde la Bandeja.
3. **Registro de auditoría y autoría visible («¿quién hizo esto?»):**
   - **Hallazgo en el código actual:** hoy `app/mcp/` solo guarda la fecha del último uso del token (`last_used_at`), sin registrar qué herramientas ejecutó el agente. Además, cuando un usuario manda un mensaje a través de una app OAuth ([app/mcp/tools/messages.py](../../app/mcp/tools/messages.py#L226)), queda grabado con su `user_id` igual que si lo hubiera tipeado a mano en la Bandeja, sin rastro de que fue un agente externo. También encontramos que `mcp_tokens` guarda el token en texto plano en la base (a diferencia de `oauth_tokens`, que usa hash SHA-256).
   - **Arreglo:** guardar una tabla liviana `mcp_audit_logs` (fecha, cuenta, usuario, nombre de la app/token, herramienta llamada y resultado, sin guardar secretos), marcar en `additional_attributes` de los mensajes creados por MCP `{"via": "mcp", "app_name": "…"}` para mostrar en la Bandeja *«Enviado por Sofía vía Claude»*, y pasar `mcp_tokens` a hash SHA-256.
4. **Límites de uso (rate limit) y conexiones a la base:**
   - Hoy `/mcp` no tiene límite de pedidos por minuto y abre **dos conexiones nuevas sin pool (`NullPool`)** a PostgreSQL en cada llamada HTTP ([app/mcp/http.py](../../app/mcp/http.py#L59) y [app/mcp/server.py](../../app/mcp/server.py#L67)). Un agente externo trabado en un bucle puede saturar la base de datos.
   - **Arreglo:** reutilizar el pool de conexiones del proceso FastAPI en llamadas HTTP, evitar resolver el mismo token dos veces en el mismo pedido y poner un límite en Redis (`app/core/throttle.py`) por cuenta y token (por ejemplo, **60 lecturas/min y 15 escrituras/min**), alineado con el Paso 4 pendiente de F2.
5. **Datos personales de los contactos (qué sale de AloStudio):**
   - Cuando el cliente usa su propio agente por MCP, los textos de las conversaciones y los datos del contacto (nombre, teléfono, correo) que ese agente consulte **viajan a los servidores del proveedor elegido por el cliente** (Anthropic, OpenAI, Google o GitHub).
   - **Punto delicado:** en las suscripciones individuales de consumo (Claude Pro/Max, ChatGPT Plus, Google Antigravity personal, GitHub Copilot individual), **esos proveedores pueden usar las conversaciones para mejorar o entrenar sus modelos salvo que el usuario lo desactive en los ajustes de su propia cuenta** (en cambio, por API comercial no entrenan por defecto).
   - **Protección para AloStudio:** agregar en la pantalla de consentimiento OAuth (`/oauth/authorize`), en *Ajustes → API y MCP* y en los Términos y Política de Privacidad de F2 (Paso 7) un aviso explícito: *«Al autorizar un asistente externo, los mensajes y contactos que consulte se enviarán al proveedor de ese asistente bajo tu propia cuenta y sus políticas de privacidad. Si usás un plan personal, te recomendamos desactivar el entrenamiento de modelos en los ajustes de tu proveedor.»*
6. **Cómo encaja con varias cuentas y los planes de Polar (F2):**
   - **Varias cuentas:** el flujo OAuth de AloStudio ya resuelve esto de fábrica: al conectar, la persona elige en un selector **a cuál de sus cuentas** le da acceso, y cada conexión queda aislada en esa cuenta (`account_id`).
   - **Planes Basic (USD 10), Pro (USD 25) y Max (USD 50):**
     - Si la suscripción de Polar cae o vence el período de gracia de 7 días, `/mcp` ya corta el acceso automáticamente (`has_paid_access`).
     - Falta un chequeo chico: que las herramientas MCP de publicar o crear bandejas/campañas verifiquen también `plan_allows_network` / `plan_allows_inbox_channel` ([app/domains/billing/service.py](../../app/domains/billing/service.py#L290-L300)), igual que hace la API REST, para que una cuenta *Basic* (solo redes de Meta) no esquive el límite del plan operando por MCP.
     - Económicamente, el **Camino A favorece el margen de todos los planes**: cada cliente que usa su propio Claude/ChatGPT/Antigravity por MCP no gasta un solo centavo del tope mensual de IA incluido por AloStudio (USD 5 / 15 / 40).

---

### 5.2 Plan recomendado por etapas (qué hacer y qué cambiaría en AloStudio)

> **Coordinación con ramas activas:** antes de tocar `app/mcp/` o `app/domains/agent/`, conviene mezclar o coordinar con la rama `feat/agente-ia` del Agente A, que ya avanzó en unificar el «?» con el Agente interno y en permisos por bandeja (`user_scoped`) sobre las herramientas MCP.

#### Etapa 1 — «Traé tu agente» en un clic, seguro y sabiendo explicar la interfaz (~5 a 7 días)
Objetivo: que cualquier cliente con Claude, ChatGPT/Codex, Antigravity o Copilot conecte su cuenta de AloStudio en menos de un minuto, sin copiar tokens, pueda preguntarle cómo hacer cualquier cosa en AloStudio y opere con trazabilidad y límites seguros.

- **Qué cambiaría en AloStudio:**
  1. **OAuth sin fricción ([app/domains/oauth/](../../app/domains/oauth/)):**
     - Sumar `POST /oauth/register` (**RFC 7591**, restringido a apps públicas con PKCE, callbacks locales o dominios conocidos de conectores como Claude/ChatGPT/Antigravity/VS Code, y con límite por IP en Redis) y soporte de **CIMD** (`client_id_metadata_document_supported: true` en `/.well-known/oauth-authorization-server`).
     - Aceptar puertos dinámicos en `http://127.0.0.1:<puerto>/...` y `http://localhost:<puerto>/...` (**RFC 8252 §7.3** en `validate_authorize`).
     - En el VPS/proxy, habilitar el ruteo público de `/mcp`, `/oauth/token`, `/oauth/revoke` y `/.well-known/oauth-*` al backend + encabezados CORS.
  2. **Guía de interfaz en el MCP ([app/domains/help_assistant/](../../app/domains/help_assistant/), [app/mcp/](../../app/mcp/)):**
     - Actualizar `ayuda.md` y `screens.py` sumando *Cobranzas*, *API y MCP*, *Apps OAuth* y *Facturación*.
     - Exponer en el servidor MCP una herramienta de lectura `search_alostudio_help(question)` (y recurso MCP `alostudio://help/manual`) que devuelva la explicación oficial y la URL directa a la pantalla (`/accounts/{id}/...`) según el rol del usuario, más enriquecer `INSTRUCTIONS` en `app/mcp/server.py`.
  3. **Seguridad base del MCP ([app/mcp/](../../app/mcp/), [app/core/throttle.py](../../app/core/throttle.py)):**
     - Reutilizar el pool de base de datos en HTTP (eliminar la doble apertura con `NullPool` entre `BearerGate` y `AuthMiddleware`).
     - Hashear `mcp_tokens` con SHA-256 (migración compatible para tokens nuevos con prefijo `alo_mcp_`).
     - Agregar rate limit en Redis por cuenta/token en `/mcp`, anotaciones MCP (`readOnlyHint`, `destructiveHint`, `anthropic/requiresUserInteraction`), tabla `mcp_audit_logs` y marca `via: "mcp"` en los mensajes enviados.
     - Separar el scope `operate` / `inbox_write` del de administración/publicación y respetar las bandejas asignadas (`InboxMember`) cuando quien autoriza tiene rol `agent`.
  4. **Pantalla «Conectar mi agente» en Ajustes ([frontend/components/settings/](../../frontend/components/settings/)):**
     - Agregar en *Ajustes → Apps OAuth / API y MCP* tarjetas claras con un botón/comando listo para **Claude** (`claude mcp add` y conector web), **ChatGPT / Codex** (`codex mcp add`), **Google Antigravity** (JSON / `agy mcp add`) y **GitHub Copilot / VS Code**, más el aviso de privacidad en `/oauth/authorize` y ocultar *API y MCP* a usuarios no administradores si no tienen permiso.

#### Etapa 2 — Cobertura completa de gestión y «Modo Borrador» (~4 a 6 días)
Objetivo: que el agente externo pueda gestionar de punta a punta el día a día comercial sin huecos y sin riesgo de mandar mensajes no revisados.

- **Qué cambiaría en AloStudio:**
  1. **Herramientas MCP faltantes ([app/mcp/tools/](../../app/mcp/tools/)):**
     - Sumar herramientas para **Cobranzas** (consultar estado de cuenta corriente y registrar pagos/recordatorios borradores de `crm/billing.py`), **Empresas** (`crm/companies.py`), **Etapas del contacto** (`lifecycle/`), **Origen del contacto** (`crm/origin.py`), **Notas de cierre** en `resolve_conversation`, adjuntos con `media_id` en `send_message`, lectura de horarios `get_working_hours` con permiso `read` y chequeos de plan de Polar (`plan_allows_*`). Corregir también el `assert ctx.user.id` en `list_macros`/`execute_macro`.
  2. **Modo Borrador / Confirmación para MCP ([app/domains/conversations/](../../app/domains/conversations/), [app/mcp/tools/messages.py](../../app/mcp/tools/messages.py)):**
     - Agregar herramienta `draft_message(conversation_id, content)` (o interruptor por cuenta *«Los agentes externos dejan borradores en vez de enviar directo»*) para que el texto aparezca listo para revisar y enviar en la Bandeja, igual de seguro que las tarjetas de confirmación del Agente interno.

#### Etapa 3 (Opcional, según demanda comercial) — Clave de API propia por cuenta (Camino D, ~5 a 8 días)
Objetivo: atender a empresas grandes que quieran usar su propia facturación comercial de API adentro del panel web de AloStudio.

- **Qué cambiaría en AloStudio:**
  - Guardar claves cifradas por cuenta (`OpenAI`, `Anthropic`, `Google Gemini API`) editables solo por administradores en Ajustes, adaptar [app/core/llm.py](../../app/core/llm.py) para usar la clave de la cuenta cuando exista, y excluir esas llamadas del descuento de créditos de Polar en [app/domains/usage/limits.py](../../app/domains/usage/limits.py#L259-L270).

#### Qué NO hacer
1. **No guardar ni pedir tokens OAuth de suscripciones de Claude, ChatGPT, Antigravity o Copilot en servidores de AloStudio (Camino C).**
2. **No desarrollar ni mantener un programa instalable de escritorio tipo OpenBot para puentear el botón «?» con CLIs locales (Camino B):** el botón «?» ya funciona gratis en el navegador con el modelo *Free*, y para usar la suscripción del cliente alcanza y sobra el Camino A por MCP.
3. **No copiar código del repositorio de OpenBot** (licencia no comercial).

---

## 6. Preguntas abiertas para decidir con el dueño

1. **¿En qué planes de Polar se incluye la conexión de agentes externos por MCP (Camino A)?**  
   - *Opción recomendada:* incluirla en **todos los planes pagos (Basic, Pro y Max)**, ya que no tiene costo de IA para AloStudio, funciona como diferencial de venta muy fuerte y igual respeta las redes permitidas por cada plan.  
   - *Alternativa:* habilitar solo lectura en *Basic* y lectura + gestión en *Pro* y *Max*.
2. **¿Los empleados con rol «Agente» (no administradores) pueden conectar su propio asistente externo?**  
   - *Opción recomendada:* **sí, pero apagado por defecto en cada cuenta** hasta que un administrador marque *«Permitir que los agentes conecten asistentes externos sobre sus bandejas asignadas»*, y limitado siempre a sus propias bandejas, contactos y agenda (nunca publicaciones, campañas masivas ni ajustes).
3. **¿Envío directo de mensajes a clientes o «Modo Borrador» por defecto en MCP?**  
   - Cuando un agente externo responde por WhatsApp o Instagram vía MCP, ¿preferís que en una cuenta nueva salga el mensaje directo (confiando en la confirmación que muestra Claude/Antigravity/Codex en la pantalla del usuario) o que por defecto quede como **borrador listo para enviar** en la Bandeja hasta que el administrador habilite el envío directo?
4. **¿Hacemos la Etapa 3 (cargar API Key comercial propia del cliente en AloStudio) ahora o la dejamos solo para cuando un cliente Max / Enterprise la pida?**  
   - *Recomendación:* dejarla para después de lanzar F2 en producción, así no complica la interfaz ni compite con la compra de créditos de IA en Polar.
5. **¿Querés publicar el conector de AloStudio en los directorios oficiales (como el directorio de conectores de Claude y Antigravity)?**  
   - Una vez hecha la Etapa 1 (OAuth con DCR/CIMD + términos de privacidad de F2), postular el conector oficial hace que los clientes encuentren «AloStudio» buscando por nombre sin pegar ninguna URL, aunque lleva revisión de cada proveedor (similar a Meta/Google).

---

## 7. Fuentes consultadas (con fecha)

Todas las fuentes externas y del repositorio fueron consultadas el **28 de noviembre de 2026**:

### OpenBot y protocolos de agentes
1. **Sitio oficial de OpenBot:** [https://openbot.run/](https://openbot.run/) — consultado el `2026-11-28`.
2. **Repositorio público de OpenBot (`nightly-labs/openbot`):** [https://github.com/nightly-labs/openbot](https://github.com/nightly-labs/openbot) — archivos `README.md`, `LICENSE` (*PolyForm Noncommercial License 1.0.0*, copyright 2026 Synthetify Labs sp. z o.o.), `NOTICE`, `provider-runtime-blocklist.json`, `docs/provider-terms.md`, `docs/ARCHITECTURE.md`, `docs/architecture/providers.md`, `docs/architecture/integrations.md`, `docs/self-hosted-server.md`, `docs/hosted-servers.md`, `packages/contracts/src/agent-providers.ts` y `src/backend/provider-drivers.ts` — consultados el `2026-11-28`.
3. **Agent Client Protocol (ACP):** [https://agentclientprotocol.com/](https://agentclientprotocol.com/) y verificación local de ayuda `agy acp --help` / `agy mcp --help` — consultados el `2026-11-28`.

### Términos legales y documentación oficial de proveedores
4. **Anthropic — Consumer Terms of Service:** [https://www.anthropic.com/legal/consumer-terms](https://www.anthropic.com/legal/consumer-terms) — vigente desde el `2025-10-08`, consultado el `2026-11-28`.
5. **Anthropic — Claude Code Legal and Compliance:** [https://code.claude.com/docs/en/legal-and-compliance](https://code.claude.com/docs/en/legal-and-compliance) — consultado el `2026-11-28`.
6. **Anthropic — Claude Code MCP Documentation (OAuth, CIMD, DCR, permisos y anotaciones):** [https://code.claude.com/docs/en/mcp](https://code.claude.com/docs/en/mcp) — consultado el `2026-11-28`.
7. **Anthropic — Claude Platform OAuth & Linked Billing (Beta):** [https://platform.claude.com/docs/en/manage-claude/oauth-apps/overview](https://platform.claude.com/docs/en/manage-claude/oauth-apps/overview) y [https://platform.claude.com/docs/en/manage-claude/oauth-apps/linked-billing](https://platform.claude.com/docs/en/manage-claude/oauth-apps/linked-billing) — beta `2026-10-01`, consultados el `2026-11-28`.
8. **OpenAI — Terms of Use:** [https://openai.com/policies/terms-of-use/](https://openai.com/policies/terms-of-use/) — publicado y vigente desde el `2026-01-01`, consultado el `2026-11-28`.
9. **OpenAI — Sign in with ChatGPT Terms (SIWC):** [https://openai.com/policies/sign-in-with-chatgpt-terms/](https://openai.com/policies/sign-in-with-chatgpt-terms/) — vigente desde el `2026-11-04`, consultado el `2026-11-28`.
10. **OpenAI Help Center — Sign in with ChatGPT & Using your ChatGPT plan in other apps and sites:** [https://help.openai.com/en/articles/20001410-sign-in-with-chatgpt](https://help.openai.com/en/articles/20001410-sign-in-with-chatgpt) y [https://help.openai.com/en/articles/20001542-using-your-chatgpt-plan-in-other-apps-and-sites](https://help.openai.com/en/articles/20001542-using-your-chatgpt-plan-in-other-apps-and-sites) — consultados el `2026-11-28`.
11. **Google — Google Antigravity Additional Terms of Service:** [https://antigravity.google/terms/](https://antigravity.google/terms/) — consultado el `2026-11-28`.
12. **Google — Antigravity Documentation (MCP, OAuth, CIMD, DCR y CLI Reference):** [https://antigravity.google/docs/mcp](https://antigravity.google/docs/mcp) y [https://antigravity.google/docs/cli/reference](https://antigravity.google/docs/cli/reference) — consultados el `2026-11-28`.
13. **Google — Gemini CLI: License, Terms of Service, and Privacy Notices:** [https://geminicli.com/docs/resources/tos-privacy/](https://geminicli.com/docs/resources/tos-privacy/) — última actualización `2026-04-10` (con aviso del `2026-06-18`), consultado el `2026-11-28`.
14. **GitHub — GitHub Terms of Service (Secciones H «API Terms» y J «AI Features»):** [https://docs.github.com/en/site-policy/github-terms/github-terms-of-service](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service) — vigente desde el `2026-04-27`, consultado el `2026-11-28`.
15. **GitHub — GitHub Terms for Additional Products and Features (GitHub Copilot):** [https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#github-copilot](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#github-copilot) — vigente desde el `2026-08-27`, consultado el `2026-11-28`.
16. **GitHub — Acceptable Use Policies:** [https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies) — actualizado el `2026-03-11`, consultado el `2026-11-28`.
17. **GitHub Copilot CLI (`github/copilot-cli`):** [https://github.com/github/copilot-cli](https://github.com/github/copilot-cli) — `README.md`, consultado el `2026-11-28`.

### Código y documentación interna de AloStudio relevados
18. **Servidor MCP, OAuth, Asistentes, Facturación y Planes:** `app/mcp/*`, `app/domains/oauth/*`, `app/domains/help_assistant/*`, `app/domains/agent/*`, `app/domains/billing/*`, `app/domains/usage/*`, `app/core/llm.py`, `app/core/local_llm.py`, `app/core/throttle.py`, `app/main.py`, `frontend/components/shell/help-button.tsx`, `frontend/components/agent/*`, `frontend/components/settings/mcp-tokens/*`, `frontend/components/settings/oauth-apps/*`, `INTEGRATIONS.md`, `PLAN.mcp-server.md`, `PLAN.oauth-apps.md`, `PLAN.multitenant.md`, `PLAN.fases-futuras.md` y `PENDIENTES-POR-FASE.md` — revisados en `C:\Users\Zeek\Desktop\AloStudio-carbon` el `2026-11-28`.
