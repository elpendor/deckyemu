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

# The screens, primary first: the order SDL's X11 driver numbers them, so a
# line's position is its --display-index. Read through XWayland, which every
# desktop this targets has. Each line: name, size, refresh rate. Saved for the
# panel, which lists them and writes the one picked to game-mode-display.
here=$(dirname "$0")
screens=$(xrandr --current 2>/dev/null | awk '
  / connected/ { name = $1; primary = ($0 ~ / primary /); next }
  /^[^ ]/ { name = "" }
  name != "" && /\*/ {
    rate = ""
    for (i = 2; i <= NF; i++) if ($i ~ /\*/) { rate = $i; gsub(/[*+]/, "", rate) }
    line = name " " $1 " " rate
    if (primary) first = line; else rest = rest line "\n"
    name = ""
  }
  END { if (first != "") print first; printf "%s", rest }
')
printf '%s\n' "$screens" > "$here/game-mode-screens" 2>/dev/null

# The one picked in the panel, if it is connected; else the primary. Pinned
# with gamescope's SDL backend: its default Wayland one leaves the screen to
# the desktop, which moved Game Mode to whichever screen was clicked last,
# each time a game closed (KDE, Dec 2026). SDL places it once, by index.
wanted=$(cat "$here/game-mode-display" 2>/dev/null)
index=0
chosen=$(printf '%s\n' "$screens" | head -1)
n=0
for name in $(printf '%s\n' "$screens" | awk '{ print $1 }'); do
  if [ -n "$wanted" ] && [ "$name" = "$wanted" ]; then
    index=$n
    chosen=$(printf '%s\n' "$screens" | sed -n "$((n + 1))p")
  fi
  n=$((n + 1))
done
size=$(printf '%s\n' "$chosen" | awk '{ print $2 }')
rate=$(printf '%s\n' "$chosen" | awk '{ print $3 }')
width=${size%x*}
height=${size#*x}

# The size and refresh rate, so the session fills the screen at full speed:
# nested gamescope otherwise draws 1280x720 at 60Hz.
args="-e -f"
case "$width$height" in
  *[!0-9]*|"") ;;
  *) args="$args -W $width -H $height" ;;
esac
case "$rate" in
  ""|*[!0-9.]*) ;;
  *) args="$args -r $(printf '%.0f' "$rate")" ;;
esac
pin=""
if [ -n "$chosen" ]; then
  pin="--backend sdl --display-index $index"
fi

# Steam runs one copy at a time: the one on the desktop has to close first.
# A defunct `steam` is not a running one: counted, it held this 30 s.
steam_running() {
  for pid in $(pgrep -x steam 2>/dev/null); do
    state=$(sed 's/.*) //' "/proc/$pid/stat" 2>/dev/null | cut -c1)
    [ -n "$state" ] && [ "$state" != Z ] && return 0
  done
  return 1
}
if steam_running; then
  steam -shutdown >/dev/null 2>&1
  tries=0
  while steam_running && [ "$tries" -lt 60 ]; do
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
#
# Pinned first. A gamescope that cannot start that way (a build without the
# SDL backend, no X11) is tried the default way, which only loses the pin.
# SDL_VIDEODRIVER is for gamescope's own window; Steam and the games inside
# do not get it.
#
# Steam's "Switch to Desktop": the panel leaves this mark and closes Steam
# (game_mode.leave), and Steam's usual window opens, as on a Deck.
mark="$here/game-mode-to-desktop"
rm -f "$mark"
to_desktop() {
  if [ -e "$mark" ]; then
    rm -f "$mark"
    exec steam
  fi
}
ended_early() {
  [ "$status" -ne 0 ] && [ $(( $(date +%s) - started )) -lt 20 ]
}
if [ -n "$pin" ]; then
  started=$(date +%s)
  # shellcheck disable=SC2086
  SDL_VIDEODRIVER=x11 gamescope $pin $args -- env -u SDL_VIDEODRIVER steam -gamepadui
  status=$?
  to_desktop
  ended_early || exit "$status"
fi
started=$(date +%s)
# shellcheck disable=SC2086
gamescope $args -- steam -gamepadui
status=$?
to_desktop
ended_early || exit "$status"
exec steam
