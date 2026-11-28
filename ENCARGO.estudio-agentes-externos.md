# ENCARGO — Estudio de factibilidad: agentes externos del cliente dentro de AloStudio

Pedido del dueño (2026-11-28): apps nuevas como **OpenBot**
(https://openbot.run/, código en https://github.com/nightly-labs/openbot) usan
las **suscripciones que la persona ya paga** (Claude Code, Codex, Antigravity,
GitHub Copilot…) para darle IA a la app. El dueño quiere algo parecido en
AloStudio: que cada cliente conecte la suscripción de agentes que ya usa para
1. **entender la interfaz** («¿cómo hago tal cosa?», qué tiene que hacer), y
2. que **sus agentes le gestionen cosas dentro de AloStudio** (responder,
   etiquetar, agendar, publicar, cargar datos en el CRM…).

Lo hace **Carbon** (Antigravity). Es un **estudio, no código**: el resultado es
un documento. Lo revisa Claude y después lo lee el dueño.

## Qué investigar

### 1. Cómo funciona OpenBot (con fuentes)

- Leé el sitio y el repositorio. Explicá cómo se conecta cada suscripción:
  ¿lanza la CLI del agente en la máquina de la persona (`claude`, `codex`,
  `agy`, `copilot`)? ¿usa el login OAuth de esos productos y guarda el token?
  ¿usa un protocolo como **ACP** (Agent Client Protocol; ojo: `agy acp` existe
  en esta máquina) o **MCP**? ¿corre en local, en un servidor, o los dos?
- Qué partes son código abierto y con qué licencia; qué se podría reutilizar.
- Cuál es la experiencia del usuario (pasos para conectar, qué ve).

### 2. Condiciones de uso de cada proveedor (lo más importante)

Para Anthropic (Claude Code / suscripción Claude Pro y Max), OpenAI (Codex /
ChatGPT), Google (Antigravity / Gemini) y GitHub Copilot: ¿permiten que **otra
app** use la suscripción de consumo de la persona, sus tokens OAuth o sus
CLI? ¿Qué dicen sus términos sobre uso automatizado, productos de terceros y
reventa? Citá la fuente y la fecha de cada cosa. Distinguí claramente:
- usar la suscripción a través de la **herramienta oficial** del proveedor (la
  persona corre su propia CLI y esa CLI se conecta a AloStudio), de
- que **AloStudio use los tokens** de la suscripción en sus servidores.
Si algo no está claro, decilo así; no lo des por permitido.

### 3. Lo que AloStudio ya tiene (leé el código, no lo cambies)

- **Servidor MCP propio**: `app/mcp/` (herramientas en `app/mcp/tools/`,
  permisos en `app/mcp/permissions.py`, transporte HTTP en `app/mcp/http.py`,
  `README.md`). Revisá cómo se autentica una persona, qué herramientas hay y qué
  falta para que un agente externo (Claude Code, Codex, Antigravity, Copilot)
  lo use sin fricción.
- **Ayuda «?»** y **Agente** del panel: `app/domains/help_assistant/`,
  `app/domains/agent/`, `frontend/components/shell/help-button.tsx`,
  `frontend/components/agent/`. Hoy usan OpenAI (Fast) o Groq/NVIDIA (Free).
- **Apps OAuth / API y MCP** en Ajustes (`frontend/app/accounts/[accountId]/settings/`,
  buscá `oauth` y `mcp`), y `PENDIENTES-POR-FASE.md` (F4 herramientas MCP, F2
  multitenant y facturación).

### 4. Caminos posibles para AloStudio

Evaluá al menos estos, con ventajas, riesgos (legales, de seguridad, de
soporte), esfuerzo y experiencia del usuario:

- **A. «Traé tu agente» por MCP:** la persona agrega AloStudio como servidor
  MCP en su Claude Code / Codex / Antigravity / Copilot (con un instalador de
  un clic, un enlace `claude mcp add …`, OAuth de AloStudio). El agente corre en
  la máquina o la nube de la persona, con su suscripción, y opera AloStudio por
  las herramientas MCP. AloStudio no toca la suscripción.
- **B. Puente local tipo OpenBot / ACP:** una app o extensión en la PC de la
  persona que lanza su CLI de agente y la conecta con el panel de AloStudio (por
  ejemplo, el «?» le pregunta al agente local).
- **C. AloStudio usa el token OAuth de la suscripción en sus servidores.**
- **D. Clave de API propia del cliente** (Anthropic, OpenAI, Google), cargada
  en AloStudio, como alternativa legal a C.
- Cualquier otro que encuentres (por ejemplo, el panel de AloStudio como
  «recurso» o «prompt» MCP para que el agente explique la interfaz).

### 5. Seguridad y multitenant

Permisos por rol (agente vs. administrador), confirmación humana antes de
acciones que escriben o mandan mensajes a clientes, registro de lo que hizo el
agente, límites de uso, datos personales de los contactos (qué sale de
AloStudio hacia el proveedor del agente), y cómo encaja con F2 (varias
cuentas, planes de Polar).

## Qué entregar

`docs/estudios/agentes-externos.md`, en **español**, claro para el dueño (no
técnico de más), con:

1. **Resumen** de una página: qué se puede, qué no, y la recomendación.
2. Cómo funciona OpenBot, con enlaces.
3. Tabla por proveedor: qué permiten sus términos (con cita y enlace) y nivel de
   riesgo.
4. Los caminos A–D (y otros), comparados en una tabla: legalidad, seguridad,
   experiencia, esfuerzo (días estimados), dependencia de terceros.
5. **Recomendación** y un plan por etapas (qué hacer primero, qué después, qué
   no hacer), indicando qué partes de AloStudio cambiarían.
6. Preguntas abiertas que tiene que decidir el dueño.
7. Fuentes consultadas, con fecha.

## Reglas

- Trabajá **solo** en `C:\Users\Zeek\Desktop\AloStudio-carbon`. **No cambies
  código** de la app: solo creá el documento (y, si hace falta, notas en
  `docs/estudios/`).
- Podés leer páginas web y repositorios públicos. **No** te registres en
  servicios, **no** instales OpenBot ni ejecutes su código, **no** conectes
  suscripciones, **no** uses credenciales.
- Nada de `git push`, `ssh`, `.env*`, bases ni contenedores.
- Un commit al final en español (`docs(estudio): ...`), terminado en
  `Co-Authored-By: Antigravity <noreply@google.com>`.
