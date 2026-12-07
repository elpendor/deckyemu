#!/usr/bin/env python3
"""Files DeckyEmu writes for an emulator, placed where none exists.

    python scripts/tests/test_default_files.py

Supermodel's NVRAM is the case: a fresh one stops a linked-cabinet set at
"NETWORK BOARD NOT PRESENT", and the one written has Link ID set to Single.
"""

import os
import shutil
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402

import appenv  # noqa: E402
import emu_install  # noqa: E402
import emulator_catalog  # noqa: E402

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_home = tempfile.mkdtemp()
_saved = (os.environ.get("DECKYEMU_USER_HOME"), appenv.APP_DIR)
os.environ["DECKYEMU_USER_HOME"] = _home
appenv.APP_DIR = _REPO

try:
    entry = next(one for one in emulator_catalog.CATALOG if one["id"] == "supermodel")
    defaults = entry.get("defaults") or {}
    nvram = os.path.join(_home, ".var", "app", "com.supermodel3.Supermodel", "data",
                         "supermodel", "NVRAM", "daytona2.nv")

    def blocks(data):
        """[(name, payload)] of a Supermodel block file."""
        out, at = [], 0
        while at < len(data):
            size, name, comment = struct.unpack_from("<III", data, at)
            out.append((data[at + 12:at + 11 + name].decode(),
                        data[at + 12 + name + comment:at + size]))
            at += size
        return out

    section("what is written")
    check("Supermodel declares its defaults", bool(defaults), True)

    section("placed where there is none")
    copied, error = emu_install.place_default_files(defaults)
    check("no error", error, "")
    check("the NVRAM is placed", copied, [nvram])
    written = blocks(open(nvram, "rb").read())
    check("Supermodel's header, its EEPROM, its backup RAM",
          [name for name, _ in written], ["Supermodel NVRAM State", "93C46", "Backup RAM"])
    check("the header names the set", written[0][1][4:].rstrip(b"\0"), b"daytona2")
    check("the EEPROM holds 64 words and the chip's state", len(written[1][1]) > 128, True)
    check("no game records: the backup RAM is 128 KB of zeros",
          (len(written[2][1]), any(written[2][1])), (128 * 1024, False))

    section("never over the user's own")
    with open(nvram, "wb") as handle:
        handle.write(b"the user's own")
    copied, error = emu_install.place_default_files(defaults)
    check("nothing copied", (copied, error), ([], ""))
    check("theirs is untouched", open(nvram, "rb").read(), b"the user's own")

    section("validated like seed")
    from emulator_catalog import schema  # noqa: E402
    bad = dict(entry, defaults={"../x": "y"})
    check("a source that is a path is refused",
          any("defaults source" in problem
              for problem in schema.validate(bad)), True)
finally:
    if _saved[0] is None:
        os.environ.pop("DECKYEMU_USER_HOME", None)
    else:
        os.environ["DECKYEMU_USER_HOME"] = _saved[0]
    appenv.APP_DIR = _saved[1]
    shutil.rmtree(_home, ignore_errors=True)


if __name__ == "__main__":
    summary()
