# ENCARGO — Implementar «Traé tu agente» (etapas 1 y 2 del estudio)

Lo hace **Carbon** (Antigravity) en `C:\Users\Zeek\Desktop\AloStudio-carbon`,
rama `feat/agentes-externos` (ya creada desde `origin/develop` + tu estudio).
Base: tu propio estudio `docs/estudios/agentes-externos.md`. Lo revisa Claude.

## Decisiones del dueño (2026-11-28)

1. **Planes:** la conexión de agentes externos va en **todos los planes pagos**
   (Basic, Pro, Max), respetando las redes/canales que permite cada plan.
2. **Rol «agente» puede conectar su asistente:** sí, **apagado por defecto**;
   un administrador lo habilita por cuenta, y siempre limitado a sus bandejas,
   contactos y agenda (nunca publicaciones, campañas, ajustes).
   **Además, renombrar el rol «Agente» en la interfaz** porque se confunde con
   «Agente de IA». Nombre elegido: **«Operador» / «Operadores»** (en: Operator,
   pt: Operador, fr: Opérateur, it/de/ja/ko: traducción natural). **Solo cambia
   el texto visible** en los 7 idiomas (frontend y backend `app/core/i18n/`):
   la clave del rol en base y API sigue siendo `agent`. No renombres lo que se
   refiere al Agente de IA.
3. **Envío directo vs borrador:** interruptor por cuenta *«Los asistentes
   externos dejan borradores en vez de enviar»*, **encendido por defecto** en
   cuentas nuevas (el admin lo apaga para envío directo). Campañas, plantillas
   pagas de WhatsApp y `merge_contacts` siempre llevan
   `destructiveHint`/`requiresUserInteraction`, sin importar el interruptor.
4. **Etapa 3 (API Key propia):** NO ahora. No la implementes.
5. **Directorios oficiales:** sí, queremos el conector en Claude (directorio de
   conectores), ChatGPT (apps/conectores), Google (Antigravity / Gemini) y el
   **registro oficial de MCP** (registry.modelcontextprotocol.io, que usan
   GitHub Copilot y VS Code). Vos **preparás** todo lo que piden (metadatos,
   `server.json`, íconos, descripción, políticas, URL de privacidad/términos,
   instrucciones de prueba con cuenta demo) en `docs/conector/` con un paso a
   paso por directorio. **No te registres ni envíes nada**: el envío lo hace el
   dueño.

## Qué implementar

Todo lo de las **Etapas 1 y 2** de la sección 5.2 de tu estudio, más los
arreglos de la 5.1:

- OAuth sin fricción: `POST /oauth/register` (RFC 7591, limitado y con rate
  limit), CIMD, puertos locales dinámicos (RFC 8252 §7.3), metadatos.
- Guía de interfaz en MCP (`search_alostudio_help` + recurso), `ayuda.md` y
  `screens.py` al día (Cobranzas, API y MCP, Apps OAuth, Facturación).
- Seguridad: pool de base reutilizado en `/mcp` (sin doble `NullPool`),
  `mcp_tokens` con hash SHA-256 (migración compatible; los tokens viejos
  siguen andando o se explica cómo se migran), rate limit en Redis
  (`app/core/throttle.py`), anotaciones MCP, tabla `mcp_audit_logs`, marca
  `via: "mcp"` + nombre de la app en los mensajes y que la Bandeja lo muestre
  («Enviado por X vía Claude»).
- Scopes `read` / `operate` / `admin_write` con el interruptor del punto 2.
- Chequeos de plan de Polar (`plan_allows_*`) en las herramientas MCP.
- Aviso de privacidad en `/oauth/authorize` y en Ajustes.
- Pantalla «Conectá tu agente» en Ajustes con Claude, ChatGPT/Codex,
  Antigravity y Copilot/VS Code. Ocultar «API y MCP» a quien no tenga permiso.
- Herramientas faltantes: Cobranzas, Empresas, Etapas y origen del contacto,
  notas de cierre en `resolve_conversation`, `media_id` en `send_message`,
  `get_working_hours` con `read`, arreglo de `assert ctx.user.id` en macros.
- Modo borrador: `draft_message` y el interruptor del punto 3, con el borrador
  visible y enviable con un clic en la Bandeja.
- Lo que hace falta en el proxy (`/mcp`, `/oauth/*`, `/.well-known/oauth-*`):
  **documentalo** en `docs/conector/`, no toques servidores.

## Cuidado: la rama del Agente A

El Agente A tiene sin mezclar `feat/agente-ia`, que ya cambia
`app/mcp/permissions.py`, `context.py`, `service.py` y casi todos los
`app/mcp/tools/*.py` (filtrado por bandeja `user_scoped`, `panel_admin`).
- **No** mezcles esa rama ni copies su código.
- **No** reimplementes el filtrado por bandeja: queda de ellos. Tus scopes
  nuevos tienen que convivir con eso.
- Poné lo nuevo en **archivos nuevos** siempre que puedas (por ejemplo
  `app/mcp/tools/billing.py`, `companies.py`, `help.py`, `app/mcp/audit.py`,
  `app/mcp/scopes.py`) y tocá lo existente lo mínimo, para que el merge sea
  simple. No toques `app/domains/agent/` ni `help-button.tsx`.

## Cómo trabajar

- Un commit por paso, en español, terminando en
  `Co-Authored-By: Antigravity <noreply@google.com>`.
- Migraciones Alembic con `down_revision` al último head de develop.
- Textos en los 7 idiomas (es, en, pt, fr, de, ja, ko… revisá cuáles hay).
- Pruebas: escribí tests de integración (`tests/integration/`) y de frontend
  (vitest). Frontend: `cd frontend && npm ci` si falta `node_modules`, luego
  `npx tsc --noEmit`, `npx vitest run <archivos>` y `npx eslint <archivos>`.
  Backend: `ruff check` y, **si Docker está arriba**, pytest con
  `DATABASE_URL=postgresql+asyncpg://alostudio:alostudio@127.0.0.1:5433/alostudio_test`
  y `REDIS_URL=redis://127.0.0.1:6380/15` (usar 127.0.0.1, nunca localhost),
  de a ~20 archivos. Si Docker no está, decilo en el resumen y no lo des por
  probado.
- Actualizá `PENDIENTES-POR-FASE.md` (F4/F17) con lo hecho y lo que falta.
- Al final, un resumen en `docs/estudios/agentes-externos-implementacion.md`:
  qué se hizo, qué se probó, qué falta, y qué tiene que hacer el dueño.

## Reglas

- Trabajá **solo** en `C:\Users\Zeek\Desktop\AloStudio-carbon`.
- Nada de `git push`, `ssh`, `.env*`, ni tocar staging/CTC.
- No te registres en servicios, no uses credenciales, no envíes formularios.
