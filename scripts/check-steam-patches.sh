#!/bin/bash
# Run every preload patch against a real Steam UI, without reloading Steam:
# this says which patches still find their place, and why any doesn't.
#
#   npm run check:steam            the Deck's own Steam
#   npm run check:steam -- beta    Valve's current Deck beta, from its CDN
#   npm run check:steam -- stable  Valve's current Deck stable, from its CDN
#
# DECK_HOST picks the Deck (default steamdeck.local), as for deploy.sh.
set -eu

DIR="$(mktemp -d)"
trap 'rm -rf "$DIR"' EXIT

case "${1:-deck}" in
  deck)
    HOST="deck@${DECK_HOST:-steamdeck.local}"
    echo "==> copying Steam's UI scripts from $HOST"
    ssh "$HOST" 'cd ~/.steam/steam/steamui && tar -czf - *.js' | tar -xzf - -C "$DIR"
    echo "==> $(ssh "$HOST" 'cat ~/.steam/steam/package/beta 2>/dev/null || echo stable') channel"
    UI="$DIR"
    ;;
  beta | stable)
    # The manifest the Deck itself polls; the ubuntu12 ones stopped moving in
    # October 2026.
    CDN="https://client-update.steamstatic.com"
    [ "$1" = beta ] && NAME=steamdeck_publicbeta || NAME=steamdeck_stable
    curl -fsS "$CDN/steam_client_${NAME}_steamrt64" -o "$DIR/manifest"
    VERSION="$(grep -m1 '"version"' "$DIR/manifest" | tr -dc 0-9)"
    ZIP="$(grep -A3 '"steamui_websrc_all"' "$DIR/manifest" | grep -o 'steamui_websrc_all\.zip\.[0-9a-f]*')"
    echo "==> $NAME $VERSION"
    curl -fsS "$CDN/$ZIP" -o "$DIR/ui.zip"
    unzip -q "$DIR/ui.zip" 'steamui/*.js' -d "$DIR"
    UI="$DIR/steamui"
    ;;
  *)
    echo "usage: $0 [deck|beta|stable]" >&2
    exit 2
    ;;
esac

STEAMUI_DIR="$UI" npx vitest run src/preload/steam.check.test.ts
