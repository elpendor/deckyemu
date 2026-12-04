#!/usr/bin/env python3
"""Files DeckyEmu ships for an emulator, placed where none exists.

    python scripts/tests/test_default_files.py

Supermodel's Daytona USA 2 is the case: a fresh NVRAM stops the game at
"NETWORK BOARD NOT PRESENT", and the one shipped has Link ID set to Single.
"""

import os
import shutil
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
    shipped = os.path.join(_REPO, "assets", "defaults", "supermodel", "daytona2.nv")

    section("what is shipped")
    check("Supermodel declares its defaults", bool(defaults), True)
    # The size Supermodel itself writes; anything else is not one of its files.
    check("Daytona USA 2's NVRAM, the size Supermodel writes",
          os.path.getsize(shipped), 131398)

    section("placed where there is none")
    copied, error = emu_install.place_default_files(defaults)
    check("no error", error, "")
    check("the NVRAM is placed", copied, [nvram])
    check("as shipped", open(nvram, "rb").read() == open(shipped, "rb").read(), True)

    section("never over the user's own")
    with open(nvram, "wb") as handle:
        handle.write(b"the user's own")
    copied, error = emu_install.place_default_files(defaults)
    check("nothing copied", (copied, error), ([], ""))
    check("theirs is untouched", open(nvram, "rb").read(), b"the user's own")

    section("validated like seed")
    from emulator_catalog import schema  # noqa: E402
    bad = dict(entry, defaults={"../x": "y"})
    check("a source escaping assets/defaults is refused",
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
