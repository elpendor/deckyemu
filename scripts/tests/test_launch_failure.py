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

section("what counts as failing")
check("an error code", launchdiag.failed(1, 300), True)
check("a crash", launchdiag.failed(139, 1), True)
check("a clean exit at once", launchdiag.failed(0, 1), True)
check("a clean exit after playing", launchdiag.failed(0, 600), False)
check("Steam's Exit game, even at once", launchdiag.failed(143, 1), False)

section("the cause, from the log")
sys_nv = os.path.join(root, "sys-nv")
_write(os.path.join(sys_nv, "module", "nvidia", "version"), "620.73.04\n")
sys_amd = os.path.join(root, "sys-amd")
os.makedirs(sys_amd)
soft = "[INFO] [GL] Vendor: Mesa, Renderer: llvmpipe (LLVM 21.1.8, 256 bits)."
check("software drawing on an NVIDIA machine is the driver copy",
      "flatpak update" in launchdiag.cause(soft, 0, sys_nv)[1], True)
check("but not on a machine with no NVIDIA card",
      "flatpak update" in launchdiag.cause(soft, 0, sys_amd)[1], False)
check("a core that would not load",
      launchdiag.cause("[ERROR] Failed to open libretro core: \"x.so\"", 1, sys_amd)[0],
      "RetroArch could not load the core this game uses.")
check("missing firmware",
      "BIOS" in launchdiag.cause("Error: BIOS scph5501.bin not found", 1, sys_amd)[0], True)
check("a game file that would not open",
      launchdiag.cause("[ERROR] Failed to load content", 1, sys_amd)[0],
      "The emulator could not open the game file.")
check("anything else still says the code",
      launchdiag.cause("nothing useful", 2, sys_amd)[0],
      "The emulator closed with error code 2.")

section("the whole answer")
launcher = os.path.join(launchers.LAUNCHER_DIR, "gs.sh")
_write(launcher, "#!/bin/sh\n")
_write(launchers.launch_log_path(launcher),
       "\n".join(["line %d" % n for n in range(60)]
                 + ["GET_STATUS PLAYING x", soft]) + "\n")
_write(os.path.join(launch_gate.LAUNCH_GATE_DIR, "ended-%d" % APP), "139 2")
answer = launchdiag.diagnose(APP, launcher, sys_nv)
check("a failure, with its code and time", (answer["failed"], answer["status"],
                                             answer["seconds"]), (True, 139, 2))
check("the end of the log, without the in-game page's questions",
      (answer["log"].splitlines()[-1], "GET_STATUS" in answer["log"],
       len(answer["log"].splitlines())), (soft, False, launchdiag.SHOWN_LINES))
check("and where the rest is", answer["log_path"], launchers.launch_log_path(launcher))
check("no note yet is not an ending", launchdiag.diagnose(APP, launcher, sys_nv),
      {"ended": False})

section("before launch: a flatpak's driver copy against the system's")
flat_root = os.path.join(root, "flatpak")
real_roots = sysenv.flatpak_roots
sysenv.flatpak_roots = lambda: (os.path.join(flat_root, "system"),
                                os.path.join(flat_root, "user"))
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
          stopped(sys_nv), (False, "driver\n620.73.04"))
    check("Start anyway gets past it", stopped(sys_nv, ok="1"), (True, ""))
    check("no NVIDIA card: nothing to check", stopped(sys_amd), (True, ""))
    os.makedirs(os.path.join(flat_root, "user", "runtime",
                             "org.freedesktop.Platform.GL.nvidia-620-73-04"))
    check("in step: it starts", stopped(sys_nv), (True, ""))
    check("and the note reads back as a driver",
          (sh("_dke_self=%d\n_dke_gate=%s\n%s" % (APP, launch_gate.LAUNCH_GATE_DIR,
              body.replace("nvidia-$(", "nvidia-old-$(")), _dke_sys=sys_nv).returncode,
           launch_gate.take_missing(APP)), (0, ("driver", "620.73.04")))
finally:
    sysenv.flatpak_roots = real_roots

if __name__ == "__main__":
    summary()
