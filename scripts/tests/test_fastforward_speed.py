#!/usr/bin/env python3
"""Fast forward runs at the chosen speed, 3x unless told otherwise.

    python scripts/tests/test_fastforward_speed.py

RetroArch's own default is unlimited, which on a Deck runs a handheld game ten
times over and more: too fast to play through. The speed goes into the
per-launch override, so the user's retroarch.cfg keeps whatever it had.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402  -- points appenv at scratch

import ra_overrides  # noqa: E402
import store  # noqa: E402


def ratio(settings):
    path = ra_overrides.write_override_config("keep", "off", settings)
    with open(path, encoding="utf-8") as handle:
        lines = [line for line in handle if line.startswith("fastforward_ratio")]
    return lines[0].strip() if lines else ""


section("fast forward speed")
check("the default is 3x", store.get_settings()["fastforward_speed"], "3")
check("and that is what a launch gets", ratio(store.get_settings()), 'fastforward_ratio = "3.000000"')
check("a chosen speed is written as RetroArch's ratio", ratio({"fastforward_speed": "6"}),
      'fastforward_ratio = "6.000000"')
check("unlimited is RetroArch's 0", ratio({"fastforward_speed": "unlimited"}),
      'fastforward_ratio = "0.000000"')
check("an unknown value writes nothing, leaving RetroArch's own",
      ratio({"fastforward_speed": "nonsense"}), "")

summary()
