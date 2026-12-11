#!/usr/bin/env bash
# Instala restic en ~/bin (sin sudo), con versión fija y checksum verificado
# contra el SHA256SUMS oficial. Idempotente.

set -Eeuo pipefail

RESTIC_VERSION=0.19.1

BIN="$HOME/bin"
mkdir -p "$BIN"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

if ! "$BIN/restic" version 2>/dev/null | grep -q "restic $RESTIC_VERSION "; then
  base="https://github.com/restic/restic/releases/download/v$RESTIC_VERSION"
  archivo="restic_${RESTIC_VERSION}_linux_amd64.bz2"
  curl -fsSL -o "$tmp/$archivo" "$base/$archivo"
  curl -fsSL -o "$tmp/SHA256SUMS" "$base/SHA256SUMS"
  (cd "$tmp" && grep " $archivo\$" SHA256SUMS | sha256sum -c -)
  # bunzip2 no viene en todas las imágenes de Ubuntu; python3 sí.
  if command -v bunzip2 > /dev/null; then
    bunzip2 -c "$tmp/$archivo" > "$tmp/restic"
  else
    python3 -c 'import bz2, shutil, sys; shutil.copyfileobj(bz2.open(sys.argv[1]), open(sys.argv[2], "wb"))' \
      "$tmp/$archivo" "$tmp/restic"
  fi
  chmod 755 "$tmp/restic"
  mv "$tmp/restic" "$BIN/restic"
fi
"$BIN/restic" version

mkdir -p "$HOME/.config/alostudio-respaldo"
chmod 700 "$HOME/.config/alostudio-respaldo"
echo "Listo. Siguiente paso: docs/operacion/respaldos.md, sección Puesta en marcha."
