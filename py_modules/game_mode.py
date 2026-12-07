"""Steam's Game Mode on a Linux desktop: Big Picture inside gamescope.

That is the one way a desktop is supported. Inside gamescope, Steam draws its
in-game menu itself and knows which game is in front, as on a Deck, so every
emulator gets the Steam button's menu and the controller, flatpaks included.
Without it both depend on Steam's overlay loading inside the game, which never
happens in a flatpak (measured on Fedora, Dec 2026: a flatpak Ryujinx had
neither on plain Big Picture, and both inside gamescope).

`assets/steam-game-mode.sh` restarts Steam that way. On a desktop it is copied
to a fixed place and given an entry in the app menu, so it outlives the
version that installed it.

DeckyEmu does not work properly without it, so setting it up offers "Always
open Steam in Game Mode" (`set_always`), never applied without being asked: a
copy of Steam's app-menu entry in the user's applications folder, which the
desktop reads ahead of the system one, runs the script instead of `steam`. So
the icon people already click opens Game Mode, and a "Steam (Desktop)" entry
keeps the ordinary window one click away. Ours is told apart by `MARKER`; a
`steam.desktop` there without it is the user's and is never touched.
Uninstalling takes it all back out.
"""

import os
import shutil
import subprocess
import threading
import time

import appenv
import hardware
import sysenv

SCRIPT_NAME = "steam-game-mode.sh"
DESKTOP_NAME = "deckyemu-steam-game-mode.desktop"

DESKTOP_ENTRY = """[Desktop Entry]
Type=Application
Name=Steam (Game Mode)
Comment=Steam full screen, the way a Steam Deck runs it. DeckyEmu's games need it.
Exec={script}
Icon=steam
Terminal=false
Categories=Game;
NoDisplay={hidden}
"""

#: Steam's own entry, as the desktop finds it. Ours shadows it on a desktop.
STEAM_ENTRY = "steam.desktop"

#: The ordinary Steam window, listed while Steam's own entry opens Game Mode:
#: leaving Game Mode from Steam's menu closes Steam, so this is the way back.
PLAIN_NAME = "deckyemu-steam-desktop.desktop"

PLAIN_ENTRY = """[Desktop Entry]
Type=Application
Name=Steam (Desktop)
Comment=Steam's usual window. DeckyEmu's games need Game Mode.
Exec={exec}
Icon=steam
Terminal=false
Categories=Game;
"""

#: The line that makes a `steam.desktop` in the user's folder ours to rewrite
#: and delete.
MARKER = "X-DeckyEmu-GameMode=true"


#: Left by `leave` beside the script, which then opens Steam's usual window
#: once gamescope closes, instead of nothing.
TO_DESKTOP_NAME = "game-mode-to-desktop"


def script_path():
    return os.path.join(appenv.ROOT, SCRIPT_NAME)


def to_desktop_path():
    return os.path.join(appenv.ROOT, TO_DESKTOP_NAME)


def _applications():
    return os.path.join(sysenv.user_home(), ".local", "share", "applications")


def desktop_path():
    return os.path.join(_applications(), DESKTOP_NAME)


def _override_path():
    return os.path.join(_applications(), STEAM_ENTRY)


def _plain_path():
    return os.path.join(_applications(), PLAIN_NAME)


def _system_entry():
    """The text of Steam's own app-menu entry, or "" when there is none."""
    dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    for base in dirs.split(":"):
        path = os.path.join(base, "applications", STEAM_ENTRY)
        try:
            with open(path, encoding="utf-8") as handle:
                return handle.read()
        except OSError:
            continue
    return ""


