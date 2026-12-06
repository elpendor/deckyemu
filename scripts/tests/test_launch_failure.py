#!/usr/bin/env python3
"""A game that closes as soon as it starts is explained, not silent.

    python scripts/tests/test_launch_failure.py

Found on a Fedora desktop after a system update (Dec 2026): the NVIDIA driver
went from 580 to 620, flatpak's copy of it stayed at 580, RetroArch drew
without the card and died, and the game went back to the library with nothing
on screen. The launcher now says how its emulator ended and checks the driver
copy first; `launchdiag` turns the note and the log into sentences.
"""

import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402

import gldriver  # noqa: E402
import launch_gate  # noqa: E402
import launchdiag  # noqa: E402
import launchers  # noqa: E402
import sysenv  # noqa: E402

APP = 4242
root = tempfile.mkdtemp()


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def sh(script, **env):
    full = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    full.update(env)
    return subprocess.run(["sh", "-c", script], env=full, capture_output=True,
                          text=True, check=False)


section("the launcher says how its emulator ended")
script = "\n".join(["_dke_self=%d" % APP, launch_gate.STARTED_AT, "(exit 3)",
                    "_dke_status=$?", launch_gate.ended_note(),
                    'exit "$_dke_status"'])
done = sh(script)
check("the script passes the emulator's status on", done.returncode, 3)
check("and leaves a note of it and how long it ran",
      launch_gate.take_ended(APP), (3, 0))
check("read once", launch_gate.take_ended(APP), None)
_write(os.path.join(launch_gate.LAUNCH_GATE_DIR, "ended-%d" % APP), "1 0")
old = time.time() - launch_gate.ENDED_SECONDS - 5
os.utime(os.path.join(launch_gate.LAUNCH_GATE_DIR, "ended-%d" % APP), (old, old))
check("an old note is not this run's", launch_gate.take_ended(APP), None)

sys_nv = os.path.join(root, "sys-nv")
_write(os.path.join(sys_nv, "module", "nvidia", "version"), "620.73.04\n")
sys_amd = os.path.join(root, "sys-amd")
os.makedirs(sys_amd)
soft = "[INFO] [GL] Vendor: Mesa, Renderer: llvmpipe (LLVM 21.1.8, 256 bits)."
flat_root = os.path.join(root, "flatpak")
real_roots = sysenv.flatpak_roots
sysenv.flatpak_roots = lambda: (os.path.join(flat_root, "system"),
                                os.path.join(flat_root, "user"))
_write(os.path.join(flat_root, "system", "runtime",
                    "org.freedesktop.Platform.GL.nvidia-580-196-07",
                    "x86_64", "1.4", "active"), "")
# GL.default follows the runtime's branches, which NVIDIA's do not.
_write(os.path.join(flat_root, "system", "runtime",
                    "org.freedesktop.Platform.GL.default",
                    "x86_64", "26.08", "active"), "")


def kind(status, seconds, text="", quit=False, sys_root=sys_amd):
    verdict = launchdiag.judge(status, seconds, text, quit, sys_root)
    return verdict and verdict["kind"]


section("what counts as failing")
check("an error code at once", kind(1, 3), "start")
check("a crash at once", kind(139, 1), "start")
check("a clean exit at once, with nothing wrong in the log", kind(0, 1), None)
check("a clean exit at once, with a cause in the log",
      kind(0, 1, "[ERROR] Failed to load content"), "start")
check("Steam's Exit game, which RetroArch answers with a clean exit",
      kind(0, 1, "[ERROR] Failed to load content", quit=True), None)
check("Steam's signals, even at once", kind(143, 1), None)
check("an error code after playing, as some emulators quit that way",
      kind(1, 600), None)
# A crash on the way out of the game's own Quit looks the same, and the
# player chose to stop.
check("nor a crash after playing", kind(139, 600), None)

section("the cause, from the log")
check("software drawing on an NVIDIA machine whose copy lags: update it",
      launchdiag.recognised(soft, sys_nv)[2], "driver")
check("and the sentence names the version",
      "620.73.04" in launchdiag.recognised(soft, sys_nv)[0], True)
check("but not on a machine with no NVIDIA card",
      launchdiag.recognised(soft, sys_amd), None)
check("a core that would not load",
      launchdiag.recognised("[ERROR] Failed to open libretro core: \"x.so\"", sys_amd)[0],
      "RetroArch couldn't load the core this game uses.")
check("missing firmware or keys",
      "keys" in launchdiag.recognised("Error: prod.keys not found", sys_amd)[0], True)
check("a game file that would not open",
      launchdiag.recognised("[ERROR] Failed to load content", sys_amd)[0],
      "The emulator couldn't open the game file.")
check("anything else still says the code, and points at the log only if there is one",
      [launchdiag.judge(2, 1, text, False, sys_amd)["fix"] for text in ("x", "")],
      ["Its last messages are below.",
       "It left no log. If it happens again, use Send a report."])

section("the whole answer")
launcher = os.path.join(launchers.LAUNCHER_DIR, "gs.sh")
_write(launcher, "#!/bin/sh\n")
_write(launchers.launch_log_path(launcher),
       "\n".join(["line %d" % n for n in range(60)]
                 + ["GET_STATUS PLAYING x", soft]) + "\n")
