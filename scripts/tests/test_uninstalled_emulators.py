#!/usr/bin/env python3
"""Emulators that would run a file, offered before they are installed.

    python scripts/tests/test_uninstalled_emulators.py

The add flow offered only what was installed, so Banjo-Kazooie went to the N64
core with no word that Lighthouse, which plays only that game, was one install
away. Now the probe lists what the catalog has that is not installed: a port
only for the file it identifies as its game, an emulator only for the system
the file reads as.

The discs here are made up: a header of a few bytes and nothing else.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import TMP, check, section, summary  # noqa: E402

import plugin_probe  # noqa: E402

_FORMATS = {
    "Nintendo - GameCube": ["iso", "gcm", "rvz"],
    "Sony - PlayStation": ["chd", "cue"],
}


def _disc(name, header):
    path = os.path.join(TMP, name)
    with open(path, "wb") as handle:
        handle.write(header + bytes(64))
    return path


def _offered(path, extension, installed=(), systems=()):
    return [one["emulator_id"] for one in plugin_probe._uninstalled_for(
        path, extension, set(installed), list(systems), _FORMATS)]


section("a port, only for its own game")
_tp = _disc("tp.iso", b"GZ2E01")
_ww = _disc("ww.iso", b"GZLE01")
check("the disc that reads as its game offers it",
      "dusklight" in _offered(_tp, "iso", systems=["Nintendo - GameCube"]), True)
check("another game in the same format does not",
      "dusklight" in _offered(_ww, "iso", systems=["Nintendo - GameCube"]), False)
check("and once installed it is not offered again",
      "dusklight" in _offered(_tp, "iso", installed=["dusklight"],
                              systems=["Nintendo - GameCube"]), False)
_first = plugin_probe._uninstalled_for(_tp, "iso", set(), ["Nintendo - GameCube"], _FORMATS)
check("it comes before the emulators for the system, and says what it plays",
      (_first[0]["emulator_id"], _first[0]["plays"], _first[0]["port"]),
      ("dusklight", "The Legend of Zelda: Twilight Princess", True))

section("an emulator, only for the file's system")
_ps1 = _disc("game.chd", b"")
check("a PlayStation disc offers DuckStation",
      "duckstation" in _offered(_ps1, "chd", systems=["Sony - PlayStation"]), True)
check("the same format taken as another system does not",
      "duckstation" in _offered(_ps1, "chd", systems=["Sega - Saturn"]), False)
check("and a GameCube disc never offers it",
      "duckstation" in _offered(_tp, "iso", systems=["Nintendo - GameCube"]), False)
check("its system is said, for the system line",
      [one["system"] for one in plugin_probe._uninstalled_for(
          _ps1, "chd", set(), ["Sony - PlayStation"], _FORMATS)
       if one["emulator_id"] == "duckstation"],
      ["Sony - PlayStation"])

section("the whole probe, for a GameCube disc where the folder says nothing")
# A GameCube ISO in the transfer folder was suggested PCSX2, first among
# `.iso`: the disc's own system was read, but only after the ranking.
import asyncio  # noqa: E402
import installer  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from main import Plugin  # noqa: E402


def _emulator(entry_id, name, database):
    return {"id": entry_id, "name": name, "kind": "flatpak", "target": "org.x." + entry_id,
            "args": "{rom}", "databases": [database], "extensions": ["iso"]}


plugin = Plugin()
plugin.loop = asyncio.new_event_loop()
plugin._cores = []
plugin._install = None
plugin._emulators = [_emulator("pcsx2", "PCSX2", "Sony - PlayStation 2"),
                     _emulator("dolphin", "Dolphin", "Nintendo - GameCube")]
_real_formats = installer.database_extensions
installer.database_extensions = lambda force=False: _FORMATS
try:
    _gc = os.path.join(TMP, "inbox-like", "Twilight.iso")
    os.makedirs(os.path.dirname(_gc), exist_ok=True)
    with open(_gc, "wb") as handle:
        # The game id, then the GameCube magic word where every disc has it.
        handle.write(b"GZ2E01".ljust(0x1C, b"\0") + bytes.fromhex("c2339f3d") + bytes(64))
    _answer = plugin.loop.run_until_complete(plugin.probe_rom(_gc))
    check("the disc's own system picks Dolphin, not PCSX2",
          _answer["suggested_core_id"], "emu:dolphin")
    check("and Dusklight, which plays this disc, is offered to install",
          [one["emulator_id"] for one in _answer["uninstalled_emulators"]][:1], ["dusklight"])
    # What the picker orders by: the disc's word, not every system `.iso` is.
    check("and says the file's own system, for the picker to order by",
          _answer["file_systems"], ["Nintendo - GameCube"])

    # An Xbox disc, with emulators only for other systems installed: the one
    # last used for `.iso` was suggested, and xemu never came up.
    installer.database_extensions = lambda force=False: dict(
        _FORMATS, **{"Microsoft - Xbox": ["iso"]})
    _xbox = os.path.join(TMP, "inbox-like", "Harbor Dash.iso")
    with open(_xbox, "wb") as handle:
        handle.seek(0x10000)
        handle.write(b"MICROSOFT*XBOX*MEDIA" + (33).to_bytes(4, "little")
                     + (25).to_bytes(4, "little"))
        handle.seek(33 * 2048)
        handle.write(bytes(14) + b"default.xbe" + bytes(2048))
    _answer = plugin.loop.run_until_complete(plugin.probe_rom(_xbox))
    check("an Xbox disc suggests nothing that runs another system",
          _answer["suggested_core_id"], "")
    check("and offers xemu to install",
          [one["emulator_id"] for one in _answer["uninstalled_emulators"]], ["xemu"])
finally:
    installer.database_extensions = _real_formats

if __name__ == "__main__":
    summary()
