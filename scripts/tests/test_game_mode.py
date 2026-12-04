#!/usr/bin/env python3
"""Steam's Game Mode on a desktop: Big Picture inside gamescope.

    python scripts/tests/test_game_mode.py

The one way a desktop is supported: inside gamescope Steam draws its in-game
menu and routes the controller to the game, flatpaks included. Nothing here
starts Steam or gamescope.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402

import appenv  # noqa: E402
import game_mode  # noqa: E402
import hardware  # noqa: E402
import sysenv  # noqa: E402

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_home = tempfile.mkdtemp()
_saved = {name: os.environ.get(name) for name in ("DECKYEMU_USER_HOME",)}
_real = (hardware._dmi, appenv.ROOT, appenv.APP_DIR)
os.environ["DECKYEMU_USER_HOME"] = _home
appenv.ROOT = os.path.join(_home, ".local", "share", "deckyemu")
appenv.APP_DIR = _REPO
_desktop = lambda name: {"sys_vendor": "ASUS"}.get(name, "")  # noqa: E731
_deck = lambda name: {"sys_vendor": "Valve", "product_name": "Jupiter"}.get(name, "")  # noqa: E731

try:
    section("whether Steam is inside gamescope, read off Steam itself")
    os.makedirs(os.path.join(_home, ".steam"))
    _pid = os.path.join(_home, ".steam", "steam.pid")
    check("no Steam running: not in Game Mode", sysenv.steam_in_gamescope(), False)

    # A real process stands in for Steam, with and without gamescope's mark.
    for marked, expected in ((True, True), (False, False)):
        env = {"PATH": os.environ.get("PATH", "")}
        if marked:
            env["GAMESCOPE_WAYLAND_DISPLAY"] = "gamescope-0"
        stand_in = subprocess.Popen(["sleep", "30"], env=env)
        # Read once it has exec'd: until then /proc shows this process's own
        # environment, copied by the fork.
        for _ in range(50):
            with open("/proc/%d/cmdline" % stand_in.pid, "rb") as handle:
                if handle.read().startswith(b"sleep"):
                    break
            time.sleep(0.02)
        try:
            with open(_pid, "w") as handle:
                handle.write("%d\n" % stand_in.pid)
            check("Steam %s gamescope's display" % ("with" if marked else "without"),
                  sysenv.steam_in_gamescope(), expected)
        finally:
            stand_in.kill()
            stand_in.wait()

    section("what a desktop is told, and what a Deck is not")
    hardware._dmi = _desktop
    check("a desktop outside Game Mode needs it", game_mode.needed(), True)
    hardware._dmi = _deck
    check("a Deck never does", game_mode.needed(), False)

    section("what the text calls this machine")
    for dmi, expected in ((_deck, "Deck"), (_desktop, "PC")):
        hardware._dmi = dmi
        hardware._WORD.clear()
        check("a %s is called one" % expected, hardware.word(), expected)
        check("and its fixed text says so",
              hardware.say("Sign in on this Deck. DeckyEmu, Steam Deck."),
              "Sign in on this %s. DeckyEmu, Steam Deck." % expected)
    hardware._WORD.clear()
    hardware._dmi = _deck

    section("the app-menu entry: a desktop gets it, a Deck does not")
    check("a Deck writes nothing", game_mode.install(), False)
    check("and has no entry", os.path.exists(game_mode.desktop_path()), False)
    hardware._dmi = _desktop
    check("a desktop writes it", game_mode.install(), True)
    check("the script is runnable", os.access(game_mode.script_path(), os.X_OK), True)
    check("outside the versioned app folder, so it outlives this version",
          game_mode.script_path().startswith(appenv.ROOT + os.sep), True)
    entry = open(game_mode.desktop_path()).read()
    check("the entry runs that script", "Exec=%s\n" % game_mode.script_path() in entry, True)
    check("named for what it is", "Name=Steam (Game Mode)\n" in entry, True)

    section("the script itself")
    script = open(os.path.join(_REPO, "assets", game_mode.SCRIPT_NAME)).read()
    check("is valid sh",
          subprocess.run(["sh", "-n", "-c", script]).returncode, 0)
    check("starts Big Picture inside gamescope with Steam's integration",
          "exec gamescope $args -- steam -gamepadui" in script and 'args="-e -f"' in script,
          True)
    # -steamos3 switched a desktop's Steam to the Deck's client branch, which
    # then crashed: Fedora, Dec 2026.
    check("never with -steamos3",
          "-steamos3" in [line for line in script.splitlines()
                          if line.startswith("exec ")][0], False)
finally:
    hardware._dmi, appenv.ROOT, appenv.APP_DIR = _real
    for name, value in _saved.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    shutil.rmtree(_home, ignore_errors=True)


if __name__ == "__main__":
    summary()
