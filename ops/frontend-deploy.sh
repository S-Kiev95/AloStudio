#!/bin/bash
# Build the panel and swap it in (staging and production servers).
#
#   ops/frontend-deploy.sh            # after `git pull`
#
# `next build` over the running `.next` leaves the panel without some of its
# pages and scripts for minutes: whoever clicks meanwhile gets a 404 (seen
# on 2026-12-23). So it builds in `.next-build` and swaps the folders, and
# keeps the last two days' scripts for the tabs that are still open. The one
# before stays in `.next-prev`: to go back, swap it in and restart.
set -euo pipefail
cd "$(dirname "$0")/../frontend"
SERVICE="${FRONTEND_SERVICE:-alostudio-frontend}"
LOG="${FRONTEND_LOG:-$HOME/logs/frontend-build.log}"

rm -rf .next-build
# What did not change is not compiled again.
if [ -d .next/cache ]; then mkdir .next-build && cp -a .next/cache .next-build/cache; fi
# Next adds the folder's types to tsconfig.json: that is not a change to keep.
trap 'git checkout -q -- tsconfig.json' EXIT
if ! NEXT_DIST_DIR=.next-build npm run build > "$LOG" 2>&1; then
  tail -20 "$LOG"
  echo "The build failed: the panel stays as it was."
  exit 1
fi

if [ -d .next/static ]; then
  (cd .next/static && find . -type f -mtime -2 -print0 | cpio -0pdm --quiet ../../.next-build/static) 2>/dev/null || true
fi
rm -rf .next-prev
[ -d .next ] && mv .next .next-prev
mv .next-build .next
systemctl --user restart "$SERVICE"
for _ in $(seq 30); do
  curl -fs -o /dev/null http://127.0.0.1:3000/login && echo "Panel updated." && exit 0
  sleep 1
done
echo "The panel does not answer: check journalctl --user -u $SERVICE"
exit 1
