#!/usr/bin/env bash
# Instala el modelo de previsiones (TimesFM 2.5, F18) en un servidor de
# AloStudio. Idempotente. Correr desde ~/AloStudio:
#   bash ops/forecast/instalar.sh
# Después: agregar al .env las líneas que imprime al final y reiniciar
# backend y worker (ops/forecast/README.md).

set -Eeuo pipefail

cd "$(dirname "$0")/../.."
UV="${UV:-$HOME/.local/bin/uv}"

# Entorno aparte: torch no entra al .venv de la app.
[ -x .venv-forecast/bin/python ] || "$UV" venv -q -p 3.12 .venv-forecast
"$UV" pip install -q -p .venv-forecast/bin/python \
  -r app/forecast_service/requirements.txt \
  --index-url https://download.pytorch.org/whl/cpu \
  --extra-index-url https://pypi.org/simple \
  --index-strategy unsafe-best-match

# Los pesos (~0,9 GB) se bajan una vez; después corre sin internet.
HF_HUB_DISABLE_PROGRESS_BARS=1 .venv-forecast/bin/python -m app.forecast_service.cli --descargar >/dev/null

# Prueba corta: una serie de juguete.
echo '{"series":[{"id":"a","values":[1,2,3,4,5,6,7,1,2,3,4,5,6,7],"horizon":7}]}' \
  | HF_HUB_DISABLE_PROGRESS_BARS=1 .venv-forecast/bin/python -m app.forecast_service.cli \
  | grep -q '"p50"' || { echo "!! el modelo no respondió" >&2; exit 1; }

echo "Listo. Agregar al .env de AloStudio (la zona, la de la instalación) y"
echo "reiniciar backend y worker:"
echo "FORECAST_PYTHON=$PWD/.venv-forecast/bin/python"
echo "FORECAST_DEFAULT_TIMEZONE=America/Montevideo"
