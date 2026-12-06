#!/usr/bin/env python3
"""A desktop's controllers: every emulator on Steam's virtual pads.

    python scripts/tests/test_desktop_pads.py

On a desktop the controller is whatever is plugged in. An 8BitDo reached
Dolphin as itself, because Steam left Wind Waker on its Steam Input default,
and Dolphin's bindings named another pad: no button did anything. So a desktop
runs every emulator on Steam's virtual pads -- Steam Input on for every game,
the pads under their own names -- and a launch without them stops and says so.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import TMP, check, section, summary  # noqa: E402

import emulators  # noqa: E402
import hardware  # noqa: E402
import launch_gate  # noqa: E402
import launchers  # noqa: E402
import steam_shortcuts  # noqa: E402
import sysenv  # noqa: E402
from emulator_catalog import deck_gyro  # noqa: E402

_real = (hardware.detect, sysenv.steam_dir, steam_shortcuts.ours)


def _on(deck):
    hardware.detect = lambda: {"deck": deck}


try:
    section("each game's Steam Input setting, read from Steam's own file")
    _steam = os.path.join(TMP, "desktop-steam")
    _config = os.path.join(_steam, "userdata", "42", "config")
    os.makedirs(_config, exist_ok=True)
    # Steam writes a shortcut's id signed in this file: 3156645848 is
    # -1138321448 as a signed 32-bit number.
    with open(os.path.join(_config, "localconfig.vdf"), "w") as handle:
        handle.write('''"UserLocalConfigStore"
{
\t"apps"
\t{
\t\t"2411872935"
\t\t{
\t\t\t"UseSteamControllerConfig"\t\t"2"
\t\t}
\t\t"-1138321448"
\t\t{
\t\t\t"UseSteamControllerConfig"\t\t"1"
\t\t}
\t\t"700"
\t\t{
\t\t\t"UseSteamControllerConfig"\t\t"0"
\t\t}
\t\t"800"
\t\t{
\t\t\t"SteamControllerRumble"\t\t"-1"
\t\t}
\t}
}
''')
    sysenv.steam_dir = lambda: _steam
    check("on, default and off, signed ids read as Steam's app ids",
          steam_shortcuts.steam_input_settings(),
          {2411872935: 2, 3156645848: 1, 700: 0})

    steam_shortcuts.ours = lambda: [
        {"app_id": 2411872935, "title": "On"},
        {"app_id": 3156645848, "title": "Default"},
        {"app_id": 700, "title": "Turned off"},
        {"app_id": 900, "title": "Never set"},
        {"app_id": 901, "title": launchers.SETUP_SHORTCUT_TITLE},
    ]
    check("Steam Input is wanted on for games on the default, never for one "
          "turned off, nor the setup shortcut",
          steam_shortcuts.steam_input_wanted(), [900, 3156645848])

    section("the pads every emulator gets")
    _vita = {"id": "vita3k", "env": {**deck_gyro.motion_env(), "DISABLE_GAMESCOPE_WSI": "1"}}
    _on(True)
    check("on a Deck, Vita3K keeps the Deck's own pad and its sensors",
          emulators.resolved_env(_vita), dict(_vita["env"]))
    _on(False)
    check("on a desktop, Steam's virtual pad, under its own name",
          emulators.resolved_env(_vita),
          {"DISABLE_GAMESCOPE_WSI": "1", "SteamVirtualGamepadInfo": ""})
    check("and the same for an emulator with nothing of its own",
          emulators.resolved_env({"id": "pcsx2"}), {"SteamVirtualGamepadInfo": ""})

    section("shadPS4's Vulkan driver")
    from emulator_catalog import shadps4  # noqa: E402

    _ps4 = {"id": "shadps4", "env": dict(shadps4.ENTRY["env"])}
    _on(True)
    check("on a Deck, pinned to the Deck's AMD driver, so it never picks the CPU",
          emulators.resolved_env(_ps4)["VK_DRIVER_FILES"],
          shadps4.DECK_VULKAN_ENV["VK_DRIVER_FILES"])
    _on(False)
    # An NVIDIA PC with the AMD driver pinned had no GPU at all.
    _desk = emulators.resolved_env(_ps4)
    check("on a desktop, not pinned to any vendor, and the CPU renderer is off",
          ("VK_DRIVER_FILES" in _desk, _desk.get("VK_LOADER_DRIVERS_DISABLE")),
          (False, "*lvp*"))

    section("a launch with no virtual pad stops on a desktop")
    _emulator = {"id": "dolphin", "kind": "flatpak", "target": "org.DolphinEmu.dolphin-emu"}
    _on(True)
    check("not checked on a Deck",
          "steaminput" in launch_gate.preflight("/x.iso", _emulator, None, ""), False)
    _on(False)
    check("checked for an emulator on a desktop",
          "steaminput" in launch_gate.preflight("/x.iso", _emulator, None, ""), True)
    check("not for RetroArch, which reads the pads itself",
          "steaminput" in launch_gate.preflight("/x.sfc", None, {}, "/c.so"), False)
finally:
    hardware.detect, sysenv.steam_dir, steam_shortcuts.ours = _real

if __name__ == "__main__":
    summary()
