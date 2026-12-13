# Informe — Landing de AloStudio, página de precios y Polar en producción

Rama: `feat/landing-precios` (worktree `C:\Users\Zeek\Desktop\AloStudio-neon-landing`).
No se realizó `git push`, ni merge, ni cambios en Polar, Meta, staging ni servidores. No se leyeron ni copiaron archivos `.env` ni se escribieron credenciales.

---

## 1. Qué se hizo

### 1.1 Fuente única de planes, límites y Polar en producción (Backend)
- Se creó el catálogo único de planes en [`app/domains/billing/catalog.py`](../../app/domains/billing/catalog.py) y sus DTOs en [`app/domains/billing/schemas.py`](../../app/domains/billing/schemas.py), reutilizando `CREDIT_MINIMUM_CENTS` y `CREDIT_TIERS` directamente desde `app/domains/billing/service.py` (sin duplicar números en otros archivos):
  - **Basic (USD 10/mes, 30 días de prueba):** 5 usuarios incluidos, canales de Meta (`WhatsApp Cloud API`, `Instagram`, `Facebook Messenger`, `Threads`) + correo, chat web y API; tope mensual de IA **USD 5**; Base de conocimiento **50 documentos / 200 MB / 60 min/mes** de audio y video.
  - **Pro (USD 25/mes, 30 días de prueba):** 5 usuarios incluidos, todos los canales y redes (sumando `Telegram`, `SMS`, `YouTube`, `TikTok`, `LinkedIn`, `X`, `Discord`, `Slack`), predicciones con ML (F18), tope mensual de IA **USD 15**; Base de conocimiento **300 documentos / 1 GB (1024 MB) / 300 min/mes**.
  - **Max (USD 50/mes, sin prueba):** 5 usuarios incluidos, todos los canales y redes, predicciones con ML, **llamadas de WhatsApp e IA de voz**, tope mensual de IA **USD 40**; Base de conocimiento **1.000 documentos / 3 GB (3072 MB) / 600 min/mes**.
  - **Usuario extra (por unidad/mes):** configurable en un único lugar (`EXTRA_USER_PRICE_USD_CENTS` en `app/domains/billing/catalog.py` o mediante la variable de entorno `ALOSTUDIO_EXTRA_USER_PRICE_USD_CENTS`). Mientras siga en `None`, la interfaz lo muestra como **«A consultar»**.
  - **Créditos de IA prepagos:** monto libre desde USD 5, sin vencimiento, con los tramos reales de `billing/service.py` (50 % de USD 5 a 49,99; 65 % de USD 50 a 99,99; 75 % desde USD 100).
- Se expuso el endpoint público de solo lectura `GET /api/v1/billing/plans/public` en [`app/domains/billing/router.py`](../../app/domains/billing/router.py) (montado en [`app/main.py`](../../app/main.py)), siguiendo el patrón DTO → router → service.
- **Arreglos preventivos para Polar en producción en [`app/domains/billing/polar.py`](../../app/domains/billing/polar.py):**
  1. `list_plans()` ahora excluye productos recurrentes con `metadata.kind` distinto de `"plan"` (por ejemplo `kind: extra_user`), evitando que el add-on de usuario extra aparezca como un plan principal en el selector «Elegí un plan».
  2. `_price_of()` ahora prioriza el precio activo de tipo `fixed` antes de tomar el primer elemento de `prices`, evitando mostrar el precio incorrecto si un plan combina tarifa base fija + precio por unidad.
  3. `api_base()` acepta `"production"` y `"prod"` (y registra un warning si recibe un valor desconocido en vez de caer silenciosamente a sandbox).

