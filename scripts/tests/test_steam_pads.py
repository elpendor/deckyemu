#!/usr/bin/env python3
"""The pads Steam holds open join the list of pads SDL skips.

    python scripts/tests/test_steam_pads.py

Steam's own list missed an 8BitDo Ultimate 2.4G (2dc8:3106), so RetroArch read
it raw beside Steam's virtual pad and opened its menu on Home as Steam opened
its own (Fedora, Dec 2026). See launchers.steam_pads.
"""

import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402

import launchers  # noqa: E402

root = tempfile.mkdtemp()
proc = os.path.join(root, "proc")
sysfs = os.path.join(root, "sys")


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def _process(pid, comm, devices):
    _write(os.path.join(proc, str(pid), "comm"), comm + "\n")
    fd = os.path.join(proc, str(pid), "fd")
    os.makedirs(fd, exist_ok=True)
    for number, device in enumerate(devices):
        os.symlink(device, os.path.join(fd, str(number)))


# A raw 8BitDo through evdev, a pad through hidraw in upper case, one already
# on Steam's list, and a pad some other program has open.
_write(os.path.join(sysfs, "class/input/event18/device/id/vendor"), "2dc8\n")
_write(os.path.join(sysfs, "class/input/event18/device/id/product"), "3106\n")
_write(os.path.join(sysfs, "class/hidraw/hidraw4/device/uevent"),
       "HID_NAME=Pad\nHID_ID=0003:0000054C:00000CE6\n")
_write(os.path.join(sysfs, "class/input/event20/device/id/vendor"), "28de\n")
_write(os.path.join(sysfs, "class/input/event20/device/id/product"), "1205\n")
_write(os.path.join(sysfs, "class/input/event9/device/id/vendor"), "045e\n")
_write(os.path.join(sysfs, "class/input/event9/device/id/product"), "028e\n")
_process(100, "steam", ["/dev/input/event18", "/dev/null", "/dev/hidraw4"])
_process(101, "steam", ["/dev/input/event18", "/dev/input/event20"])
_process(200, "other", ["/dev/input/event9"])


def run(given):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
           "_dke_proc": proc, "_dke_sys": sysfs}
    if given is not None:
        env["SDL_GAMECONTROLLER_IGNORE_DEVICES"] = given
    out = subprocess.run(
        ["sh", "-c", launchers.steam_pads()
         + '\nprintf %s "${SDL_GAMECONTROLLER_IGNORE_DEVICES-unset}"'],
        env=env, capture_output=True, text=True, check=True)
    return out.stdout


section("what a game is told to skip")
check("Steam's pads join its list, once each, and no one else's",
      run("0x28de/0x1205,0x2dc8/0x6012"),
      "0x28de/0x1205,0x2dc8/0x6012,0x2dc8/0x3106,0x054c/0x0ce6")
check("with Steam Input off for the game there is no list, and none is made",
      run(None), "unset")
check("nor from an empty one", run(""), "")

section("every launcher carries it")
source = open(launchers.__file__, encoding="utf-8").read()
check("a game's, and an emulator's own window",
      ["steam_pads()" in source.split("def %s(" % name)[1].split("\ndef ")[0]
       for name in ("write_launcher", "write_gui_launcher")], [True, True])

if __name__ == "__main__":
    summary()
