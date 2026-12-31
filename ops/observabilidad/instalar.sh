#!/usr/bin/env bash
# Instala o actualiza la observabilidad de AloStudio en este servidor.
# Idempotente: se puede correr de nuevo después de cambiar .env o la config.
# No imprime ninguna clave.
set -euo pipefail
cd "$(dirname "$0")"

gen() { openssl rand -hex 24; }

if [ ! -f .env ]; then
  cp .env.example .env
  chmod 600 .env
  echo "Creado .env desde .env.example: revisá SERVIDOR, las URL y LOGS_DIR."
fi

# Completa las claves vacías sin tocar las que ya existen.
for var in GRAFANA_ADMIN_PASSWORD MONITOR_DB_PASSWORD GLITCHTIP_DB_PASSWORD GLITCHTIP_SECRET_KEY GLITCHTIP_ADMIN_PASSWORD; do
  if ! grep -q "^${var}=." .env; then
    sed -i "/^${var}=/d" .env
    echo "${var}=$(gen)" >> .env
  fi
done

set -a
# shellcheck disable=SC1091
. ./.env
set +a

mkdir -p generado
# Sin OTRO_ALOSTUDIO_URL queda ["/login"]: esas dos líneas se sacan.
envsubst '${SERVIDOR} ${ALOSTUDIO_PUBLIC_URL} ${OTRO_ALOSTUDIO_URL}' < prometheus/prometheus.yml.tmpl |
  sed '/\["\/login"\]/,+1d' > generado/prometheus.yml

# Telegram solo si están las dos variables.
if [ -n "${TELEGRAM_BOT_TOKEN:-}" ] && [ -n "${TELEGRAM_CHAT_ID:-}" ]; then
  cp grafana/telegram.yml grafana/provisioning/alerting/telegram.yml
  echo "Alertas por Telegram: activadas."
else
  rm -f grafana/provisioning/alerting/telegram.yml
  echo "Alertas por Telegram: sin configurar (solo se ven en Grafana)."
fi

# Usuario de solo lectura de estadísticas en la base de AloStudio.
docker exec -i "$POSTGRES_CONTAINER" sh -c 'psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<SQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'monitor') THEN
    CREATE ROLE monitor LOGIN;
  END IF;
END \$\$;
ALTER ROLE monitor PASSWORD '${MONITOR_DB_PASSWORD}';
GRANT pg_monitor TO monitor;
SQL
echo "Usuario monitor de Postgres: listo."

docker compose up -d --remove-orphans
# Los dos leen su configuración al arrancar, y un archivo cambiado no los reinicia.
docker compose restart prometheus grafana

# GlitchTip: administrador, organización y proyecto; la DSN queda en .env.
echo -n "Esperando a GlitchTip"
for _ in $(seq 1 60); do
  if curl -sf -o /dev/null http://127.0.0.1:8300/_health/; then break; fi
  echo -n "."; sleep 5
done
echo
GLITCHTIP_ADMIN_EMAIL="${GLITCHTIP_ADMIN_EMAIL:-admin@alostudio.local}"
dsn=$(docker compose exec -T \
  -e GT_ADMIN_EMAIL="$GLITCHTIP_ADMIN_EMAIL" -e GT_ADMIN_PASSWORD="$GLITCHTIP_ADMIN_PASSWORD" \
  glitchtip python manage.py shell < glitchtip_bootstrap.py | sed -n 's/^DSN=//p' | tail -1)
if [ -n "$dsn" ]; then
  sed -i '/^GLITCHTIP_DSN=/d' .env
  echo "GLITCHTIP_DSN=$dsn" >> .env
  echo "GlitchTip: proyecto listo (DSN guardada en .env como GLITCHTIP_DSN)."
else
  echo "GlitchTip: no se pudo crear el proyecto; revisar 'docker compose logs glitchtip'." >&2
fi

echo
echo "Listo. Grafana: $GRAFANA_URL (usuario admin, clave GRAFANA_ADMIN_PASSWORD de .env)."
echo "GlitchTip: $GLITCHTIP_URL ($GLITCHTIP_ADMIN_EMAIL, clave GLITCHTIP_ADMIN_PASSWORD de .env)."
echo "Para que AloStudio mande sus errores: SENTRY_DSN=<GLITCHTIP_DSN> en el .env de AloStudio y reiniciarlo."
