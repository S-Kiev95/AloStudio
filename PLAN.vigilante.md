# PLAN — El vigilante: monitoreo, respaldos y soporte con IA en el servidor

Pedido y decisiones del dueño (2026-11-28):
- Usar **herramientas existentes** para registros y métricas, **que tengan MCP**,
  y armar encima un agente de IA que viva en el mismo servidor que AloStudio y
  lo cuide.
- El agente hace respaldos y restaura cuando se le pide, atiende reclamos, lee
  los registros, vigila actividad y conexiones sospechosas. Es el soporte.
- Aprobado: lo que puede borrar, restaurar o bloquear pide confirmación del
  dueño; el agente nunca tiene acceso total de administrador.

## 1. Dónde estamos hoy

| Servidor | CPU / RAM / disco | Qué corre | Respaldos |
|---|---|---|---|
| Staging (`vmi3426238`) | 6 / 11 GB (5 libres) / 193 GB (121 libres) | AloStudio + otros proyectos, Traefik, fail2ban | ninguno de AloStudio |
| CTC (`alostudio-ctc`) | 4 / 7,8 GB (6 libres) / 96 GB (82 libres) | AloStudio, Postgres, Redis, MinIO, Caddy, fail2ban | solo los manuales antes de cada migración, en el mismo disco |

- La app no manda métricas ni errores a ningún lado (no hay Sentry, Prometheus
  ni OpenTelemetry). Los registros quedan en `journald` y en Docker.
- **El riesgo más grande hoy:** los respaldos de CTC viven en el mismo disco. Si
  se pierde el servidor, se pierde todo.

## 2. Las piezas (existentes, autoinstaladas, gratis)

| Para qué | Herramienta | MCP | Memoria aprox. |
|---|---|---|---|
| Paneles y alertas | **Grafana** | **`mcp-grafana`** oficial de Grafana Labs: paneles, alertas, incidentes y consultas a Prometheus y Loki | 150 MB |
| Registros | **Loki** + **Grafana Alloy** (lee `journald` y Docker) | por `mcp-grafana` (LogQL y **patrones de registros**) | 300–500 MB |
| Métricas | **Prometheus** + `node_exporter`, `postgres_exporter`, `redis_exporter`, cAdvisor | por `mcp-grafana` (PromQL) | 300–500 MB |
| Errores de la app | **GlitchTip** (compatible con el SDK de Sentry, en FastAPI y Next.js) | API compatible con Sentry: probar el MCP de Sentry contra GlitchTip; si no anda, 3 herramientas propias | 300 MB |
| Ataques | **CrowdSec** + bouncer para Caddy/Traefik (reemplaza o acompaña a fail2ban) | sin MCP confirmado: herramientas propias sobre `cscli` | 100 MB |
| Respaldos | **restic** (cifrado, deduplicado) + `pg_dump` + copia de MinIO | herramientas propias | — |

Total extra: **~1,5 GB de RAM**. Entra en los dos servidores.

Alertas básicas de Grafana a **Telegram** desde el día uno, con o sin el agente:
servidor caído, disco > 80 %, errores 5xx en ráfaga, Postgres sin respuesta,
respaldo que no corrió, certificado por vencer, cola de ARQ trabada.

## 3. Sobre vectorizar los registros

- **Los registros no se vectorizan.** Son texto con estructura y se buscan mejor
  con filtros (LogQL). Para grandes volúmenes, Loki ya agrupa los registros en
  **patrones** («este mensaje con distintos números se repitió 40.000 veces»).
  El agente lee los patrones y las anomalías, no millones de líneas.
- **Sí se vectoriza** el conocimiento: `ayuda.md`, la documentación, los reclamos
  resueltos y los incidentes cerrados con su arreglo. Con **pgvector** en el
  Postgres que ya existe, sin otra base. Así el agente encuentra «esto ya pasó y
  se arregló así».

## 4. El vigilante (lo único propio)

Un servicio Python chico en el servidor (`systemd`, usuario propio sin `sudo`
general), que usa las piezas de arriba como herramientas por MCP.

**Modelo:** Gemini por **API de pago** (Google AI Studio o Vertex) con los
créditos de Google Cloud. No la suscripción personal: eso lo prohíben los
términos, como dice el estudio de Carbon. Para resúmenes simples puede usar el
modelo local Free.

### 4.1 Dos personalidades separadas

Los reclamos los escriben desconocidos, y un atacante puede meter texto en un
reclamo o en los registros para engañar a la IA. Por eso son **dos agentes con
herramientas distintas**:

