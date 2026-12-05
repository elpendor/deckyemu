#!/usr/bin/env python3
"""The controller profile handed to RetroArch for Steam Input's virtual pad.

    python scripts/tests/test_pad_profile.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402

import launchers  # noqa: E402

section("the pad Steam hands a game, which matches no shipped profile")
# RetroArch ships 1035 controller profiles and matches on vendor and product id.
# Steam Input's virtual pad calls itself "Microsoft X-Box 360 pad" and carries
# Valve's ids, so the profile whose bindings are exactly right is rejected
# before its name is considered, and an unconfigured pad has no bindings at all:
# the game runs and the controller does nothing.
#
#   [Autoconf] Microsoft X-Box 360 pad 0 (10462/4607) not configured.
#
# Found on a Deck after a reset deleted RetroArch's downloaded profiles, and the
# bindings below were confirmed working there before being written down.
_pad_dir = launchers.write_pad_profile()
_pad_file = os.path.join(_pad_dir, "udev", "Steam Virtual Gamepad.cfg")
check("the profile is written where RetroArch looks", os.path.isfile(_pad_file), True)
_pad = open(_pad_file, encoding="utf-8").read()
# The ids are the whole point: with the bundled profile's Microsoft ids this
# file would be rejected exactly as the bundled one is.
check("under Valve's ids, not Microsoft's",
      ('input_vendor_id = "10462"' in _pad, 'input_product_id = "4607"' in _pad),
      (True, True))
check("for the driver RetroArch actually chose", 'input_driver = "udev"' in _pad, True)
check("with the face buttons the hardware reported",
      [line for line in _pad.splitlines() if line.startswith("input_b_btn")],
      ['input_b_btn = "0"'])
check("and every launch is pointed at it",
      "joypad_autoconfig_dir" in
      open(launchers.write_override_config("startup", "off"), encoding="utf-8").read(),
      True)


section("beside a copy of RetroArch's own profiles")
# Pointing RetroArch at our folder replaces its own, so a pad Steam Input does
# not wrap -- most pads on a desktop -- found nothing. Measured on Fedora with
# an 8BitDo Ultimate: "not configured", while RetroArch's own folder had it.
import shutil  # noqa: E402
import tempfile  # noqa: E402

import ra_overrides  # noqa: E402

_cfg_dir = tempfile.mkdtemp()
_own = os.path.join(_cfg_dir, "own-autoconfig")
os.makedirs(os.path.join(_own, "udev"))
with open(os.path.join(_own, "udev", "8BitDo Ultimate.cfg"), "w") as _h:
    _h.write('input_device = "8BitDo Ultimate"\n')
with open(os.path.join(_cfg_dir, "retroarch.cfg"), "w") as _h:
    _h.write('joypad_autoconfig_dir = "%s"\n' % _own)
try:
    _dir = launchers.write_pad_profile(_cfg_dir)
    check("RetroArch's own profile is in the folder it is pointed at",
          os.path.isfile(os.path.join(_dir, "udev", "8BitDo Ultimate.cfg")), True)
    check("and the Steam pad's is still there", os.path.isfile(_pad_file), True)
    os.remove(os.path.join(_dir, "udev", "8BitDo Ultimate.cfg"))
    launchers.write_pad_profile(_cfg_dir)
    check("an unchanged source is not copied again",
          os.path.isfile(os.path.join(_dir, "udev", "8BitDo Ultimate.cfg")), False)
    check("the folder retroarch.cfg names is the one read",
          ra_overrides._own_autoconfig_dir(_cfg_dir), _own)
    # Fedora's RetroArch leaves an empty one in its config folder.
    os.makedirs(os.path.join(_cfg_dir, "autoconfig"))
    with open(os.path.join(_cfg_dir, "retroarch.cfg"), "w") as _h:
        _h.write("")
    check("an empty profile folder is passed over",
          ra_overrides._own_autoconfig_dir(_cfg_dir) != os.path.join(_cfg_dir, "autoconfig"), True)
finally:
    shutil.rmtree(_cfg_dir, ignore_errors=True)


section("Home opens Steam's menu, never RetroArch's too")
# In Game Mode Steam opens its menu on Home for every pad, and a pad Steam
# Input does not wrap hands the same press to the game. RetroArch's stock
# profiles bind it to RetroArch's menu, so both opened (an 8BitDo on a Fedora
# desktop, Dec 2026). Measured that way on two drivers' profiles.
_cfg_dir = tempfile.mkdtemp()
_own = os.path.join(_cfg_dir, "own-autoconfig")
for _driver, _btn in (("sdl2", "5"), ("udev", "12")):
    os.makedirs(os.path.join(_own, _driver))
    with open(os.path.join(_own, _driver, "Pad.cfg"), "w") as _h:
        _h.write('input_device = "Pad"\ninput_a_btn = "0"\n'
                 'input_menu_toggle_btn = "%s"\ninput_menu_toggle_btn_label = "Home"\n'
                 '  input_menu_toggle_axis = "+9"\n' % _btn)
with open(os.path.join(_cfg_dir, "retroarch.cfg"), "w") as _h:
    _h.write('joypad_autoconfig_dir = "%s"\n' % _own)
try:
    _dir = launchers.write_pad_profile(_cfg_dir)
    _copies = [open(os.path.join(_dir, d, "Pad.cfg"), encoding="utf-8").read()
               for d in ("sdl2", "udev")]
    check("every driver's copy keeps the pad's buttons and loses the menu on Home",
          [("input_a_btn" in c, "menu_toggle" in c) for c in _copies],
          [(True, False), (True, False)])
    check("and so does the Steam pad's own profile",
          "menu_toggle" in open(_pad_file, encoding="utf-8").read(), False)
    _override = open(launchers.write_override_config("startup", "start_select"),
                     encoding="utf-8").read()
    check("player 1's own binding is cleared too, which would win over a profile",
          ('input_menu_toggle_btn = "nul"' in _override,
           'input_menu_toggle_axis = "nul"' in _override), (True, True))
    check("while DeckyEmu's menu combo stays",
          "input_menu_toggle_gamepad_combo" in _override, True)
finally:
    shutil.rmtree(_cfg_dir, ignore_errors=True)
    shutil.rmtree(launchers.AUTOCONFIG_DIR, ignore_errors=True)


if __name__ == "__main__":
    summary()
