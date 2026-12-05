#!/usr/bin/env python3
"""Which machine this is, and what only a Deck gets.

    python scripts/tests/test_hardware.py

A desktop running Big Picture is supported, so nothing refuses on the answer.
What it still decides is hardware only a Deck has -- the IMU the motion server
reads -- and the failure worth guarding against there is taking that away from
a real Deck, so the Deck cases are stated as loudly as the desktop ones.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402

import hardware  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import main as plugin_main  # noqa: E402


def _as(vendor, product):
    """Answer as a machine reporting these DMI fields."""
    real = hardware._dmi

    def fake(name):
        return {"sys_vendor": vendor, "product_name": product}.get(name, "")

    hardware._dmi = fake
    try:
        return hardware.detect()
    finally:
        hardware._dmi = real


section("what the hardware says it is")
# Read off a real Deck over ssh rather than recalled: sys_vendor is "Valve" and
# product_name "Galileo" on the OLED, both world-readable so this needs no
# privileges. "Jupiter" is Valve's published name for the LCD and is *not*
# verified here -- which is exactly why the vendor decides and the board name
# only labels the answer.
check("an OLED Deck is a Deck", _as("Valve", "Galileo")["deck"], True)
check("and is named as one", _as("Valve", "Galileo")["model"], "Steam Deck (OLED)")
check("an LCD Deck is a Deck", _as("Valve", "Jupiter")["deck"], True)
# The case a whitelist gets wrong: hardware released after this version shipped.
check("a Valve board this version has never heard of is still a Deck",
      _as("Valve", "Neptune 3")["deck"], True)
check("the vendor is matched whatever its case", _as("VALVE", "Galileo")["deck"], True)

check("a desktop is not", (_as("ASUS", "System Product Name")["deck"],
                           _as("ASUS", "System Product Name")["why"]), (False, "desktop"))
check("and is described by what it actually said", _as("LENOVO", "20XW")["model"], "LENOVO 20XW")
# A machine with no DMI at all is not called a desktop on a guess.
check("a machine that says nothing is 'unknown'",
      (_as("", "")["deck"], _as("", "")["why"]), (False, "unknown"))
_real = hardware._dmi
hardware._dmi = lambda name: {"sys_vendor": "ASUS", "product_name": "X"}.get(name, "")
try:
    check("the report line names a desktop as one", hardware.describe(), "ASUS X (desktop)")
finally:
    hardware._dmi = _real

# os-release is deliberately not consulted: a Deck running Bazzite reports
# Fedora and is still a Deck, and a desktop running HoloISO reports SteamOS and
# is not one. The firmware tables are what the hardware says about itself.
check("the answer does not come from the distribution",
      "os-release" in open(hardware.__file__, encoding="utf-8").read().split('"""')[2],
      False)


section("nothing the panel calls is refused on a desktop")
# Until Dec 2026 every method that changed anything was refused off a Deck,
# behind an override. Desktop support removed that; this is what stops it
# coming back as a leftover wrapper.
import asyncio  # noqa: E402

_plugin = plugin_main.Plugin()
_plugin.loop = asyncio.new_event_loop()
_plugin._install = None
_plugin._cores = []
_plugin._emulators = []
_real_dmi = hardware._dmi
try:
    hardware._dmi = lambda name: {"sys_vendor": "ASUS",
                                  "product_name": "System Product Name"}.get(name, "")

    def _call(method):
        try:
            _plugin.loop.run_until_complete(method())
        except Exception as error:  # noqa: BLE001 -- only reaching the body matters
            return "ran (%s)" % type(error).__name__ if "Steam Deck" not in str(error) else "refused"
        return "ran"

    check("a method that changes things runs on a desktop",
          _call(_plugin.list_systems).startswith("ran"), True)
    check("and the gate's names are gone",
          (hasattr(plugin_main, "UNGATED_METHODS"), hasattr(plugin_main, "UnsupportedDevice")),
          (False, False))
