#!/bin/bash
# Build the panel and swap it in (staging and production servers).
#
#   ops/frontend-deploy.sh            # after `git pull`
#
# `next build` over the running `.next` leaves the panel without some of its
# pages and scripts for minutes: whoever clicks meanwhile gets a 404 (seen
# on 2026-12-23). So it builds in `.next-build` and swaps the folders, and
# keeps, for the tabs that are still open, the scripts of the version that
# was running and those of the last two days. The one before stays in
# `.next-prev`: to go back, swap it in and restart.
# Libraries that changed are installed in `.next-libs`, for the same reason,
# and the ones before go to `.next-prev/node_modules`: they go back with it.
set -euo pipefail
cd "$(dirname "$0")/../frontend"
SERVICE="${FRONTEND_SERVICE:-alostudio-frontend}"
LOG="${FRONTEND_LOG:-$HOME/logs/frontend-build.log}"

fail() {
  tail -20 "$LOG"
  echo "$1: the panel stays as it was."
  exit 1
}

# The package-lock.json that node_modules was installed from.
INSTALLED=node_modules/.installed-lock.json
if ! cmp -s package-lock.json "$INSTALLED"; then
  rm -rf .next-libs && mkdir .next-libs
  cp package.json package-lock.json .next-libs
  (cd .next-libs && npm ci) > "$LOG" 2>&1 || fail "The libraries could not be installed"
  cp package-lock.json ".next-libs/$INSTALLED"
  mv node_modules .next-libs/before
  mv .next-libs/node_modules node_modules
fi

rm -rf .next-build
# What did not change is not compiled again.
if [ -d .next/cache ]; then mkdir .next-build && cp -a .next/cache .next-build/cache; fi
# Next adds the folder's types to tsconfig.json: that is not a change to keep.
trap 'git checkout -q -- tsconfig.json' EXIT
if ! NEXT_DIST_DIR=.next-build npm run build > "$LOG" 2>&1; then
  if [ -d .next-libs/before ]; then rm -rf node_modules && mv .next-libs/before node_modules; fi
  fail "The build failed"
fi

if [ -d .next/static ]; then
  # A build writes its package.json before its scripts.
  (cd .next/static && find . -type f \( -newer ../package.json -o -mtime -2 \) -print0 | cpio -0pdm --quiet ../../.next-build/static) 2>/dev/null || true
fi
rm -rf .next-prev
[ -d .next ] && mv .next .next-prev
mv .next-build .next
if [ -d .next-libs/before ]; then mkdir -p .next-prev && mv .next-libs/before .next-prev/node_modules; fi
rm -rf .next-libs
systemctl --user restart "$SERVICE"
for _ in $(seq 30); do
  curl -fs -o /dev/null http://127.0.0.1:3000/login && echo "Panel updated." && exit 0
  sleep 1
done
echo "The panel does not answer: check journalctl --user -u $SERVICE"
exit 1
