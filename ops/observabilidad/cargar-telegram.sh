#!/usr/bin/env bash
# Carga el bot de Telegram del Vigilante en el servidor. La corre el dueño
# en su terminal, así el token no pasa por ningún chat:
#
#   ssh -t <usuario>@<servidor> bash AloStudio/ops/observabilidad/cargar-telegram.sh
#
# Pide el token (no se ve al escribirlo), lo prueba, espera un mensaje tuyo
# al bot para saber a qué chat escribir, manda uno de prueba y reinicia
# Grafana para que las alertas salgan por ahí.

set -Eeuo pipefail
umask 077

ENV="${OBSERVABILIDAD_ENV:-$HOME/observabilidad/.env}"
[ -f "$ENV" ] || { echo "No encuentro $ENV"; exit 1; }

api() { # api <método> [curl args...]: sin poner el token en la línea de comandos
  local metodo=$1; shift
  curl -fsS -m 30 -K - "$@" <<< "url = \"https://api.telegram.org/bot$TOKEN/$metodo\""
}

motivo() { # motivo <método>: lo que Telegram dice cuando rechaza una llamada
  curl -sS -m 30 -K - <<< "url = \"https://api.telegram.org/bot$TOKEN/$1\"" |
    python3 -c 'import json,sys; print(json.load(sys.stdin).get("description", "sin detalle"))' 2> /dev/null ||
    echo "sin respuesta"
}

while :; do
  read -r -s -p "Token del bot (de @BotFather, no se ve al escribir): " TOKEN; echo
  TOKEN=$(printf '%s' "$TOKEN" | tr -d '[:space:]')
  [[ "$TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] || { echo "  No parece un token (${#TOKEN} caracteres). Probá de nuevo."; continue; }
  if yo=$(api getMe 2> /dev/null); then
    bot=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["username"])' <<< "$yo")
    echo "  Bot: @$bot"
    break
  fi
  echo "  Telegram no aceptó ese token. Probá de nuevo."
done

# Con un webhook puesto Telegram no entrega los mensajes por getUpdates, y
# sacarlo cortaría a quien lo use (otro sistema con el mismo bot).
if ! api getUpdates > /dev/null 2>&1; then
  echo "  Telegram no deja leer los mensajes de @$bot: $(motivo getUpdates)"
  echo "  Si el bot ya lo usa otro sistema (tiene webhook), creá uno nuevo con"
  echo "  @BotFather para el Vigilante y volvé a correr el script."
  exit 1
fi

echo
echo "Ahora mandale cualquier mensaje a @$bot desde tu Telegram (por ejemplo «hola»)."
CHAT=""
for _ in $(seq 1 60); do
  CHAT=$(api getUpdates 2> /dev/null | python3 -c '
import json, sys
updates = json.load(sys.stdin).get("result", [])
chats = [u["message"]["chat"]["id"] for u in updates if "message" in u]
print(chats[-1] if chats else "")')
  [ -n "$CHAT" ] && break
  sleep 5
done
[ -n "$CHAT" ] || { echo "No llegó ningún mensaje en 5 minutos. Volvé a correr el script."; exit 1; }
echo "  Chat encontrado."

poner() { # poner <variable> <valor>: reemplaza la línea o la agrega
  local tmp; tmp=$(mktemp)
  grep -v "^$1=" "$ENV" > "$tmp" || true
  printf '%s=%s\n' "$1" "$2" >> "$tmp"
  cat "$tmp" > "$ENV"; rm -f "$tmp"
}
poner TELEGRAM_BOT_TOKEN "$TOKEN"
poner TELEGRAM_CHAT_ID "$CHAT"
chmod 600 "$ENV"
# El informe diario del Guardián sale del backend de AloStudio.
APP_ENV="${ALOSTUDIO_ENV:-$HOME/AloStudio/.env}"
if [ -f "$APP_ENV" ]; then
  ENV="$APP_ENV" poner GUARDIAN_TELEGRAM_BOT_TOKEN "$TOKEN"
  ENV="$APP_ENV" poner GUARDIAN_TELEGRAM_CHAT_ID "$CHAT"
  systemctl --user restart alostudio-worker 2> /dev/null || true
fi

api sendMessage --data-urlencode "chat_id=$CHAT" \
  --data-urlencode "text=Vigilante de AloStudio conectado. Por acá llegan las alertas y el informe diario." > /dev/null
echo "  Mensaje de prueba enviado."

(cd "$(dirname "$ENV")" && docker compose up -d --force-recreate grafana > /dev/null 2>&1)
echo "Listo: Grafana reiniciado con el bot. Revisá que te haya llegado el mensaje."