def _ours(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return MARKER in handle.read().splitlines()
    except OSError:
        return False


def always_on():
    """Whether Steam's app-menu entry opens Game Mode, as `set_always` left it."""
    return _ours(_override_path())


def gamescope_missing():
    return not shutil.which("gamescope")


#: What the Game Mode script saw last time it ran: the screens, primary
#: first, one per line as "name size rate". Read here rather than asked of
#: the desktop, as the service may not run where xrandr can reach it.
SCREENS_NAME = "game-mode-screens"

#: The screen picked in the panel, by name; absent means the primary.
DISPLAY_NAME = "game-mode-display"


def screens():
    """[{name, size, rate, primary}] as the script last saw them."""
    found = []
    try:
        with open(os.path.join(appenv.ROOT, SCREENS_NAME), encoding="utf-8") as handle:
            lines = [line.split() for line in handle if line.strip()]
    except OSError:
        return []
    for index, parts in enumerate(lines):
        found.append({
            "name": parts[0],
            "size": parts[1] if len(parts) > 1 else "",
            "rate": parts[2] if len(parts) > 2 else "",
            "primary": index == 0,
        })
    return found


def chosen_screen():
    """The screen picked for Game Mode, or "" for the primary."""
    try:
        with open(os.path.join(appenv.ROOT, DISPLAY_NAME), encoding="utf-8") as handle:
            return handle.read().strip()
    except OSError:
        return ""


def choose_screen(name):
    """Pick a screen for Game Mode by name; "" goes back to the primary.

    Takes effect the next time Game Mode starts.
    """
    path = os.path.join(appenv.ROOT, DISPLAY_NAME)
    name = (name or "").strip()
    try:
        if not name:
            if os.path.exists(path):
                os.remove(path)
            return True, ""
        os.makedirs(appenv.ROOT, exist_ok=True)
        _write(path, name + "\n")
    except OSError as error:
        return False, str(error)
    return True, ""


def needed():
    """True on a desktop whose Steam is running outside gamescope."""
    return not hardware.detect()["deck"] and not sysenv.steam_in_gamescope()


def native_switch():
    """Whether this system answers Steam's Switch to Desktop itself.

    Bazzite, ChimeraOS and CachyOS's handheld edition do, with SteamOS's
    session command or Valve's steamos-manager.
    """
    path = sysenv.clean_env().get("PATH")
    if shutil.which("steamos-session-select", path=path) or shutil.which(
            "steamosctl", path=path):
        return True
    try:
        entries = os.listdir("/proc")
    except OSError:
        return False
    for entry in entries:
        if not entry.isdigit():
            continue
        try:
            with open("/proc/%s/comm" % entry) as handle:
                if handle.read().strip() == "steamos-manager":
                    return True
        except OSError:
            continue
    return False


def can_leave():
    """True on a desktop whose Steam is in Game Mode and needs DeckyEmu to
    leave it."""
    return (not hardware.detect()["deck"] and sysenv.steam_in_gamescope()
            and not native_switch())


def leave():
    """Steam's "Switch to Desktop", on a desktop. Returns (ok, error).

    Steam answers that button only on SteamOS; elsewhere it shows "Switching
    to Desktop..." and stops there. The panel sees that and calls this: Steam
    closes, gamescope with it, and the script opens Steam's usual window.
    """
    if not can_leave():
        return False, "Steam is not in Game Mode on this PC."
    steam = shutil.which("steam", path=sysenv.clean_env().get("PATH"))
    if not steam:
        return False, "Steam's command was not found."
    try:
        with open(to_desktop_path(), "w"):
            pass
        shutdown = subprocess.Popen(
            [steam, "-shutdown"], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env=sysenv.clean_env(), start_new_session=True)
    except OSError as error:
        return False, "Couldn't leave Game Mode: %s" % error
    # Waited on, or it stays a defunct `steam` that the script's wait for
    # Steam to close counts as running, holding the next Game Mode 30 s.
    threading.Thread(target=shutdown.wait, daemon=True).start()
    appenv.logger.info("Leaving Game Mode for Steam's Switch to Desktop")
    return True, ""


def install():
    """Put the script and its app-menu entry in place on a desktop.

    Rewritten every start, so a newer script replaces an older one. A Deck has
    Game Mode already and gets neither. Returns whether anything was written.
    """
    if hardware.detect()["deck"]:
        return False
    source = os.path.join(appenv.APP_DIR, "assets", SCRIPT_NAME)
    if not os.path.isfile(source):
        return False
    try:
        os.makedirs(appenv.ROOT, exist_ok=True)
        shutil.copyfile(source, script_path() + ".part")
        os.chmod(script_path() + ".part", 0o755)
        os.replace(script_path() + ".part", script_path())
        os.makedirs(os.path.dirname(desktop_path()), exist_ok=True)
        # Hidden while Steam's own entry opens Game Mode, so the menu does not
        # hold two icons that do the same thing.
        _write(desktop_path(), DESKTOP_ENTRY.format(
            script=script_path(), hidden="true" if always_on() else "false"))
    except OSError as error:
        appenv.logger.warning("Could not install Steam's Game Mode entry: %s", error)
        return False
    return True


def _write(path, text):
    with open(path + ".part", "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(path + ".part", path)


def _override(system):
    """Steam's entry with its main Exec running the script. ("", "") without one.

    Everything else is kept -- the translations, the steam:// handler, the
    right-click actions -- so the menu shows the Steam it always did. Returns
    (text, the Exec it replaced).
    """
    lines, original, section = [], "", ""
    for line in system.splitlines():
        if line.startswith("["):
            section = line.strip()
            lines.append(line)
            if section == "[Desktop Entry]":
                lines.append(MARKER)
            continue
        if section == "[Desktop Entry]" and line.startswith("Exec="):
            original = line[len("Exec="):]
            line = "Exec=%s %%U" % script_path()
        elif section == "[Desktop Entry]" and line.startswith("TryExec="):
            continue
        lines.append(line)
    if not original:
        return "", ""
    return "\n".join(lines) + "\n", original


def _refresh_menu():
    """Best effort: KDE and the steam:// handler read caches of these folders."""
    for argv in (["update-desktop-database", _applications()], ["kbuildsycoca6"]):
        if shutil.which(argv[0]):
            try:
                subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=30, check=False)
            except (OSError, subprocess.SubprocessError):
                pass


def set_always(on):
    """Make Steam's app-menu icon open Game Mode, or put it back. Returns (ok, error)."""
    if hardware.detect()["deck"]:
        return False, "A Steam Deck has Game Mode already."
    override, plain = _override_path(), _plain_path()
    try:
        if on:
            if os.path.exists(override) and not _ours(override):
                return False, ("You have your own Steam entry at %s, so DeckyEmu "
                               "leaves Steam's icon as it is." % override)
            text, original = _override(_system_entry())
            if not text:
                return False, "DeckyEmu couldn't find Steam in your app menu."
            plain_text = PLAIN_ENTRY.format(exec=original)
            # Unchanged is the usual start: no rewrite, and no menu cache
            # rebuild, which takes KDE seconds.
            if _read(override) == text and _read(plain) == plain_text:
                return True, ""
            os.makedirs(_applications(), exist_ok=True)
            _write(override, text)
            _write(plain, plain_text)
        else:
            if _ours(override):
                os.remove(override)
            if os.path.exists(plain):
                os.remove(plain)
        # The Game Mode entry's visibility follows the override.
        install()
    except OSError as error:
        appenv.logger.warning("Could not change Steam's app-menu entry: %s", error)
        return False, "Couldn't change Steam's icon: %s" % error
    _refresh_menu()
    appenv.logger.info("Steam's app-menu entry opens %s", "Game Mode" if on else "the desktop window")
    return True, ""


def _read(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return None


def sync():
    """At start: an icon the user chose to open Game Mode, kept up to date.

    Rewritten when Steam's own entry changes. Never created here -- only
    `set_always`, which the user asked for, does that. Returns (ok, error).
    """
    if hardware.detect()["deck"] or not always_on():
        return False, ""
    return set_always(True)


def uninstall():
    """Take every file this module put outside DeckyEmu's own folder back out."""
    for path in (_plain_path(), desktop_path()):
        if os.path.exists(path):
            os.remove(path)
    if _ours(_override_path()):
        os.remove(_override_path())
    _refresh_menu()


def start():
    """Restart Steam inside gamescope. Returns (ok, error).

    Run in a scope of its own: the script closes the Steam this request came
    from, and must not be closed with it, nor with this service.
    """
    if not os.path.isfile(script_path()) and not install():
        return False, "The Game Mode script is missing."
    if gamescope_missing():
        return False, ("gamescope is not installed. On Fedora: sudo dnf install "
                       "gamescope")
    argv = [script_path()]
    if shutil.which("systemd-run"):
        argv = ["systemd-run", "--user", "--collect", "--quiet",
                "--unit=deckyemu-steam-game-mode-%d" % int(time.time())] + argv
    try:
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, env=sysenv.clean_env(),
                         start_new_session=True)
    except OSError as error:
        return False, "Couldn't switch to Game Mode: %s" % error
    return True, ""
