# Pasar Polar a producción (F2 y F19)

Guía paso a paso para que el dueño pase el cobro de AloStudio multitenant de **Polar sandbox** a **Polar producción**, con los planes Basic, Pro, Max, los topes de IA y Base de conocimiento (F19), los créditos de IA y el producto de usuario extra.

> **Importante:** AloStudio lee los planes y sus topes directamente desde los productos activos de tu organización de Polar (en particular su `metadata`). Los IDs de sandbox no existen en producción: al crear los productos nuevos en producción, todos los IDs cambian.

---

## 1. Crear la organización y los ajustes de seguridad en Polar producción

1. Ingresá a **[polar.sh](https://polar.sh)** (producción, **no** `sandbox.polar.sh`).
2. Creá la organización de producción de AloStudio y completá la verificación de pagos/payouts (Stripe Connect / datos fiscales que pide Polar como Merchant of Record).
3. En **Settings → Subscriptions** de la organización de producción:
   - Activá **Prevent trial abuse** (evita que una misma persona/tarjeta repita los 30 días gratis abriendo cuentas nuevas).
   - Dejá **desactivado** *Allow multiple subscriptions* (una suscripción activa por cuenta).
4. En **Settings → Developers → Organization Access Tokens**, creá un token nuevo (ej. `alostudio-prod`) con permisos sobre:
   - `products:read`, `products:write`
   - `checkouts:read`, `checkouts:write`
   - `customers:read`, `customers:write`
   - `customer_sessions:write`
   - `subscriptions:read`, `subscriptions:write`
   - `orders:read`
5. Guardá el token `polar_oat_...` en tu gestor de contraseñas. **Nunca** lo pegues en archivos versionados ni en el chat.

---

## 2. Crear o actualizar los productos con el script idempotente

El script [`ops/polar/sync_polar_products.py`](../../ops/polar/sync_polar_products.py) toma los precios y metadatos de la fuente única [`app/domains/billing/catalog.py`](../../app/domains/billing/catalog.py) y asegura que Polar tenga exactamente las claves que lee `app/domains/billing/service.py`:

| Producto | Precio | Prueba gratis | Metadata clave que carga el script |
|---|---|---|---|
| **Basic** | USD 30/mes | 30 días | `kind=plan`, `plan=basic`, `channels=meta`, `whatsapp_calls=false`, `forecasts=false`, `writing_assist=false`, `usage_cap_usd_cents=200`, `included_users=5`, `knowledge_documents=50`, `knowledge_mb=200`, `knowledge_minutes=60` |
| **Pro** | USD 60/mes | 30 días | `kind=plan`, `plan=pro`, `channels=all`, `whatsapp_calls=false`, `forecasts=true`, `writing_assist=false`, `usage_cap_usd_cents=600`, `included_users=5`, `knowledge_documents=300`, `knowledge_mb=1024`, `knowledge_minutes=300` |
| **Max** | USD 120/mes | Sin prueba | `kind=plan`, `plan=max`, `channels=all`, `whatsapp_calls=true`, `forecasts=true`, `writing_assist=true`, `usage_cap_usd_cents=1500`, `included_users=5`, `knowledge_documents=1000`, `knowledge_mb=3072`, `knowledge_minutes=600` |
| **Créditos de IA** | Monto libre desde USD 5 (sugerido USD 20, pago único) | — | `kind=ai_credits` |
| **Usuario extra** | Por unidad / mes (`unit_based`) | — | `kind=extra_user`, `included_users_base=5` (solo se crea si pasás `--extra-user-price-usd`) |

### Paso 2.1 — Simular sin tocar nada (`--dry-run`)

En PowerShell (Windows):

```powershell
$env:POLAR_ACCESS_TOKEN = "polar_oat_TU_TOKEN_DE_PRODUCCION"
uv run python ops/polar/sync_polar_products.py --server production --dry-run
```

En bash (Linux / VPS):

```bash
POLAR_ACCESS_TOKEN="polar_oat_TU_TOKEN_DE_PRODUCCION" \
  uv run python ops/polar/sync_polar_products.py --server production --dry-run
```

Si ya definiste el precio del usuario extra (por ejemplo USD 4/mes), agregá `--extra-user-price-usd 4`. Si todavía no está definido, el script crea/actualiza Basic, Pro, Max y Créditos de IA y salta `Usuario extra` avisándote cómo correrlo después.

### Paso 2.2 — Aplicar en producción

Cuando el `--dry-run` se vea exacto, sacá la bandera `--dry-run`:

```bash
POLAR_ACCESS_TOKEN="polar_oat_TU_TOKEN_DE_PRODUCCION" \
  uv run python ops/polar/sync_polar_products.py --server production
```

El script es **idempotente**: si lo corrés de nuevo no duplica productos ni archiva precios existentes que coincidan; solo aplica `PATCH` si cambió algún metadato, texto o precio. Al terminar imprime el `product_id` y los `price_ids` de cada producto (usá `--json` si querés guardarlos en un archivo fuera del repo).

> **Recordatorio cuando definas el precio del usuario extra:**
> 1. Actualizá `EXTRA_USER_PRICE_USD_CENTS` en `app/domains/billing/catalog.py` (o definí la variable de entorno `ALOSTUDIO_EXTRA_USER_PRICE_USD_CENTS` en el servidor).
> 2. Volvé a correr el script con `--extra-user-price-usd <monto>` para crear/actualizar el producto `Usuario extra` en Polar producción.

---

## 3. Configurar el webhook de Polar producción

1. En Polar producción, andá a **Settings → Webhooks → Add Endpoint**.
2. **URL:** `https://<tu-dominio-de-produccion>/webhooks/polar` (exactamente el mismo dominio público que tenés en `APP_BASE_URL`).
3. **Eventos a suscribir:**
   - `subscription.created`
   - `subscription.updated`
   - `subscription.active`
   - `subscription.canceled`
   - `subscription.uncanceled`
   - `subscription.revoked`
   - `order.paid`
   - `order.updated`
   - `order.refunded`
4. Al guardar, Polar genera el secreto del webhook (`whsec_...`). Copialo para el paso siguiente.

---

## 4. Cargar la configuración en AloStudio (Ajustes → Instalación)

Ingresá a tu instalación multitenant de AloStudio con tu usuario **superadministrador** y andá a **Ajustes → Instalación → Cobros (Polar)**:

1. **`POLAR_SERVER`**: escribí `production` (antes estaba en `sandbox`).
2. **`POLAR_ACCESS_TOKEN`**: pegá el token de organización de producción (`polar_oat_...`).
3. **`POLAR_WEBHOOK_SECRET`**: pegá el `whsec_...` del webhook de producción creado en el paso 3.
4. Verificá también en **Ajustes → Instalación → Marca** que **`APP_BASE_URL`** sea exactamente `https://<tu-dominio-de-produccion>` (sin barra final): de ahí salen las `success_url` a las que Polar devuelve al cliente tras pagar.
5. Verificá que el servidor tenga `MULTITENANT=true` en el entorno del backend (es una variable de despliegue, no se edita desde el panel).

> **¿Hace falta cargar los `product_id` a mano en AloStudio?**
> No para los planes ni para los créditos: AloStudio consulta `GET /v1/products/` de tu organización de Polar en producción, filtra los productos no-plan (`kind: extra_user`, `kind: ai_credits`) y reconoce los créditos por `metadata.kind == "ai_credits"`. Guardá igual los IDs impresos por el script en tu documentación interna operativa para auditoría y soporte.

---

## 5. Probar una compra real chica y reembolsarla

Antes de abrir el registro público a clientes, hacé una prueba real punta a punta con una cuenta de prueba en producción:

1. Creá una cuenta nueva desde `/registro`, confirmá el correo e iniciá sesión.
2. Verificá que aparezca la pantalla **Elegí un plan** mostrando **Basic (USD 30/mes, 30 días gratis)**, **Pro (USD 60/mes, 30 días gratis)** y **Max (USD 120/mes, sin prueba)** — y que **no** aparezca `Usuario extra` ni `Créditos de IA` como plan.
3. **Prueba de suscripción con prueba gratis (USD 0 hoy):**
   - Elegí **Basic** y completá el checkout de Polar con tu tarjeta real (cobra USD 0 hoy por los 30 días de prueba).
   - Al volver a `/accounts/<id>/settings/billing?checkout_id=...`, confirmá en pocos segundos que la cuenta pasa a **En prueba gratis**, se abre el panel y aparece la barra de consumo de IA de 2.000 créditos (los de la prueba gratis).
   - Verificá en Polar → **Webhooks → Deliveries** que `subscription.created` / `subscription.active` devolvieron HTTP `202`.
   - Verificá en **Ajustes → Base de conocimiento** que aparezcan los topes del plan Basic (`50 documentos`, `200 MB`, `60 min`).
4. **Prueba de compra real chica + reembolso (USD 5 en Créditos de IA):**
   - Desde la misma cuenta, en **Ajustes → Facturación → Créditos de IA**, ingresá **USD 5** (el mínimo real) y tocá **Cargar créditos**.
   - Pagá los USD 5 con tu tarjeta real en Polar producción.
   - Al volver, confirmá que el webhook `order.paid` devolvió HTTP `202` y que tu saldo acreditado figura en **5.000 créditos**.
   - Ahora entrá a **Polar producción → Sales → Orders**, abrí esa orden de USD 5 y tocá **Refund** (reembolso completo).
   - Confirmá en Polar → **Webhooks** que llegó `order.refunded` con HTTP `202` y que en AloStudio la carga quedó marcada como **reembolsada** y el saldo volvió a **USD 0,00**.
5. **Cerrar la suscripción de prueba:**
   - Desde **Ajustes → Facturación → Administrar pago y facturas**, abrí el portal de Polar y cancelá (o revocá desde el panel de Polar) la suscripción de prueba de Basic para que no renueve a los 30 días.
   - Confirmá que al revocar, el panel vuelve a pedir plan (HTTP 402 en la API) sin borrar los datos de la cuenta.

---

## 6. Checklist final antes de abrir ventas

- [ ] `POLAR_SERVER=production`, `POLAR_ACCESS_TOKEN` y `POLAR_WEBHOOK_SECRET` cargados en **Ajustes → Instalación**.
- [ ] `APP_BASE_URL` apunta al dominio HTTPS de producción.
- [ ] **Prevent trial abuse** activado y **Allow multiple subscriptions** desactivado en Polar producción.
- [ ] Prueba real de USD 5 en Créditos de IA cobrada, acreditada y reembolsada con webhook `202`.
- [ ] Suscripción de prueba cancelada/revocada.
- [ ] `ENABLE_ACCOUNT_SIGNUP` encendido en **Ajustes → Instalación → Acceso** cuando decidas abrir el registro público.
