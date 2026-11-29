#!/bin/bash
# Run every preload patch against the Steam UI the Deck has now, without
# reloading Steam: after a Steam update, on either channel, this says which
# patches still find their place, and why any doesn't.
#
#   npm run check:steam
#
# DECK_HOST picks the Deck (default steamdeck.local), as for deploy.sh.
set -eu

HOST="deck@${DECK_HOST:-steamdeck.local}"
DIR="$(mktemp -d)"
trap 'rm -rf "$DIR"' EXIT

echo "==> copying Steam's UI scripts from $HOST"
ssh "$HOST" 'cd ~/.steam/steam/steamui && tar -czf - *.js' | tar -xzf - -C "$DIR"
echo "==> $(ssh "$HOST" 'cat ~/.steam/steam/package/beta 2>/dev/null || echo stable') channel"

STEAMUI_DIR="$DIR" npx vitest run src/preload/steam.check.test.ts