| | **Guardián** (servidor) | **Soporte** (reclamos) |
|---|---|---|
| Quién le habla | solo el dueño (Telegram y el panel de super admin) | clientes, desde una bandeja «Soporte» de AloStudio |
| Lee | métricas, registros, errores, CrowdSec, estado de respaldos | la base de conocimiento, el estado general («hay una caída»), los errores **de la cuenta de quien reclama** |
| Hace | ver 4.2 | responde, pide datos, crea un incidente para el Guardián, deriva a una persona |
| Nunca | — | restaurar, bloquear, reiniciar, ver datos de otras cuentas |

El Soporte es una bandeja más de AloStudio con el Agente de IA que ya existe
(rama del agente A), más una herramienta para crear incidentes. No se duplica.

### 4.2 Permisos del Guardián

| Nivel | Acciones |
|---|---|
| **Libre** | leer todo; resúmenes diarios; alertar; abrir incidentes; correr el respaldo programado; **probar la restauración** en una base aparte |
| **Con confirmación del dueño** (botón en Telegram o en el panel, vence en 15 min) | restaurar una base o una cuenta; bloquear o desbloquear una IP o un país en CrowdSec; reiniciar un servicio; vaciar una cola trabada; respaldo extra a pedido |
| **Prohibido** | borrar respaldos; cambiar el firewall base, SSH, usuarios o claves; tocar `.env`; ejecutar comandos libres |

Cada acción queda registrada (quién la pidió, quién confirmó, resultado) en una
tabla `guardian_actions` y en Loki.

### 4.3 Respaldos y restauración

- Todas las noches: `pg_dump` de Postgres + copia de los archivos de MinIO, con
  **restic** a un lugar **fuera del servidor** (Backblaze B2, Cloudflare R2 o el
  otro VPS por Tailscale). Se guardan 7 diarios, 4 semanales y 6 mensuales.
- Cada semana el Guardián **restaura el último respaldo en una base aparte** y
  compara el conteo de filas. Un respaldo que no se probó no cuenta.
- **Restaurar:** primero a una base nueva y se verifica; después, con
  confirmación, se cambia. Nunca se pisa la base viva sin otra copia del momento.
- **Restaurar una sola cuenta** (multitenant, F2) es más difícil: se copian sus
  filas desde la base restaurada. Queda para una etapa posterior.

### 4.4 Actividad sospechosa

- Desde CrowdSec y los registros: fuerza bruta en el login, escaneo de rutas,
  picos de 401 y 403, tokens MCP u OAuth usados desde países o IPs nuevas, y
  muchas cuentas creadas desde una misma IP (F2).
- El Guardián resume y propone: «bloquear 1.2.3.4, 3.000 intentos de login en
  10 minutos». CrowdSec ya bloquea solo lo obvio; el Guardián solo **propone**
  lo dudoso.

## 5. Etapas

| Etapa | Qué | Días |
|---|---|---|
| **1. Observabilidad base** | Grafana, Loki, Alloy, Prometheus y exportadores en Docker; paneles de AloStudio; alertas a Telegram; Sentry SDK en backend y frontend con GlitchTip | 2–3 |
| **2. Respaldos** | restic + `pg_dump` + MinIO fuera del servidor, retención, prueba semanal de restauración, alerta si falla | 2 |
| **3. Guardián que lee** | servicio con `mcp-grafana` y herramientas de GlitchTip, CrowdSec y respaldos; resumen diario; responde preguntas del dueño por Telegram | 3–4 |
| **4. Guardián que actúa** | acciones con confirmación, registro de acciones, CrowdSec con bouncer | 2–3 |
| **5. Soporte de reclamos** | bandeja «Soporte», base de conocimiento con pgvector, incidentes, derivación (depende de F2 y del Agente de IA del agente A) | 3–4 |

Se arma primero en **staging**, y cuando funcione, en **CTC** (de noche, con
respaldo antes, como siempre).

## 6. Decisiones del dueño

1. **¿Dónde van los respaldos fuera del servidor?** Backblaze B2 o Cloudflare R2
   (centavos por mes para estos tamaños), o el otro VPS por Tailscale (gratis,
   pero si caen los dos se pierde todo).
2. **¿Canal de confirmación?** Telegram (recomendado: llega al celular al
   instante) o solo el panel de super admin.
3. **¿Clave de Gemini API** con los créditos de Google Cloud para el Guardián?
   La crea el dueño en Google Cloud y se carga en el servidor, nunca en el chat.
4. **¿CTC también?** Recomendado sí, por lo menos las etapas 1 y 2: hoy sus
   respaldos están en el mismo disco.
