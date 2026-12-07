#!/usr/bin/env python3
"""An Xbox disc image says which Xbox it is for.

    python scripts/tests/test_xbox_disc.py

An Xbox ISO in the transfer folder was suggested PPSSPP, first among `.iso`,
and xemu was never offered: nothing read the disc. Xbox and Xbox 360 discs
open with the same header, so the root folder's boot file tells them apart.

The images here are made up: a header, a root folder of one entry, padding.
"""

import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import TMP, check, section, summary  # noqa: E402

import platforms  # noqa: E402


def _image(name, boot, base=0):
    entry = struct.pack("<HHIIBB", 0, 0, 40, 2048, 0x20, len(boot)) + boot
    header = b"MICROSOFT*XBOX*MEDIA" + struct.pack("<II", 33, len(entry))
    path = os.path.join(TMP, name)
    with open(path, "wb") as handle:
        handle.seek(base + 0x10000)
        handle.write(header)
        handle.seek(base + 33 * 2048)
        handle.write(entry)
        handle.write(bytes(2048))
    return path


section("which Xbox")
check("a disc that boots default.xbe is an Xbox game",
      platforms.disc_system(_image("one.iso", b"default.xbe")), "Microsoft - Xbox")
check("one that boots default.xex is a 360 game",
      platforms.disc_system(_image("360.iso", b"default.xex")), "Microsoft - Xbox 360")
check("the boot file's case does not matter",
      platforms.disc_system(_image("upper.iso", b"DEFAULT.XBE")), "Microsoft - Xbox")

section("a whole-disc image, its game further in")
check("is read where its file system starts",
      platforms.disc_system(_image("whole.iso", b"default.xbe", base=0x2080000)),
      "Microsoft - Xbox")

section("anything else")
_blank = os.path.join(TMP, "blank.iso")
with open(_blank, "wb") as handle:
    handle.write(bytes(0x20000))
check("an image with no Xbox header is not one", platforms.disc_system(_blank), "")
check("nor is one with the header but no boot file",
      platforms.disc_system(_image("empty.iso", b"readme.txt")), "")

if __name__ == "__main__":
    summary()
