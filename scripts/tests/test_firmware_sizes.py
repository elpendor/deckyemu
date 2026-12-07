#!/usr/bin/env python3
"""A firmware told apart by size is never another system's known BIOS.

    python scripts/tests/test_firmware_sizes.py

xemu's BIOS is any .bin of 256KB, 512KB or 1MB, since a dump has no
conventional name. A PlayStation BIOS is 512KB, so DuckStation's two were
shared to xemu as Xbox BIOSes, its flash ROM was pointed at one, and the game
opened to a black screen. The checksum list knew both files; it now decides.

The files and the checksum list here are made up.
"""

import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import TMP, check, section, summary  # noqa: E402

import bios_dat  # noqa: E402
import emu_firmware  # noqa: E402

_SIZE = 524288


def _file(name, fill):
    path = os.path.join(TMP, "fwsizes", name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(bytes([fill]) * _SIZE)
    return {"name": name, "path": path, "size": _SIZE}


_other = _file("SCPH0000.BIN", 1)
_xbox = _file("my-dump.bin", 2)
with open(_other["path"], "rb") as handle:
    _known = hashlib.md5(handle.read()).hexdigest()

_BY_SIZE = {"name": "Console BIOS", "match": r"(?i)^.*\.bin$", "sizes": [_SIZE]}

section("matched on size")
bios_dat.use({_known: {"names": ["scph0000.bin"], "system": "Sony - PlayStation",
                       "size": _SIZE}})
check("another system's known BIOS is refused",
      emu_firmware._matching(_BY_SIZE, [_other]), [])
check("a dump the list does not know is taken",
      emu_firmware._matching(_BY_SIZE, [_xbox]), ["my-dump.bin"])
check("and one the list knows as this system's is taken too",
      emu_firmware._matching(dict(_BY_SIZE, system="Sony - PlayStation"), [_other]),
      ["SCPH0000.BIN"])

section("matched on name, as before")
check("a name rule takes a known BIOS of the system it names",
      emu_firmware._matching({"name": "PS BIOS", "match": r"(?i)^scph\d+\.bin$"}, [_other]),
      ["SCPH0000.BIN"])

section("with no checksum list")
bios_dat.use({})
check("size alone decides, as it did",
      emu_firmware._matching(_BY_SIZE, [_other, _xbox]), ["SCPH0000.BIN", "my-dump.bin"])

section("a path setting is pointed at the file that is in place")
import sysenv  # noqa: E402

_home = os.path.join(TMP, "fwhome")
_real_home = sysenv.user_home
sysenv.user_home = lambda: _home
try:
    _dest = os.path.join(_home, "emu", "data")
    os.makedirs(_dest, exist_ok=True)
    for _source, _name in ((_other, "SCPH0000.BIN"), (_xbox, "my-dump.bin")):
        with open(_source["path"], "rb") as _in, open(os.path.join(_dest, _name), "wb") as _out:
            _out.write(_in.read())
    _toml = os.path.join(_home, "emu", "emu.toml")
    _entry = {"id": "fwsizes", "firmware": [dict(_BY_SIZE, dest="emu/data", configure={
        "path": "emu/emu.toml", "section": "sys.files", "key": "flashrom_path",
        "format": "toml-keys"})]}
    # Pointed at the wrong file the way an install did it, so the value is ours.
    emu_firmware._configure(_entry["firmware"][0], _dest, ["SCPH0000.BIN"])
    bios_dat.use({_known: {"names": ["scph0000.bin"], "system": "Sony - PlayStation",
                           "size": _SIZE}})
    check("a setting on another system's BIOS is moved to the accepted file",
          emu_firmware.point_settings(_entry), ["flashrom_path"])
    check("which the file now names",
          open(_toml).read().count("my-dump.bin"), 1)
    check("and a second pass finds nothing to do", emu_firmware.point_settings(_entry), [])
    with open(_toml, "w") as handle:
        handle.write("[sys.files]\nflashrom_path = '/somewhere/mine.bin'\n")
    check("a path the user chose is left alone", emu_firmware.point_settings(_entry), [])
finally:
    sysenv.user_home = _real_home

if __name__ == "__main__":
    summary()
