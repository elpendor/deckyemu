#!/usr/bin/env python3
"""BigPEmu's port one is Steam's pad, whatever BigPEmu met first.

    python scripts/tests/test_bigpemu_pads.py

On a PC, BigPEmu had once met the 8BitDo itself and bound port one to it.
With Steam Input on for every game, Steam hides that pad from the game, and
auto-assign gave Steam's pad port two: Pitfall answered nothing. Removing the
old pad left port one empty, since auto-assign does not move a pad it has
placed. Clearing every pad binding is what put Steam's pad on port one.

The device ids are the shapes SDL gives; the 8BitDo's is made up.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import TMP, check, section, summary  # noqa: E402

import emu_config  # noqa: E402
from emulator_catalog import bigpemu  # noqa: E402

STEAM = "030079F6DE280000FF11000001000000"
# Another machine's Steam pad: the name checksum differs, the ids do not.
STEAM_ELSEWHERE = "03001234DE280000FF11000001000000"
OTHER = "03000000C82D00000631000014010000"


def _device(*pads, keyboard=True):
    triggers = ([{"B_KB": True, "B_ID": 4, "B_AH": 0.0}] if keyboard else []) + [
        {"B_KB": False, "B_ID": 2, "B_AH": 0.0, "B_DevID": pad} for pad in pads]
    return {"DeviceType": 0, "Bindings": [{"Triggers": list(triggers)} for _ in range(3)]}


def _config(name, port_one, port_two):
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"BigPEmuConfig": {"Input": {
            "AutoAssign": 1, "Device0": port_one, "Device1": port_two}}}, handle)
    return path


def _pads(path, port):
    data = json.load(open(path, encoding="utf-8"))["BigPEmuConfig"]["Input"][port]
    return sorted({trigger.get("B_DevID", "KB") for binding in data["Bindings"]
                   for trigger in binding["Triggers"]})


section("port one on another pad, Steam's on port two")
_stuck = _config("stuck.bigpcfg", _device(OTHER), _device(STEAM, keyboard=False))
check("is repaired", bigpemu.steam_pad_on_port_one(_stuck), True)
check("port one keeps only the keyboard", _pads(_stuck, "Device0"), ["KB"])
check("and port two is cleared, for auto-assign to bind in order",
      _pads(_stuck, "Device1"), [])
check("a second pass finds nothing more to do", bigpemu.steam_pad_on_port_one(_stuck), False)

section("port one already on Steam's pad")
_good = _config("good.bigpcfg", _device(STEAM), _device(OTHER))
check("is left alone", bigpemu.steam_pad_on_port_one(_good), False)
check("custom bindings and all", _pads(_good, "Device1"), [OTHER, "KB"])
_far = _config("far.bigpcfg", _device(STEAM_ELSEWHERE), _device())
check("on any machine's Steam pad", bigpemu.steam_pad_on_port_one(_far), False)

section("nothing to repair")
_fresh = _config("fresh.bigpcfg", _device(), _device(keyboard=False))
check("no pad bound anywhere", bigpemu.steam_pad_on_port_one(_fresh), False)
check("no file yet", bigpemu.steam_pad_on_port_one(os.path.join(TMP, "none.bigpcfg")), False)

section("it runs with the setup")
check("registered for BigPEmu's config",
      emu_config._REPAIRS.get(".bigpemu_userdata/BigPEmuConfig.bigpcfg"),
      bigpemu.steam_pad_on_port_one)

if __name__ == "__main__":
    summary()
