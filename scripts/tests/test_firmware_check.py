#!/usr/bin/env python3
"""A BIOS or key DeckyEmu installed and that is gone is said, not hit.

    python scripts/tests/test_firmware_check.py

A game whose PS2 BIOS was deleted started PCSX2, which failed with its own
message about a BIOS installed months before. Files DeckyEmu has a record of
installing are now checked: the panel counts the games they stop, and the
launcher refuses to start with a dialog naming the file.
"""

import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402

import firmware_check  # noqa: E402
import launch_gate  # noqa: E402
import sysenv  # noqa: E402

APP = 4243
HOME = tempfile.mkdtemp()
BIOS = os.path.join(HOME, ".var/app/net.pcsx2.PCSX2/config/PCSX2/bios")
KEYS = os.path.join(HOME, ".var/app/io.github.ryubing.Ryujinx/config/Ryujinx/system")
STATE = {"pcsx2": {"PS2 BIOS": ["SCPH39004.bin"]},
         "ryujinx": {"prod.keys": ["prod.keys"], "title.keys": ["title.keys"]}}
LIBRARY = {"1": {"core_id": "emu:pcsx2"}, "2": {"core_id": "emu:pcsx2"},
           "3": {"core_id": "emu:ryujinx"}, "4": {"core_id": "snes9x"}}


def _put(folder, name, size=4 * 1024 * 1024):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), "wb") as handle:
        handle.truncate(size)


def sh(script):
    return subprocess.run(["sh", "-c", script], capture_output=True, text=True,
                          check=False)


_home = sysenv.user_home
_dir = firmware_check.NEEDS_DIR
sysenv.user_home = lambda: HOME
firmware_check.NEEDS_DIR = os.path.join(HOME, "launch")
try:
    _put(BIOS, "SCPH39004.bin")
    _put(KEYS, "prod.keys", 9000)

    section("all there")
    check("nothing missing", firmware_check.missing(LIBRARY, STATE), [])
    check("a list for each emulator with a record",
          sorted(os.listdir(firmware_check.NEEDS_DIR)),
          ["firmware-pcsx2", "firmware-ryujinx"])
    check("optional keys are not looked for",
          open(firmware_check.needs_path("ryujinx")).read(),
          "prod.keys|%s/prod.keys\n" % KEYS)

    section("the BIOS deleted")
    # What PCSX2 writes beside it, and leaves when the BIOS goes.
    _put(BIOS, "SCPH39004.nvm", 1024)
    _put(BIOS, "SCPH39004.mec", 4)
    os.remove(os.path.join(BIOS, "SCPH39004.bin"))
    check("named, with the games it stops",
          firmware_check.missing(LIBRARY, STATE),
          [{"id": "pcsx2", "emulator": "PCSX2", "requirement": "PS2 BIOS",
            "label": "PS2 BIOS", "games": 2}])
    check("not for an emulator no game uses",
          firmware_check.missing({"3": {"core_id": "emu:ryujinx"}}, STATE), [])

    section("another BIOS put there by hand")
    _put(BIOS, "SCPH70012.bin")
    check("counts as installed", firmware_check.missing(LIBRARY, STATE), [])
    check("and the launcher will accept it",
          "SCPH70012.bin" in open(firmware_check.needs_path("pcsx2")).read(), True)
    check("but not what PCSX2 wrote beside the old one",
          ".nvm" in open(firmware_check.needs_path("pcsx2")).read(), False)
    os.remove(os.path.join(BIOS, "SCPH70012.bin"))

    section("the launcher")
    gate = os.path.join(HOME, "gate")
    body = launch_gate.preflight("", {"id": "pcsx2", "kind": "path",
                                      "target": "/bin/sh", "name": "PCSX2"},
                                 None, "", firmware_key="pcsx2")

    def launch(ok=""):
        out = sh("_dke_self=%d\n_dke_gate=%s\n_dke_ok=%s\n%s\necho started \"$@\""
                 % (APP, gate, ok, body))
        note = os.path.join(gate, "missing-%d" % APP)
        said = open(note).read() if os.path.exists(note) else ""
        if said:
            os.remove(note)
        return "started" in out.stdout, said

    check("BIOS gone: stopped, naming it and the emulator", launch(),
          (False, "firmware\nPCSX2\nPS2 BIOS"))
    check("Start anyway gets past it", launch(ok="1"), (True, ""))
    _put(BIOS, "SCPH39004.bin")
    check("BIOS back: it starts", launch(), (True, ""))
    os.remove(firmware_check.needs_path("pcsx2"))
    check("no list: nothing checked", launch(), (True, ""))

    section("uninstalled: no longer looked for")
    firmware_check.write_needs({"ryujinx": STATE["ryujinx"]})
    check("its list is removed", sorted(os.listdir(firmware_check.NEEDS_DIR)),
          ["firmware-ryujinx"])
finally:
    sysenv.user_home = _home
    firmware_check.NEEDS_DIR = _dir

if __name__ == "__main__":
    summary()