finally:
    hardware._dmi = _real_dmi
    _plugin.loop.close()


section("where Steam is")
# ~/.steam/root is Steam's own link to its install, wherever that is; a Deck and
# Fedora's package put it in ~/.local/share/Steam, Debian's elsewhere.
import shutil  # noqa: E402
import tempfile  # noqa: E402

import sysenv  # noqa: E402

_home = tempfile.mkdtemp()
_saved_home = os.environ.get("DECKYEMU_USER_HOME")
os.environ["DECKYEMU_USER_HOME"] = _home
try:
    check("with no Steam at all, the usual place",
          sysenv.steam_dir(), os.path.join(_home, ".local", "share", "Steam"))
    _install = os.path.join(_home, ".steam", "debian-installation")
    os.makedirs(os.path.join(_install, "steamui"))
    os.symlink(_install, os.path.join(_home, ".steam", "root"))
    check("the root link is followed to the real install",
          sysenv.steam_dir(), os.path.realpath(_install))
    check("which is not mistaken for the Flatpak build", sysenv.only_flatpak_steam(), False)
    os.remove(os.path.join(_home, ".steam", "root"))
    shutil.rmtree(_install)
    os.makedirs(os.path.join(_home, sysenv.FLATPAK_STEAM_DIR, "steamui"))
    check("only the Flatpak build is told apart, so it can be reported",
          sysenv.only_flatpak_steam(), True)
finally:
    if _saved_home is None:
        os.environ.pop("DECKYEMU_USER_HOME", None)
    else:
        os.environ["DECKYEMU_USER_HOME"] = _saved_home
    shutil.rmtree(_home, ignore_errors=True)


section("motion is not offered to a machine with no sensors to read")
# Measured on an ASUS desktop running Decky before this existed: the Deck's gyro
# server downloaded, and every launcher for an emulator that speaks DSU was
# rewritten to start it. It bound its UDP port and sent nothing, because
# there is no Deck controller behind it -- so the cost was a download, a
# launch and the `exec` those launchers give up, for no reading ever.
#
# Nothing here writes a stand-in binary. `installed_tool` and `ensure_tool` are
# faked instead, because every suite shares one temporary tree and one process:
# a stand-in motion server left behind breaks the checks elsewhere that assert a
# server nobody fetched is absent. Remove whatever a suite creates outside its
# own section.
import emu_install  # noqa: E402
import emulator_catalog  # noqa: E402

_motion_entry = emulator_catalog.find("ryujinx")
check("the entry under test really does declare a motion server",
      bool((_motion_entry.get("motion") or {}).get("server")), True)

_real_dmi = hardware._dmi
_real_installed = emu_install.installed_tool
_real_ensure = emu_install.ensure_tool
_fetched = []
try:
    # As if the binary were already downloaded, so what is under test is the
    # decision and not whether a file happens to be there.
    emu_install.installed_tool = lambda name: "/tmp/gyro-dsu/sdgyrodsu" if name else ""
    emu_install.ensure_tool = lambda spec, now=None: (_fetched.append(spec.get("name")),
                                                      ("/tmp/gyro-dsu/sdgyrodsu", ""))[1]

    hardware._dmi = lambda name: {"sys_vendor": "ASUS",
                                  "product_name": "System Product Name"}.get(name, "")
    check("a desktop is handed no server to bake into a launcher",
          emu_install.motion_server(_motion_entry), "")
    del _fetched[:]
    check("and nothing is downloaded for it",
          (emu_install.ensure_motion_server(_motion_entry), _fetched),
          (("", ""), []))
    # No new words for this case: `declared` already means "there is motion to
    # talk about", and the panel's line is empty when it is false.
    check("and the panel says nothing rather than reporting it missing",
          emu_install.motion_state(_motion_entry)["declared"], False)

    # The loud half. Refusing motion on a real Deck would take the gyro from
    # every user who has one, which is far more expensive than the waste above.
    hardware._dmi = lambda name: {"sys_vendor": "Valve",
                                  "product_name": "Galileo"}.get(name, "")
    check("a Deck still gets its server in the launcher",
          emu_install.motion_server(_motion_entry), "/tmp/gyro-dsu/sdgyrodsu")
    del _fetched[:]
    check("a Deck still fetches it",
          (emu_install.ensure_motion_server(_motion_entry)[0], _fetched),
          ("/tmp/gyro-dsu/sdgyrodsu", ["gyro-dsu"]))
    check("and still reports it",
          emu_install.motion_state(_motion_entry)["declared"], True)
    # A Valve board nobody has heard of yet keeps its sensors too, for the same
    # reason the vendor alone decides `supported`.
    hardware._dmi = lambda name: {"sys_vendor": "Valve",
                                  "product_name": "Neptune 3"}.get(name, "")
    check("as does a Valve board this version has never heard of",
          bool(emu_install.motion_server(_motion_entry)), True)
