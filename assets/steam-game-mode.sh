#!/bin/sh
# Steam's Big Picture inside gamescope, the way a Steam Deck runs it.
#
# This is how DeckyEmu is supported on a Linux desktop. Inside gamescope,
# Steam draws its in-game menu itself and knows which game is in front, so
# every emulator gets the Steam button's menu and the controller, flatpaks
# included. Without gamescope both depend on Steam's overlay loading inside
# the game, which never happens in a flatpak. See sysenv.steam_in_gamescope.
#
# Installed by DeckyEmu on a desktop, with an app-menu entry that runs it. With
# "Always open Steam in Game Mode" on, Steam's own app-menu entry runs it too
# (game_mode.set_always), so it also has to behave as plain `steam` would.

# A steam:// link: the app-menu entry is the handler for those, and they are
# for whichever Steam is running, so they go straight to it.
if [ "$#" -gt 0 ]; then
  exec steam "$@"
fi

# Already in Game Mode: nothing to restart. `steam` hands over to the running
# copy, as clicking the icon of a running Steam always has.
pid=$(cat "$HOME/.steam/steam.pid" 2>/dev/null)
if [ -n "$pid" ] && tr '\0' '\n' < "/proc/$pid/environ" 2>/dev/null \
    | grep -q '^GAMESCOPE_WAYLAND_DISPLAY='; then
  exec steam
fi

# No gamescope: ordinary Steam rather than nothing. The panel says why.
if ! command -v gamescope >/dev/null 2>&1; then
  exec steam
fi

# The primary display's size and refresh rate, so the session fills it at full
# speed: nested gamescope otherwise draws 1280x720 at 60Hz. Read through
# XWayland, which every desktop this targets has: the current mode line
# ("2560x1440  239.88*+") of the primary output, else of the first connected
# one.
mode=$(xrandr --current 2>/dev/null | awk '
  / connected/ { out++; primary = ($0 ~ / primary /); next }
  /^[^ ]/ { out = 0 }
  out && /\*/ { if (primary) { print; done = 1; exit } if (!first) first = $0 }
  END { if (!done && first) print first }
')
size=$(printf '%s\n' "$mode" | awk '{ print $1 }')
rate=$(printf '%s\n' "$mode" | grep -o '[0-9.]*\*' | head -1 | tr -d '*')
width=${size%x*}
height=${size#*x}

args="-e -f"
case "$width$height" in
  *[!0-9]*|"") ;;
  *) args="$args -W $width -H $height" ;;
esac
case "$rate" in
  "") ;;
  *) args="$args -r $(printf '%.0f' "$rate")" ;;
esac

# Steam runs one copy at a time: the one on the desktop has to close first.
if pgrep -x steam >/dev/null 2>&1; then
  steam -shutdown >/dev/null 2>&1
  tries=0
  while pgrep -x steam >/dev/null 2>&1 && [ "$tries" -lt 60 ]; do
    sleep 0.5
    tries=$((tries + 1))
  done
fi

# No -steamos3: on a desktop it moves Steam to the Steam Deck's client branch,
# and that client crashed here (Fedora, Dec 2026).
#
# Not `exec`: a gamescope that fails to start (a driver update, a bad mode)
# would otherwise leave no Steam at all, with the desktop one already closed.
# One that ends within seconds and with an error is taken as that, and ordinary
# Steam starts instead. Leaving Game Mode from Steam's own menu ends gamescope
# with no error, and stays closed.
started=$(date +%s)
# shellcheck disable=SC2086
gamescope $args -- steam -gamepadui
status=$?
if [ "$status" -ne 0 ] && [ $(( $(date +%s) - started )) -lt 20 ]; then
  exec steam
fi
exit "$status"
