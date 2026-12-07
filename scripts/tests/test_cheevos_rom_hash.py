"""Naming a newly added game on RetroAchievements from its ROM.

    python scripts/tests/test_cheevos_rom_hash.py

The hash has to be the one RetroArch would send, so a header the file
announces is left out and an N64 dump in either swapped order hashes as the
big-endian one.
"""

import hashlib
import os
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402  -- points appenv at scratch

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "py_modules"))

import cheevos  # noqa: E402
import net  # noqa: E402

folder = tempfile.mkdtemp()


def rom(name, data):
    path = os.path.join(folder, name)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def md5(data):
    return hashlib.md5(data).hexdigest()


body = bytes(range(256)) * 64

section("cartridge hashes")
check("a plain ROM is the MD5 of the file", cheevos.rom_hash(rom("a.gba", body)), md5(body))
check("an iNES header is left out", cheevos.rom_hash(rom("a.nes", b"NES\x1a" + b"\0" * 12 + body)), md5(body))
check("an SNES copier header is left out",
      cheevos.rom_hash(rom("a.smc", b"\0" * 512 + body * 2)), md5(body * 2))
check("a Lynx header is left out", cheevos.rom_hash(rom("a.lnx", b"LYNX\0" + b"\0" * 59 + body)), md5(body))

z64 = bytes([0x80, 0x37, 0x12, 0x40]) + body
v64 = b"".join(z64[i:i + 2][::-1] for i in range(0, len(z64), 2))
n64 = b"".join(z64[i:i + 4][::-1] for i in range(0, len(z64), 4))
check("a byte-swapped N64 dump hashes as the big-endian one", cheevos.rom_hash(rom("a.v64", v64)), md5(z64))
check("a little-endian N64 dump hashes as the big-endian one", cheevos.rom_hash(rom("a.n64", n64)), md5(z64))

zipped = os.path.join(folder, "a.zip")
with zipfile.ZipFile(zipped, "w") as archive:
    archive.writestr("inner.nes", b"NES\x1a" + b"\0" * 12 + body)
check("a zipped ROM is hashed from the file inside", cheevos.rom_hash(zipped), md5(body))
check("an arcade set is known by its file name",
      cheevos.rom_hash(os.path.join(folder, "sets", "someset.zip"), arcade=True), md5(b"someset"))
check("a missing file has no hash", cheevos.rom_hash(os.path.join(folder, "gone.gba")), "")

section("the lookup")
asked = []


def fake_get_json(url, headers=None, failure=None):
    asked.append(url)
    if "m=down" in url:
        return None
    return {"Success": True, "GameID": 1234} if "m=abc" in url else {"Success": True, "GameID": 0}


net.get_json = fake_get_json
check("a known hash names the game", cheevos.game_for_hash("abc"), 1234)
check("an unknown one names none", cheevos.game_for_hash("def"), 0)
check("no answer is not the same as no game", cheevos.game_for_hash("down"), None)
check("no hash asks nothing", (cheevos.game_for_hash(""), len(asked)), (0, 3))

summary()