### 1.2 Landing pública de AloStudio (`/`)
- Se transformó [`frontend/app/page.tsx`](../../frontend/app/page.tsx) en una landing completa en español rioplatense (`vos`) usando el sistema de diseño **Neon** (*The Hand-Bent Neon Room*, modo oscuro y claro, `NeonWordmark` solo para la marca, `Tilt Neon` en encabezados y navegación, `Geologica` en textos y datos tabulares, `Electrode Orange` reservado únicamente a funciones de IA, sin imágenes de stock ni librerías nuevas de UI).
- Incluye únicamente funcionalidades verificadas en el código del panel (`app/domains/help_assistant/ayuda.md`, `frontend/components/shell/nav.ts`, `PENDIENTES-POR-FASE.md`):
  - Encabezado con propuesta de valor, botones **Crear cuenta** (`/registro`), **Iniciar sesión** (`/login`) y **Ver precios** (`/precios`), más una vista previa del panel armada con CSS/SVG (`WorkspacePreview`).
  - Bloques por capacidad: Bandeja unificada y WhatsApp Cloud API con coexistencia por QR; IA en chat, llamadas de voz y Base de conocimiento; CRM (contactos, empresas, agenda con Google Calendar, tareas, oportunidades, presupuestos en PDF y cobranzas); Publicación y calendario en redes + estadísticas; Campañas, encuestas con botones y formularios nativos de WhatsApp (Flows) con estadísticas; Reportes, gastos, conector «Traé tu agente» (MCP/OAuth) y exportación de datos en ZIP.
  - Sección **Cómo funciona** en 4 pasos, **Resumen de precios** consumido desde `GET /api/v1/billing/plans/public`, bloque dedicado de **YouTube, Google y tus datos** (manteniendo los requisitos de verificación anónima de Google y Meta y el texto corto en inglés `lang="en"`), **Preguntas frecuentes** y pie con `LEGAL_PAGES` (`/privacidad`, `/terminos`, `/eliminacion-de-datos`) y correo del operador.
  - Se conservó intacto el `redirect("/accounts")` cuando la persona ya tiene sesión, y se agregó metadata SEO + Open Graph + actualización de [`frontend/app/robots.ts`](../../frontend/app/robots.ts).

### 1.3 Página pública de precios (`/precios`)
- Se creó [`frontend/app/precios/page.tsx`](../../frontend/app/precios/page.tsx) (pública, fuera del guard `/accounts/:path*` del middleware), consumiendo la misma fuente única del backend vía [`frontend/lib/billing/public-plans.ts`](../../frontend/lib/billing/public-plans.ts).
- Muestra las tarjetas de Basic, Pro y Max, el bloque de **Usuarios adicionales por unidad** (5 incluidos + «A consultar» o monto configurado), la tarjeta de **Créditos de IA prepagos** con sus tramos reales, una **tabla comparativa completa** (incluyendo topes de IA y Base de conocimiento F19), la lista de funciones comunes y preguntas frecuentes de facturación con Polar.
- Cada botón de plan lleva a `/registro` sin inventar parámetros de URL (ya que `/registro` solo crea la cuenta y luego `SubscriptionGate` presenta la elección de plan).

### 1.4 Script de Polar producción y guía para el dueño
- Se creó el script idempotente [`ops/polar/sync_polar_products.py`](../../ops/polar/sync_polar_products.py):
  - Importa las definiciones directamente de `app.domains.billing.catalog` y emite exactamente las claves de metadata que lee `app/domains/billing/service.py` (`kind`, `plan`, `channels`, `whatsapp_calls`, `forecasts`, `usage_cap_usd_cents`, `included_users`, `knowledge_documents`, `knowledge_mb`, `knowledge_minutes`, y `kind: ai_credits` / `kind: extra_user`).
  - Soporta `--dry-run` (funciona incluso sin token para inspeccionar payloads, o con token para ver el diff real sin mutar nada), `--server production|sandbox`, `--extra-user-price-usd <monto>` y `--json`.
  - No duplica productos al correrse dos veces y conserva los IDs de precios activos existentes cuando solo cambian textos o metadata.
- Se redactó la guía operativa paso a paso en [`docs/neon-landing/POLAR-PRODUCCION.md`](./POLAR-PRODUCCION.md).

---

## 2. Archivos tocados y creados

**Backend y ops**
- `app/domains/billing/schemas.py` *(nuevo)*
- `app/domains/billing/catalog.py` *(nuevo)*
- `app/domains/billing/polar.py` *(modificado)*
- `app/domains/billing/router.py` *(modificado)*
- `app/main.py` *(modificado)*
- `ops/polar/sync_polar_products.py` *(nuevo)*
- `tests/unit/test_billing_catalog.py` *(nuevo)*
- `tests/unit/test_ops_polar_sync.py` *(nuevo)*