finally:
    hardware._dmi = _real_dmi
    emu_install.installed_tool = _real_installed
    emu_install.ensure_tool = _real_ensure


section("the screen games are drawn on")

import types  # noqa: E402

import emu_config  # noqa: E402

_XRANDR = """Screen 0: minimum 16 x 16, current 4480 x 1440, maximum 32767 x 32767
DP-1 connected 1920x1080+0+0 (normal left inverted right x axis y axis) 527mm x 296mm
   1920x1080     60.00*+  50.00
HDMI-1 disconnected (normal left inverted right x axis y axis)
   1600x900      60.00*
DP-2 connected primary 2560x1440+1920+0 (normal left inverted right) 597mm x 336mm
   2560x1440    239.88*+ 143.97
   1920x1080    119.88
"""
_real_dmi = hardware._dmi
_real_run = hardware.subprocess.run
_answer = {"out": _XRANDR}


def _fake_run(argv, **kwargs):
    if _answer["out"] is None:
        raise OSError("no xrandr")
    return types.SimpleNamespace(stdout=_answer["out"], returncode=0)


try:
    hardware.subprocess.run = _fake_run
    hardware._dmi = lambda name: {"sys_vendor": "Valve", "product_name": "Jupiter"}.get(name, "")
    check("a Deck's panel, without asking", hardware.screen_size(), (1280, 800))
    hardware._dmi = lambda name: {"sys_vendor": "ASUS"}.get(name, "")
    check("a desktop's primary output, not the first one", hardware.screen_size(), (2560, 1440))
    check("the screen picked for Game Mode, when it is connected",
          hardware.screen_size("DP-1"), (1920, 1080))
    check("not one that is unplugged", hardware.screen_size("HDMI-1"), (2560, 1440))
    _answer["out"] = _XRANDR.replace(" primary", "")
    check("else the first connected output", hardware.screen_size(), (1920, 1080))
    _answer["out"] = None
    check("no answer: the Deck's size, as it always was", hardware.screen_size(), (1280, 800))
    _answer["out"] = _XRANDR
    check("the placeholders a setup's values use",
          emu_config._expand({"XResolution": emu_config.SCREEN_WIDTH_TOKEN,
                              "YResolution": emu_config.SCREEN_HEIGHT_TOKEN}),
          {"XResolution": "2560", "YResolution": "1440"})
    _real_chosen = emu_config.game_mode.chosen_screen
    emu_config.game_mode.chosen_screen = lambda: "DP-1"
    try:
        check("and they follow the screen picked for Game Mode",
              emu_config._expand({"XResolution": emu_config.SCREEN_WIDTH_TOKEN}),
              {"XResolution": "1920"})
    finally:
        emu_config.game_mode.chosen_screen = _real_chosen
finally:
    hardware.subprocess.run = _real_run
    hardware._dmi = _real_dmi


if __name__ == "__main__":
    summary()
