#!/usr/bin/env python3
"""A Jaguar CD is recognised by its boot track, loose or zipped.

    python scripts/tests/test_jaguar_cd.py

A `.cue` with `.bin` tracks says nothing about the console: a Jaguar CD game was
ranked behind Beetle GBA, with DuckStation offered to install for it. The boot
track opens with "ATRI" over and over -- byte-swapped to "TAIR" as Redump
stores it -- and that settles it.

The tracks here are made up: a few bytes of mark, or none, and padding.
"""

import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import TMP, check, section, summary  # noqa: E402

import platforms  # noqa: E402

_SHEET = """REM SESSION 01
FILE "Harbor Dash (Track 01).bin" BINARY
  TRACK 01 AUDIO
    INDEX 01 00:00:00
REM SESSION 02
FILE "Harbor Dash (Track 02).bin" BINARY
  TRACK 02 AUDIO
    INDEX 01 00:00:00
"""


def _disc(folder, boot):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "Harbor Dash.cue"), "w") as handle:
        handle.write(_SHEET)
    with open(os.path.join(folder, "Harbor Dash (Track 01).bin"), "wb") as handle:
        handle.write(bytes(4096))
    with open(os.path.join(folder, "Harbor Dash (Track 02).bin"), "wb") as handle:
        handle.write(b"\x72\xd7" + boot + bytes(4096))
    return os.path.join(folder, "Harbor Dash.cue")


def _zipped(cue):
    folder = os.path.dirname(cue)
    path = folder + ".zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name in os.listdir(folder):
            archive.write(os.path.join(folder, name), name)
    return path


section("the mark, either way round")
_swapped = _disc(os.path.join(TMP, "jag-swapped"), b"TAIR" * 12)
_plain = _disc(os.path.join(TMP, "jag-plain"), b"ATRI" * 12)
_other = _disc(os.path.join(TMP, "not-jag"), b"PLAYSTATION" * 4)
check("a sheet whose later session opens TAIRTAIR... is a Jaguar CD",
      platforms.jaguar_cd(_swapped), "Atari - Jaguar")
check("and so is one in the drive's own order", platforms.jaguar_cd(_plain), "Atari - Jaguar")
check("another console's disc is not", platforms.jaguar_cd(_other), "")

section("inside a zip, without unpacking it")
check("the zipped Jaguar CD is recognised", platforms.jaguar_cd(_zipped(_swapped)), "Atari - Jaguar")
check("the zipped other disc is not", platforms.jaguar_cd(_zipped(_other)), "")

section("anything else is left alone")
_cart = os.path.join(TMP, "cart.bin")
with open(_cart, "wb") as handle:
    handle.write(b"TAIR" * 12)
check("a loose track, with no sheet to read, is not judged", platforms.jaguar_cd(_cart), "")
check("a missing file is not an error", platforms.jaguar_cd(os.path.join(TMP, "gone.cue")), "")

if __name__ == "__main__":
    summary()
