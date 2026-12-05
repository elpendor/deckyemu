#!/usr/bin/env python3
"""Game Mode's display is found without SteamOS's environment file.

    python scripts/tests/test_session_env.py

Installing the Vita firmware runs Vita3K, which will not start without a
display. The display was read from /run/user/<uid>/gamescope-environment, a
file only SteamOS's session writes. On a desktop, where DeckyEmu starts
gamescope itself, the file never exists, so every such install failed with
"needs the Game Mode session". Steam inside gamescope has the display in its
own environment on any system, so that is read when the file is missing.
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import REPO_ROOT, check, section, summary  # noqa: E402

sys.path.insert(0, REPO_ROOT)

import sysenv  # noqa: E402

TMP = tempfile.mkdtemp()


def _process(pid, comm, env):
    base = os.path.join(TMP, "proc", str(pid))
    os.makedirs(base)
    with open(os.path.join(base, "comm"), "w") as handle:
        handle.write(comm + "\n")
    with open(os.path.join(base, "environ"), "wb") as handle:
        handle.write(b"\0".join(("%s=%s" % pair).encode() for pair in env.items()) + b"\0")


_process(10, "bash", {"DISPLAY": ":0"})
# Steam outside gamescope, as on a desktop with the client open too.
_process(11, "steam", {"DISPLAY": ":0", "WAYLAND_DISPLAY": "wayland-0"})
_process(12, "steam", {"DISPLAY": ":2", "GAMESCOPE_WAYLAND_DISPLAY": "gamescope-0",
                       "XAUTHORITY": "/run/user/1000/xauth_x", "SECRET": "no"})

_real = sysenv.PROC
sysenv.PROC = os.path.join(TMP, "proc")
try:
    section("no environment file, as on a desktop")
    check("the display of the Steam inside gamescope",
          sysenv.session_env(os.path.join(TMP, "missing")),
          {"DISPLAY": ":2", "XAUTHORITY": "/run/user/1000/xauth_x"})

    section("SteamOS's file still comes first")
    _file = os.path.join(TMP, "gamescope-environment")
    with open(_file, "w") as handle:
        handle.write("DISPLAY=:1\nOTHER=x\n")
    check("read from the file", sysenv.session_env(_file), {"DISPLAY": ":1"})

    section("no Game Mode at all")
    sysenv.PROC = os.path.join(TMP, "nowhere")
    check("nothing", sysenv.session_env(os.path.join(TMP, "missing")), {})
finally:
    sysenv.PROC = _real

if __name__ == "__main__":
    summary()
