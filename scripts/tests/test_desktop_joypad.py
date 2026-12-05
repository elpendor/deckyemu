#!/usr/bin/env python3
"""On a desktop RetroArch reads pads through SDL2; on a Deck it keeps its own.

    python scripts/tests/test_desktop_joypad.py

Only SDL honours the list Steam gives every game of the pads Steam Input is
already wrapping, so on a desktop the raw pad stays out and one controller is
one player. A Deck's controls are never a raw pad. See ra_overrides.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402  -- points appenv at scratch

import hardware  # noqa: E402
import ra_overrides  # noqa: E402

_desktop = lambda name: {"sys_vendor": "ASUS"}.get(name, "")  # noqa: E731
_deck = lambda name: {"sys_vendor": "Valve", "product_name": "Jupiter"}.get(name, "")  # noqa: E731
_real = hardware._dmi


def _driver():
    path = ra_overrides.write_override_config("keep")
    with open(path, encoding="utf-8") as handle:
        lines = [line for line in handle if line.startswith("input_joypad_driver ")]
    return lines


try:
    section("which joypad driver DeckyEmu's games get")
    hardware._dmi = _desktop
    check("a desktop names sdl2", _driver(), ['input_joypad_driver = "sdl2"\n'])
    hardware._dmi = _deck
    check("a Deck names none, keeping RetroArch's own", _driver(), [])
finally:
    hardware._dmi = _real

if __name__ == "__main__":
    summary()
