# Observabilidad de AloStudio

Etapa 1 de [PLAN.vigilante.md](../../PLAN.vigilante.md): métricas, registros,
errores y alertas, con herramientas existentes que el vigilante (etapa 3) va a
usar por MCP (`mcp-grafana` y el MCP propio de GlitchTip).

| Pieza | Para qué | Dónde (solo en el servidor) |
|---|---|---|
| Grafana | paneles y alertas | `127.0.0.1:3300` → Tailscale `:8445` |
| Loki + Alloy | registros de AloStudio, SSH, fail2ban y contenedores (30 días) | `127.0.0.1:3100` |
| Prometheus + exportadores | servidor, contenedores, Postgres, Redis, ¿responde AloStudio? (30 días) | `127.0.0.1:9090` |
| GlitchTip | errores de Python agrupados (compatible con Sentry) | `127.0.0.1:8300` → Tailscale `:8446` |

Nada queda abierto a internet: Grafana y GlitchTip se ven solo desde la tailnet.
Usa ~1 GB de memoria.

## Instalar o actualizar

```bash
# Copiar esta carpeta al servidor (por ejemplo ~/observabilidad) y:
./instalar.sh            # la primera vez crea .env: revisarlo y correrlo de nuevo
tailscale serve --bg --https=8445 http://127.0.0.1:3300
tailscale serve --bg --https=8446 http://127.0.0.1:8300
```

`instalar.sh` genera las claves en `.env` (nunca las imprime), crea en Postgres
el usuario `monitor` (solo `pg_monitor`), levanta todo y deja la DSN del
proyecto de GlitchTip en `.env` como `GLITCHTIP_DSN`. Esa DSN va como
`SENTRY_DSN` en el `.env` de AloStudio; con eso el backend y el worker mandan
sus errores sin datos personales (`app/core/error_tracking.py`).

En CTC: `SERVIDOR=ctc`, las URL de su Tailscale, `LOGS_DIR` de su usuario y
`REDIS_PASSWORD`; `docker` necesita `sudo` allí.

## Entrar

- **Grafana:** usuario `admin`, clave `GRAFANA_ADMIN_PASSWORD` del `.env` del
  servidor. Panel **AloStudio · Salud**; alertas en **Alertas**.
- **GlitchTip:** `GLITCHTIP_ADMIN_EMAIL` y `GLITCHTIP_ADMIN_PASSWORD` del `.env`.

## Alertas

Están en `grafana/provisioning/alerting/reglas.yml`: AloStudio no responde
(backend, panel o desde internet), Postgres o Redis caídos, disco > 80 %,
memoria < 10 %, procesador > 90 % por 15 min, cola de tareas > 100, ráfaga
de 5xx, muchos errores de Python, certificado por vencer y ataques por SSH.

**Telegram:** crear un bot con @BotFather y correr
`ops/observabilidad/cargar-telegram.sh` en el servidor (en CTC, como root): pide
el token sin mostrarlo, manda un mensaje de prueba y prende las alertas. Sin
eso, las alertas solo se ven en Grafana.

**Vigilar el otro servidor:** un servidor caído entero no puede avisar por sí
mismo. Con la dirección pública del otro en `OTRO_ALOSTUDIO_URL` (en el `.env`,
y `./instalar.sh` de nuevo), este avisa si su página deja de responder o si su
certificado está por vencer.
