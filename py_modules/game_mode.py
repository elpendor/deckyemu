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
"""

import os
import shutil
import subprocess
import time

import appenv
import hardware
import sysenv

SCRIPT_NAME = "steam-game-mode.sh"
DESKTOP_NAME = "deckyemu-steam-game-mode.desktop"

DESKTOP_ENTRY = """[Desktop Entry]
Type=Application
Name=Steam (Game Mode)
Comment=Steam's Big Picture inside gamescope, as on a Steam Deck. DeckyEmu's games need it.
Exec={script}
Icon=steam
Terminal=false
Categories=Game;
"""


def script_path():
    return os.path.join(appenv.ROOT, SCRIPT_NAME)


def desktop_path():
    return os.path.join(sysenv.user_home(), ".local", "share", "applications", DESKTOP_NAME)


def needed():
    """True on a desktop whose Steam is running outside gamescope."""
    return not hardware.detect()["deck"] and not sysenv.steam_in_gamescope()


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
        with open(desktop_path() + ".part", "w", encoding="utf-8") as handle:
            handle.write(DESKTOP_ENTRY.format(script=script_path()))
        os.replace(desktop_path() + ".part", desktop_path())
    except OSError as error:
        appenv.logger.warning("Could not install Steam's Game Mode entry: %s", error)
        return False
    return True


def start():
    """Restart Steam inside gamescope. Returns (ok, error).

    Run in a scope of its own: the script closes the Steam this request came
    from, and must not be closed with it, nor with this service.
    """
    if not os.path.isfile(script_path()) and not install():
        return False, "The Game Mode script is missing."
    if not shutil.which("gamescope"):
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
        return False, "Could not start Game Mode: %s" % error
    return True, ""
