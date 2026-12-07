#!/usr/bin/env python3
"""A launcher that runs a helper beside the game still ends on Steam's close.

    python scripts/tests/test_launcher_signals.py

Steam stops a game with INT and TERM. A launcher with no helper dies with it
and leaves no exit note, which is how the panel tells a quit from a game that
died at once. One that runs a motion server keeps an EXIT trap to stop the
server; that must not make it survive the signal and write the note anyway.
"""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402

import launchers  # noqa: E402


def _run_and_stop(sig):
    """Run a motion-wrapped game under sh, send `sig`, return what was left."""
    work = tempfile.mkdtemp(prefix="dke-signals-")
    try:
        helper = os.path.join(work, "helper")
        with open(helper, "w") as handle:
            handle.write("#!/bin/sh\nexec sleep 60\n")
        os.chmod(helper, 0o755)
        note = os.path.join(work, "note")
        script = "\n".join([
            launchers.motion_server(helper),
            "sleep 60",
            "printf done > %s" % note,
        ])
        proc = subprocess.Popen(["sh", "-c", script], start_new_session=True)
        time.sleep(0.5)
        os.killpg(proc.pid, sig)
        try:
            proc.wait(timeout=5)
            ended = True
        except subprocess.TimeoutExpired:
            ended = False
            os.killpg(proc.pid, signal.SIGKILL)
        time.sleep(0.2)
        helper_left = subprocess.run(["pgrep", "-f", "^" + helper],
                                     capture_output=True).returncode == 0
        subprocess.run(["pkill", "-f", "^" + helper], capture_output=True)
        return ended, os.path.exists(note), helper_left
    finally:
        shutil.rmtree(work, ignore_errors=True)


for name in ("SIGTERM", "SIGINT"):
    section("Steam's %s" % name)
    ended, noted, helper_left = _run_and_stop(getattr(signal, name))
    check("the launcher ends", ended, True)
    check("and writes no exit note", noted, False)
    check("and leaves no helper behind", helper_left, False)

sys.exit(summary())
