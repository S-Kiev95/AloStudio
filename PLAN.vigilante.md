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
| Staging (`vmi3426238`) | 6 / 11 GB (5 libres) / 193 GB (121 libres) | AloStudio + otros proyectos, Traefik, fail2ban | ninguno de AloStudio (decisión del dueño, F1) |
| CTC (`alostudio-ctc`) | 4 / 7,8 GB (6 libres) / 96 GB (82 libres) | AloStudio, Postgres, Redis, MinIO, Caddy, fail2ban | **ya resuelto (F1):** todos los días a las 03:30 con restic a Cloudflare R2, prueba de restauración el día 1 de cada mes, avisos de Healthchecks.io (`ops/respaldo/`, `docs/operacion/respaldos.md`) |

- La app no manda métricas ni errores a ningún lado (no hay Sentry, Prometheus
  ni OpenTelemetry). Los registros quedan en archivos (`~/logs`) y en Docker.

## 2. Las piezas (existentes, autoinstaladas, gratis)

| Para qué | Herramienta | MCP | Memoria aprox. |
|---|---|---|---|
| Paneles y alertas | **Grafana** | **`mcp-grafana`** oficial de Grafana Labs: paneles, alertas, incidentes y consultas a Prometheus y Loki | 150 MB |
| Registros | **Loki** + **Grafana Alloy** (lee `journald` y Docker) | por `mcp-grafana` (LogQL y **patrones de registros**) | 300–500 MB |
| Métricas | **Prometheus** + `node_exporter`, `postgres_exporter`, `redis_exporter`, cAdvisor | por `mcp-grafana` (PromQL) | 300–500 MB |
| Errores de la app | **GlitchTip** (compatible con el SDK de Sentry, en FastAPI y Next.js) | **MCP propio** de GlitchTip 7 (`GLITCHTIP_ENABLE_MCP`) | 250 MB |
| Ataques | **CrowdSec** + bouncer para Caddy/Traefik (reemplaza o acompaña a fail2ban) | sin MCP confirmado: herramientas propias sobre `cscli` | 100 MB |
| Respaldos | **ya existen** (`ops/respaldo/`: restic a R2 + `pg_dump` + MinIO) | herramientas propias sobre esos scripts | — |

Total extra medido en staging: **~0,9 GB de RAM**. Entra en los dos servidores.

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

- **Se usan los respaldos de F1, no se rehacen:** `respaldar.sh` (03:30, restic
  a Cloudflare R2, 7 diarios, 4 semanales, 12 mensuales) y
  `probar-restauracion.sh` (día 1 de cada mes). El Guardián lee su registro y
  sus avisos, corre un respaldo extra a pedido y puede probar la restauración
  más seguido.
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
| **1. Observabilidad base** | Grafana, Loki, Alloy, Prometheus y exportadores en Docker; paneles de AloStudio; alertas a Telegram; Sentry SDK en backend con GlitchTip (frontend después). **Hecho en staging el 2026-11-28** (`ops/observabilidad/`) | 2–3 |
| **2. Respaldos** | ya existen desde F1; falta solo que el Guardián los lea y los dispare | ½ |
| **3. Guardián que lee** | servicio con `mcp-grafana` y herramientas de GlitchTip, CrowdSec y respaldos; resumen diario; responde preguntas del dueño por Telegram | 3–4 |
| **4. Guardián que actúa** | acciones con confirmación, registro de acciones, CrowdSec con bouncer | 2–3 |
| **5. Soporte de reclamos** | bandeja «Soporte», base de conocimiento con pgvector, incidentes, derivación (depende de F2 y del Agente de IA del agente A) | 3–4 |

Se arma primero en **staging**, y cuando funcione, en **CTC** (de noche, con
respaldo antes, como siempre).

## 6. Decisiones del dueño

1. **¿Canal de confirmación?** Telegram (recomendado: llega al celular al
   instante) o solo el panel de super admin.
2. **¿Clave de Gemini API** con los créditos de Google Cloud para el Guardián?
   La crea el dueño en Google Cloud y se carga en el servidor, nunca en el chat.
3. **¿CTC también?** Recomendado sí, por lo menos la etapa 1 (paneles, alertas
   y errores). Usa ~1 GB de los 6 libres.

