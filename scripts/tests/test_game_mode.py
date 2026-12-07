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
import launch_gate  # noqa: E402
import sysenv  # noqa: E402

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_home = tempfile.mkdtemp()
_saved = {name: os.environ.get(name) for name in ("DECKYEMU_USER_HOME", "XDG_DATA_DIRS")}
_real = (hardware._dmi, appenv.ROOT, appenv.APP_DIR, game_mode._refresh_menu,
         launch_gate.LAUNCH_GATE_DIR)
game_mode._refresh_menu = lambda: None
launch_gate.LAUNCH_GATE_DIR = os.path.join(_home, "launch")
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
          "gamescope $args -- steam -gamepadui" in script and 'args="-e -f"' in script,
          True)
    # -steamos3 switched a desktop's Steam to the Deck's client branch, which
    # then crashed: Fedora, Dec 2026.
    check("never with -steamos3", "-steamos3" in script.replace("No -steamos3", ""), False)

    section("the script, run: what it starts in each case")
    # Stand-ins for steam and gamescope, and only the tools the script uses, so
    # whether gamescope "is installed" is up to each case.
    stubs = os.path.join(_home, "bin")
    os.makedirs(stubs)
    for tool in ("sh", "cat", "tr", "grep", "date", "awk", "head", "sleep", "dirname", "sed", "rm", "cut",
                 "env"):
        found = shutil.which(tool)
        if found:
            os.symlink(found, os.path.join(stubs, tool))
    log = os.path.join(_home, "ran.log")

    def stub(name, body):
        path = os.path.join(stubs, name)
        with open(path, "w") as handle:
            handle.write("#!/bin/sh\necho \"%s $*\" >> '%s'\n%s\n" % (name, log, body))
        os.chmod(path, 0o755)

    def run_script(*args, gamescope=None):
        if os.path.exists(log):
            os.remove(log)
        gamescope_path = os.path.join(stubs, "gamescope")
        if os.path.exists(gamescope_path):
            os.remove(gamescope_path)
        if gamescope is not None:
            stub("gamescope", gamescope)
        # Run from a copy, as installed: it keeps its notes beside itself.
        shutil.copyfile(os.path.join(_REPO, "assets", game_mode.SCRIPT_NAME), game_mode.script_path())
        subprocess.run(["sh", game_mode.script_path()] + list(args),
                       env={"PATH": stubs, "HOME": _home}, timeout=30, check=False)
        ran = open(log).read().splitlines() if os.path.exists(log) else []
        return [line for line in ran if line.split(" ")[0] in ("steam", "gamescope")]

    stub("steam", "exit 0")
    stub("pgrep", "exit 1")
    stub("xrandr", "exit 0")
    if os.path.exists(_pid):
        os.remove(_pid)
    check("a steam:// link goes straight to Steam",
          run_script("steam://open/games", gamescope="exit 0"), ["steam steam://open/games"])
    check("without gamescope, ordinary Steam rather than nothing",
          run_script(), ["steam "])
    check("a gamescope that fails at once falls back to ordinary Steam",
          run_script(gamescope="exit 1"), ["gamescope -e -f -- steam -gamepadui", "steam "])
    check("leaving Game Mode normally starts nothing else",
          run_script(gamescope="exit 0"), ["gamescope -e -f -- steam -gamepadui"])

    # Steam's Switch to Desktop: the panel leaves the mark and closes Steam,
    # which ends gamescope (game_mode.leave).
    left = "gamescope -e -f -- steam -gamepadui"
    check("Game Mode closed for the desktop opens Steam's usual window",
          run_script(gamescope=": > '%s'; exit 0" % game_mode.to_desktop_path()),
          [left, "steam "])
    check("and the mark is used up", os.path.exists(game_mode.to_desktop_path()), False)
    open(game_mode.to_desktop_path(), "w").close()
    check("a mark left from before does not outlast the next start",
          run_script(gamescope="exit 0"), [left])

    # A defunct steam counted as running held Game Mode's start for 30 s.
    stub("steam", "exit 0")
    defunct = subprocess.Popen([os.path.join(stubs, "steam"), "--defunct"],
                               env={"PATH": stubs})
    for _ in range(100):
        with open("/proc/%d/stat" % defunct.pid) as handle:
            if handle.read().rsplit(")", 1)[-1].split()[0] == "Z":
                break
        time.sleep(0.02)
    stub("pgrep", "echo %d" % defunct.pid)
    began = time.time()
    check("a defunct steam is not waited for, nor shut down",
          run_script(gamescope="exit 0"), [left])
    check("so Game Mode starts at once", time.time() - began < 5, True)
    defunct.wait()
    stub("pgrep", "exit 1")

    section("which screen it opens on")
    # Left to the desktop, the window followed the last click to the other
    # screen each time a game closed (KDE, Dec 2026). The primary is listed
    # second here, as xrandr lists by connector, not by primary.
    stub("xrandr", "cat <<'EOF'\n"
         "Screen 0: minimum 16 x 16, current 4480 x 1440, maximum 32767 x 32767\n"
         "DP-1 connected 1920x1080+0+0 (normal) 527mm x 296mm\n"
         "   1920x1080     59.96*+\n"
         "   1280x720      59.86  \n"
         "DP-2 connected primary 2560x1440+1920+0 (normal) 597mm x 336mm\n"
         "   2560x1440    239.88*+ 143.97\n"
         "HDMI-1 disconnected (normal left inverted right x axis y axis)\n"
         "EOF")
    pinned = "gamescope --backend sdl --display-index %d -e -f -W %s -H %s -r %s -- env -u SDL_VIDEODRIVER steam -gamepadui"
    check("the desktop's primary, pinned, at its size and rate",
          run_script(gamescope="exit 0"), [pinned % (0, 2560, 1440, 240)])
    check("its list is kept for the panel, primary first",
          [screen["name"] for screen in game_mode.screens()], ["DP-2", "DP-1"])
    check("with sizes and rates", game_mode.screens()[1],
          {"name": "DP-1", "size": "1920x1080", "rate": "59.96", "primary": False})
    check("the panel's pick is saved", game_mode.choose_screen("DP-1"), (True, ""))
    check("and read back", game_mode.chosen_screen(), "DP-1")
    check("the picked screen is the one used, at its own size and rate",
          run_script(gamescope="exit 0"), [pinned % (1, 1920, 1080, 60)])
    game_mode.choose_screen("HDMI-9")
    check("a picked screen since unplugged falls back to the primary",
          run_script(gamescope="exit 0"), [pinned % (0, 2560, 1440, 240)])
    check("the primary again", game_mode.choose_screen(""), (True, ""))
    check("forgets the pick", game_mode.chosen_screen(), "")
    check("a gamescope that cannot start pinned is tried without the pin, then Steam",
          run_script(gamescope="exit 1"),
          [pinned % (0, 2560, 1440, 240), "gamescope -e -f -W 2560 -H 1440 -r 240 -- steam -gamepadui",
           "steam "])
    stub("xrandr", "exit 0")

    section("Steam's own icon opening Game Mode")
    hardware._dmi = _desktop
    system = os.path.join(_home, "share")
    os.makedirs(os.path.join(system, "applications"))
    os.environ["XDG_DATA_DIRS"] = system
    with open(os.path.join(system, "applications", "steam.desktop"), "w") as handle:
        handle.write("[Desktop Entry]\nName=Steam\nName[de]=Steam\nExec=/usr/bin/steam %U\n"
                     "TryExec=/usr/bin/steam\nMimeType=x-scheme-handler/steam;\n"
                     "Actions=Library;\n\n[Desktop Action Library]\nName=Library\n"
                     "Exec=/usr/bin/steam steam://open/games\n")
    check("off until chosen", game_mode.always_on(), False)
    check("turned on", game_mode.set_always(True), (True, ""))
    override = open(game_mode._override_path()).read()
    check("Steam's entry runs the script", "Exec=%s %%U" % game_mode.script_path() in override, True)
    check("and keeps its name, translations and steam:// handler",
          all(line in override for line in ("Name=Steam", "Name[de]=Steam",
                                             "MimeType=x-scheme-handler/steam;")), True)
    check("its actions still go to Steam itself",
          "Exec=/usr/bin/steam steam://open/games" in override, True)
    check("without a TryExec", "TryExec" in override, False)
    plain = open(game_mode._plain_path()).read()
    check("the ordinary window keeps an entry",
          "Name=Steam (Desktop)" in plain and "Exec=/usr/bin/steam %U" in plain, True)
    check("the separate Game Mode entry is hidden, not doubled",
          "NoDisplay=true" in open(game_mode.desktop_path()).read(), True)
    check("on", game_mode.always_on(), True)
    check("turned off", game_mode.set_always(False), (True, ""))
    check("Steam's entry is the system one again", os.path.exists(game_mode._override_path()), False)
    check("and the extra entry is gone", os.path.exists(game_mode._plain_path()), False)
    check("Game Mode is listed again", "NoDisplay=false" in open(game_mode.desktop_path()).read(), True)

    section("a steam.desktop that is not ours")
    with open(game_mode._override_path(), "w") as handle:
        handle.write("[Desktop Entry]\nName=My Steam\nExec=steam -silent\n")
    ok, error = game_mode.set_always(True)
    check("is refused", ok, False)
    check("and left exactly as it was",
          open(game_mode._override_path()).read(), "[Desktop Entry]\nName=My Steam\nExec=steam -silent\n")
    game_mode.set_always(False)
    check("turning off does not delete it either", os.path.exists(game_mode._override_path()), True)
    os.remove(game_mode._override_path())

    section("at start, and on uninstall")
    check("a start never replaces Steam's icon unasked", game_mode.sync(), (False, ""))
    check("still off", game_mode.always_on(), False)
    game_mode.set_always(True)
    check("one the user turned on is kept up to date", game_mode.sync(), (True, ""))
    stamp = os.stat(game_mode._override_path()).st_mtime_ns
    game_mode.sync()
    check("and an unchanged one is not rewritten",
          os.stat(game_mode._override_path()).st_mtime_ns, stamp)
    hardware._dmi = _deck
    check("a Deck's start does nothing", game_mode.sync(), (False, ""))
    hardware._dmi = _desktop
    game_mode.uninstall()
    check("uninstall leaves none of the three",
          [os.path.exists(path) for path in (game_mode._override_path(), game_mode._plain_path(),
                                             game_mode.desktop_path())], [False, False, False])

    section("Steam's Switch to Desktop, asked of the backend")
    hardware._dmi = _deck
    check("a Deck leaves Game Mode by itself", game_mode.leave()[0], False)
    hardware._dmi = _desktop
    if os.path.exists(_pid):
        os.remove(_pid)
    check("a desktop outside Game Mode has nothing to leave", game_mode.leave()[0], False)
    in_gamescope = subprocess.Popen(
        ["sleep", "30"], env={"PATH": os.environ.get("PATH", ""),
                              "GAMESCOPE_WAYLAND_DISPLAY": "gamescope-0"})
    for _ in range(50):
        with open("/proc/%d/cmdline" % in_gamescope.pid, "rb") as handle:
            if handle.read().startswith(b"sleep"):
                break
        time.sleep(0.02)
    saved_path = os.environ.get("PATH", "")
    try:
        with open(_pid, "w") as handle:
            handle.write("%d\n" % in_gamescope.pid)
        os.environ["PATH"] = stubs
        if os.path.exists(log):
            os.remove(log)
        check("in Game Mode it is closed", game_mode.leave(), (True, ""))
        check("with the mark left for the script", os.path.exists(game_mode.to_desktop_path()), True)
        for _ in range(100):
            if os.path.exists(log) and "steam -shutdown" in open(log).read():
                break
            time.sleep(0.05)
        check("and Steam told to shut down",
              os.path.exists(log) and "steam -shutdown" in open(log).read(), True)

        def defunct_steam():
            found = []
            for entry in os.listdir("/proc"):
                try:
                    with open("/proc/%s/stat" % entry) as handle:
                        stat = handle.read()
                except OSError:
                    continue
                fields = stat.rsplit(")", 1)[-1].split()
                if "(steam)" in stat and fields[0] == "Z" and int(fields[1]) == os.getpid():
                    found.append(entry)
            return found

        for _ in range(40):
            if not defunct_steam():
                break
            time.sleep(0.05)
        # A defunct steam counts as running to the script's wait for Steam
        # to close, which then held the next Game Mode for 30 s.
        check("and waited on, not left defunct", defunct_steam(), [])

        # Bazzite, ChimeraOS and CachyOS's handheld edition switch by
        # themselves; a second shutdown would race their own.
        stub("steamos-session-select", "exit 0")
        check("a system that switches by itself is left to it",
              (game_mode.can_leave(), game_mode.leave()[0]), (False, False))
        os.remove(os.path.join(stubs, "steamos-session-select"))
        check("and without it DeckyEmu does", game_mode.can_leave(), True)
    finally:
        os.environ["PATH"] = saved_path
        in_gamescope.kill()
        in_gamescope.wait()
        os.remove(_pid)
        if os.path.exists(game_mode.to_desktop_path()):
            os.remove(game_mode.to_desktop_path())

    section("the launcher asks for Game Mode on a desktop only")
    check("a desktop's gate asks", "gamemode" in launch_gate.launch_gate(), True)
    hardware._dmi = _deck
    check("a Deck's does not", "gamemode" in launch_gate.launch_gate(), False)
finally:
    (hardware._dmi, appenv.ROOT, appenv.APP_DIR, game_mode._refresh_menu,
     launch_gate.LAUNCH_GATE_DIR) = _real
    for name, value in _saved.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    shutil.rmtree(_home, ignore_errors=True)


if __name__ == "__main__":
    summary()