_write(os.path.join(launch_gate.LAUNCH_GATE_DIR, "ended-%d" % APP), "139 2")
answer = launchdiag.diagnose(APP, launcher, sys_nv)
check("a failure, with its code, time and the driver to fetch",
      (answer["failed"], answer["status"], answer["seconds"], answer["kind"],
       answer["action"], answer["driver"]),
      (True, 139, 2, "start", "driver", "620.73.04"))
check("the end of the log, without the in-game page's questions",
      (answer["log"].splitlines()[-1], "GET_STATUS" in answer["log"],
       len(answer["log"].splitlines())), (soft, False, launchdiag.SHOWN_LINES))
check("and where the rest is", answer["log_path"], launchers.launch_log_path(launcher))
check("no note yet is not an ending", launchdiag.diagnose(APP, launcher, sys_nv),
      {"ended": False})
_write(os.path.join(launch_gate.LAUNCH_GATE_DIR, "ended-%d" % APP), "0 1")
launch_gate.mark_quit(APP)
check("a quit the player asked for is not a failure, and the note is used up",
      (launchdiag.diagnose(APP, launcher, sys_nv)["failed"], launch_gate.take_quit(APP)),
      (False, False))
# Exit game on an earlier run that Steam then killed leaves its quit behind,
# with no note; a crash on the next run must still be one.
launch_gate.mark_quit(APP)
_earlier = time.time() - 60
os.utime(os.path.join(launch_gate.LAUNCH_GATE_DIR, "quit-%d" % APP), (_earlier, _earlier))
_write(os.path.join(launch_gate.LAUNCH_GATE_DIR, "ended-%d" % APP), "139 2")
check("a quit left from an earlier run does not hide this one's failure",
      launchdiag.diagnose(APP, launcher, sys_nv)["failed"], True)

section("flatpak's copy of the driver")
check("the system's version", gldriver.version(sys_nv), "620.73.04")
check("none without the card", gldriver.version(sys_amd), "")
check("lagging", gldriver.out_of_step(sys_nv), "620.73.04")
argv = gldriver.install_argv("620.73.04")
check("fetched for the user, on the branch the installed NVIDIA copy uses",
      argv[-1][-3:] if argv else None,
      ["-y", "flathub", "runtime/org.freedesktop.Platform.GL.nvidia-620-73-04/x86_64/1.4"]
      if argv else None)
check("and without asking for a password", "--user" in (argv[-1] if argv else ["--user"]), True)

section("before launch: a flatpak's driver copy against the system's")
try:
    rom = os.path.join(root, "game.gba")
    _write(rom, "rom")
    gate = os.path.join(root, "gate")
    body = launch_gate.preflight(rom, None, None, "", flatpak=True)
    check("only a flatpak is checked",
      "nvidia" in launch_gate.preflight(rom, None, None, ""), False)

    def stopped(sys_root, ok=""):
        out = sh("_dke_self=%d\n_dke_gate=%s\n_dke_ok=%s\n%s\necho started"
                 % (APP, gate, ok, body), _dke_sys=sys_root)
        note = os.path.join(gate, "missing-%d" % APP)
        said = open(note).read() if os.path.exists(note) else ""
        if said:
            os.remove(note)
        return "started" in out.stdout, said

    check("out of step: stopped, saying the system's version",
          stopped(sys_nv), (False, "driver\n620.73.04\n"))
    check("Start anyway gets past it", stopped(sys_nv, ok="1"), (True, ""))
    check("no NVIDIA card: nothing to check", stopped(sys_amd), (True, ""))
    os.makedirs(os.path.join(flat_root, "user", "runtime",
                             "org.freedesktop.Platform.GL.nvidia-620-73-04"))
    check("in step: it starts", stopped(sys_nv), (True, ""))
    check("and the note reads back as a driver",
          (sh("_dke_self=%d\n_dke_gate=%s\n%s" % (APP, launch_gate.LAUNCH_GATE_DIR,
              body.replace("nvidia-$(", "nvidia-old-$(")), _dke_sys=sys_nv).returncode,
           launch_gate.take_missing(APP)), (0, ("driver", "620.73.04", "")))
finally:
    sysenv.flatpak_roots = real_roots

section("Steam's Exit game leaves the note")
import asyncio  # noqa: E402

import ingame  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
import main  # noqa: E402

plugin = main.Plugin()
plugin.loop = asyncio.new_event_loop()
asyncio.set_event_loop(plugin.loop)
pipe = ingame.pipe_path(APP)
os.makedirs(os.path.dirname(pipe), exist_ok=True)
if os.path.exists(pipe):
    os.remove(pipe)
os.mkfifo(pipe)
reader = os.open(pipe, os.O_RDONLY | os.O_NONBLOCK)
try:
    asked = plugin.loop.run_until_complete(plugin.ingame_quit(APP))
    check("RetroArch is asked to quit, and the quit is on record",
          (asked["ok"], launch_gate.take_quit(APP)), (True, True))
finally:
    os.close(reader)
    os.remove(pipe)

if __name__ == "__main__":
    summary()