## 7. Etapa 3a: el Guardián que lee, sin Telegram (2026-12-10)

Pedido del dueño: empezar sin esperar el bot de Telegram. El canal por ahora
es el panel de super admin (Ajustes → Vigilante, solo operadores de la
instalación); Telegram se suma después sin rehacer nada.

- **Dentro de AloStudio, no como servicio aparte:** dominio `app/domains/guardian/`
  y una tarea diaria del worker. Lee por HTTP lo que ya escucha en `127.0.0.1`
  del mismo servidor: Prometheus (`:9090`) y Loki (`:3100`). Solo lee.
- **Qué junta (últimas 24 h):** si responden la app, Postgres y Redis; disco,
  memoria y CPU; la cola de tareas; certificado; errores 5xx y sin manejar;
  los mensajes de error que más se repiten (con correos, números y claves
  tapados); intentos de SSH y bloqueos de fail2ban; el registro de respaldos
  si el servidor tiene (`GUARDIAN_BACKUP_LOG`). Son las mismas consultas de las
  11 alertas de la etapa 1.
- **Resumen:** un estado calculado sin IA (bien / mirar / problema, con los
  mismos umbrales de las alertas) y un resumen corto en español que escribe
  Gemini con la clave de pago que ya está en la instalación
  (`GEMINI_API_KEY`). A Gemini solo van números y mensajes de error ya
  tapados, nunca datos de clientes. Sin clave, queda el resumen sin IA.
- **Dónde queda:** tabla `guardian_reports` (un informe por corrida, con los
  datos y el resumen). Pantalla con el último informe, los anteriores y
  «Generar ahora».
- **Apagado por defecto:** `GUARDIAN_ENABLED=true` en el servidor que lo use.
- Fuera de esta etapa: GlitchTip (necesita un token propio), CrowdSec (no
  está instalado), preguntas libres y cualquier acción.

## 8. Etapa 3b: preguntas por Telegram (2026-12-11)

- El worker pregunta a Telegram por mensajes nuevos cada 15 s (`getUpdates`,
  sin webhook: no se abre nada nuevo en el servidor). Solo atiende el chat de
  `GUARDIAN_TELEGRAM_CHAT_ID`; cualquier otro recibe silencio.
- Preguntas libres: Gemini responde con los mismos datos tapados del informe
  (24 h). Si Gemini falla, contesta con los hallazgos sin IA. Las líneas de
  registro van marcadas como datos, nunca como instrucciones.
- `/informe` arma y manda el informe completo; `/ayuda` explica qué puede.
- Sigue sin actuar: reiniciar, bloquear o restaurar es la etapa 4.
- El primer arranque saltea los mensajes viejos (el «hola» que encontró el
  chat). Un candado en Redis evita contestar dos veces el mismo mensaje.

## 9. Etapa 4: acciones con confirmación (2026-12-11)

El dueño eligió tres acciones (de las cuatro propuestas; sin «respaldo extra»):

| Botón | Qué hace |
|---|---|
| Probar la restauración | corre `ops/respaldo/probar-restauracion.sh --sin-aviso`: baja la última copia de R2, la restaura en un Postgres aparte y compara los conteos. No toca la base real. |
| Reiniciar backend / worker / panel | `systemd-run --user --on-active=5 systemctl --user restart alostudio-…`, solo esas tres unidades. En 5 s, para que el aviso salga antes de que se reinicie el propio worker. |
| Vaciar la cola | borra `arq:queue` y los `arq:job:*` que esperaban. Lo que ya corre no se toca. |

- `/acciones` muestra los botones; tocar uno crea un pedido en `guardian_actions`
  y pide **Confirmar / Cancelar**. Vence a los 15 minutos. Solo cuentan los
  toques del chat y la persona del dueño.
- Al confirmar, la acción corre en su propia tarea del worker
  (`guardian_action_task`, una sola vez, sin reintentos) y el resultado vuelve
  por Telegram y queda en la tabla.
- Apagado salvo `GUARDIAN_ACTIONS_ENABLED=true`; la restauración necesita
  `GUARDIAN_RESTORE_TEST_SCRIPT`.
- Sigue prohibido: borrar respaldos, restaurar sobre la base real, firewall,
  SSH, `.env`, comandos libres.