**Frontend**
- `frontend/lib/billing/public-plans.ts` *(nuevo)*
- `frontend/lib/billing/public-plans.test.ts` *(nuevo)*
- `frontend/components/public/public-chrome.tsx` *(nuevo)*
- `frontend/components/public/workspace-preview.tsx` *(nuevo)*
- `frontend/components/public/plans-grid.tsx` *(nuevo)*
- `frontend/app/page.tsx` *(modificado)*
- `frontend/app/page.test.tsx` *(modificado)*
- `frontend/app/precios/page.tsx` *(nuevo)*
- `frontend/app/precios/page.test.tsx` *(nuevo)*
- `frontend/app/robots.ts` *(modificado)*

**Documentación**
- `docs/neon-landing/POLAR-PRODUCCION.md` *(nuevo)*
- `docs/neon-landing/INFORME.md` *(nuevo)*

---

## 3. Cómo se probó

- **Backend — linter y unit tests:**
  - `uv run ruff check app/domains/billing/ app/main.py ops/polar/ tests/unit/test_billing_catalog.py tests/unit/test_ops_polar_sync.py` → `All checks passed!`
  - `uv run pytest tests/unit/test_billing_catalog.py tests/unit/test_ops_polar_sync.py -v` → **8 passed** (verifica catálogo, metadata F2/F19, endpoint anónimo `GET /api/v1/billing/plans/public`, override de usuario extra, filtros de `polar.py` e idempotencia/`--dry-run` del script `ops/polar/sync_polar_products.py` con HTTP mockeado vía `respx`).
  - `uv run python ops/polar/sync_polar_products.py --dry-run` y `--dry-run --extra-user-price-usd 4 --json` → salida verificada sin realizar llamadas externas.
- **Frontend — dependencias aisladas, tipos, lint, tests y build:**
  - `npm ci` ejecutado dentro de `frontend/` de este worktree (sin compartir `node_modules`).
  - `npx tsc --noEmit -p .` → sin errores.
  - `npx eslint app/page.tsx app/page.test.tsx app/precios/page.tsx app/precios/page.test.tsx app/robots.ts components/public/public-chrome.tsx components/public/workspace-preview.tsx components/public/plans-grid.tsx lib/billing/public-plans.ts lib/billing/public-plans.test.ts` → sin errores ni advertencias.
  - `npx vitest run app/page.test.tsx app/precios/page.test.tsx lib/billing/public-plans.test.ts app/privacidad/page.test.tsx app/terminos/page.test.tsx app/eliminacion-de-datos/page.test.tsx` → **6 archivos, 17 tests aprobados**.
  - `npx next build` → compilación de producción verificada en `frontend/`.

---

## 4. Qué queda para el dueño

1. **Revisar visualmente `/` y `/precios`** en modo oscuro, modo claro y celular (con backend y frontend levantados) y ajustar cualquier texto comercial que prefiera cambiar.
2. **Definir el precio mensual del usuario extra** (por encima de los 5 incluidos): cuando esté decidido, actualizar `EXTRA_USER_PRICE_USD_CENTS` en `app/domains/billing/catalog.py` (o definir `ALOSTUDIO_EXTRA_USER_PRICE_USD_CENTS` en el servidor).
3. **Pasar Polar a producción** siguiendo [`docs/neon-landing/POLAR-PRODUCCION.md`](./POLAR-PRODUCCION.md):
   - Crear organización y token en Polar producción (`polar.sh`) con *Prevent trial abuse* encendido y *Allow multiple subscriptions* apagado.
   - Correr `ops/polar/sync_polar_products.py --server production --dry-run` y luego sin `--dry-run` (con `--extra-user-price-usd` cuando esté definido).
   - Crear el webhook hacia `https://<dominio>/webhooks/polar` y cargar `POLAR_SERVER=production`, `POLAR_ACCESS_TOKEN` y `POLAR_WEBHOOK_SECRET` en **Ajustes → Instalación → Cobros (Polar)**.
   - Probar el alta de Basic en prueba gratis + una carga real de USD 5 en Créditos de IA y reembolsarla desde Polar.
4. **Integración git:** revisar los commits de `feat/landing-precios` y hacer merge/push cuando corresponda.
