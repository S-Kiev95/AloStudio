# ENCARGO — «Gastos» con su lugar en la barra lateral y un desglose más profundo

Lo hace **Carbon** (Antigravity) en `C:\Users\Zeek\Desktop\AloStudio-gastos`,
rama `feat/gastos-sidebar` (sale de `develop`). Lo revisa Claude; nada de
push.

## Pedido del dueño (2026-12-01)

1. Sacar **Gastos** de Estadísticas y ponerlo como entrada propia en la barra
   lateral, con un **ícono de moneda animado** como el resto de los íconos.
2. Un **desglose más profundo**:
   - **Meta / WhatsApp:** plantillas (por categoría: marketing, utilidad,
     autenticación…), mensajes de servicio, por número, por país, por campaña,
     por plantilla si se puede.
   - **IA:** por uso (agente del panel, IA de clientes, Ayuda «?», resumen de
     llamadas, **llamadas de voz con Gemini**, autorespuestas de Instagram,
     Help Center, escritura asistida, diseño de correos…), por **modelo**
     (OpenAI, Gemini, Groq/NVIDIA, modelo local Free), y **Jev/clasificación**
     (F10) aunque hoy cueste 0: que se vea que se usa y cuánto.
   - Por día, y el total del mes; el mes anterior para comparar.

## Lo que ya existe (leelo antes)

- Página: `frontend/app/accounts/[accountId]/publications/analytics/costs/page.tsx`
  → `frontend/components/usage/costs-view.tsx` (+ `limit-editor.tsx`, test
  `costs-view.test.tsx`). Usa `GET /api/v1/accounts/{id}/usage?month=` y
  `/usage/limits` (`app/domains/usage/router.py`, `service.py`, `limits.py`,
  `ai.py`, `whatsapp.py`, `models.py`).
- Barra lateral: `frontend/components/shell/nav.ts` (la entrada de
  Estadísticas tiene `segment: "publications/analytics"`; ojo con el matching
  de segmentos, ver el comentario cerca de la línea 124) y
  `components/shell/dashboard-shell.tsx`.
- Íconos animados: `frontend/components/shell/app-icons.tsx` y
  `PLAN.iconos-animados.md` (cómo se animan: al pasar el mouse, `app-icon-hover`,
  respeta `prefers-reduced-motion`). El de moneda tiene que seguir el mismo
  estilo (trazo, tamaño, animación corta: por ejemplo la moneda gira o tintinea).
- La IA se registra con `ai_usage(session, account_id, purpose)` en cada uso
  (`grep -rn "ai_usage(" app`). **Revisá qué usos no se registran hoy**
  (llamadas de voz con Gemini en `app/voice/` y `app/domains/calls/`, Jev/
  clasificación en `app/domains/decisions/`, transcripción de notas de voz F8,
  modelo local) y sumalos, con su costo estimado (o 0 si es gratis/local, pero
  contado: llamadas y tokens o minutos de audio).
- Previsiones (F18, del agente B): `components/reports/spend-projection.tsx` y
  `forecast-note.tsx` ya se muestran en Gastos; **mantenelos** donde están
  (junto a cada tope y bajo la gráfica de WhatsApp).
- Notificaciones de gasto: `notificationHref` en `frontend/lib/api/notifications.ts`
  lleva a `/publications/analytics/costs`: actualizalo a la ruta nueva.

## Qué entregar

1. Ruta nueva `frontend/app/accounts/[accountId]/costs/page.tsx` (o el nombre
   que encaje con las demás), y que la vieja redirija a la nueva.
2. Entrada «Gastos» en la barra lateral (solo administradores, como hoy la
   página: si un agente no puede verla, no le mostrés la entrada), con el ícono
   de moneda animado. Sacá Gastos de las pestañas/enlaces de Estadísticas.
3. El desglose de arriba, en el backend (`app/domains/usage/`) y en la página,
   con el estilo del panel (skill `binance-design` / lo que ya usa la página).
   Por día con `MetricChart`, tablas con barras como las de hoy.
4. Textos en los 7 idiomas (`frontend/lib/i18n/messages/*/usage.ts` y donde
   corresponda; `app/core/i18n/` si tocás textos del backend).
5. Pruebas: integración en `tests/integration/test_usage.py` (o un archivo
   nuevo) para el desglose y los usos nuevos registrados; vitest para la página
   y el ícono. Frontend: `cd frontend && npm ci` si falta `node_modules`,
   `npx tsc --noEmit`, `npx vitest run <archivos>`, `npx eslint <archivos>`.
   Backend: `ruff check`, y pytest si Docker está arriba con
   `DATABASE_URL=postgresql+asyncpg://alostudio:alostudio@127.0.0.1:5433/alostudio_test`,
   `DATABASE_URL_SYNC=postgresql+psycopg://alostudio:alostudio@127.0.0.1:5433/alostudio_test`,
   `REDIS_URL=redis://127.0.0.1:6380/15`, `ARQ_REDIS_URL=redis://127.0.0.1:6380/14`
   (127.0.0.1, nunca localhost). Si una migración hace falta, `down_revision` =
   el head actual de develop (`alembic heads`).
6. Un resumen al final en `docs/estudios/gastos-desglose.md`: qué se hizo, qué
   usos se suman ahora al registro, qué se probó y qué falta.

## Reglas

- Trabajá **solo** en `C:\Users\Zeek\Desktop\AloStudio-gastos`.
- `app/domains/usage/` y las notificaciones son del agente A (F6): cambiá lo
  necesario, sin reescribir lo que anda, y anotalo en `PENDIENTES-POR-FASE.md`
  (sección F6) para él.
- Un commit por paso, en español, terminado en
  `Co-Authored-By: Antigravity <noreply@google.com>`.
- Nada de `git push`, `ssh`, `.env*`, staging ni CTC. No te registres en
  servicios ni uses credenciales.
