#!/usr/bin/env python3
"""Saves moving between a Deck and a PC: what describes one machine stays on
it, saves already in the storage are not "not copied" after a restore, and a
second's rounding is not a difference.

    python scripts/tests/test_cross_device.py

Measured on a PC restored from a Deck's backup with both on one Dropbox: all
fourteen emulators read as holding saves not copied, though six matched the
storage exactly, and the rest differed in emulator settings files -- a Deck's
resolution and pad bindings travelling to the PC with the saves -- and in
Ryujinx saves recorded a second apart.
"""

import io
import json
import os
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402

import appenv  # noqa: E402
import cloudsync  # noqa: E402
import emulator_catalog  # noqa: E402
import fullbackup  # noqa: E402
import savedata  # noqa: E402
from emulator_catalog import schema  # noqa: E402

home = tempfile.mkdtemp()
root = os.path.join(home, "dolphin")


def drop(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w") as handle:
        handle.write(text)
    os.utime(path, (1700000000, 1700000000))
    return path


save = drop(os.path.join(root, "data", "GC", "MemoryCardA.raw"), "card")
config = drop(os.path.join(root, "config", "dolphin-emu", "Dolphin.ini"), "this PC's screen")
pads = drop(os.path.join(root, "config", "dolphin-emu", "Profiles", "x.ini"), "profile")
cookie = drop(os.path.join(root, "config", "pulse", "cookie"), "secret")

SOURCE = {"id": "dolphin", "name": "Dolphin", "whole": True,
          "roots": [("dolphin", root)], "except": (),
          "machine": ("Dolphin.ini", "Profiles/") + savedata.FLATPAK_MACHINE}
real_sources = savedata._all_sources
savedata._all_sources = lambda empty=False, anywhere=False: [SOURCE]
cloudsync.STATE_DIR = os.path.join(home, "state")

section("what describes this machine is not copied between devices")
check("the cloud's list of files leaves out its config, profiles and sound cookie",
      sorted(cloudsync._local_files(SOURCE)), ["dolphin/data/GC/MemoryCardA.raw"])
check("and so does what rclone is told",
      all(rule in cloudsync._excludes(SOURCE)
          for rule in ("**/Dolphin.ini", "**/Profiles/**", "**/pulse/**")), True)
check("a file of the machine is held back coming down",
      (cloudsync._held_back(SOURCE, "config/dolphin-emu/Dolphin.ini"),
       cloudsync._held_back(SOURCE, "data/GC/MemoryCardA.raw")), (True, False))
check("but the full backup still carries them, for a reset Deck",
      sorted(rel for _, rel in savedata._walk(root, (), SOURCE["except"])),
      ["config/dolphin-emu/Dolphin.ini", "config/dolphin-emu/Profiles/x.ini",
       "config/pulse/cookie", "data/GC/MemoryCardA.raw"])

section("records from before a file was held back")
cloudsync._keep_mine("dolphin", {"device": "deck-x", "at": 1, "files": dict(
    {name: {"size": size, "mtime": mtime}
     for name, (size, mtime) in cloudsync._local_files(SOURCE).items()},
    **{"dolphin/config/dolphin-emu/Dolphin.ini": {"size": 3, "mtime": 1}})},
    "dropbox")
check("a held-back file in this machine's old record is not a change",
      cloudsync.changed_since_push("dolphin", "dropbox"), False)
real_state_early = cloudsync._remote_state
cloudsync._remote_state = lambda remote, source_id, seconds, quick=False: (
    {"device": "deck-other", "at": 9, "files": {
        "dolphin/config/dolphin-emu/Dolphin.ini": {"size": 3, "mtime": 1}}}, "")
try:
    check("nor is one up there missing here, so a launch fetches nothing",
          cloudsync.compare("dropbox", "dolphin")["missing"], 0)
finally:
    cloudsync._remote_state = real_state_early
os.remove(os.path.join(cloudsync.STATE_DIR, "dolphin.json"))

section("the catalog says which files those are")
listed = {e["id"]: e.get("saves_machine") for e in emulator_catalog.CATALOG}
check("every emulator saved whole names its machine files, but Azahar, whose "
      "one config never travels at all",
      sorted(e["id"] for e in emulator_catalog.CATALOG
             if not schema.saves_of(e) and not e.get("saves_machine")), ["azahar"])
check("Dolphin's pads and screen are among them",
      {"Dolphin.ini", "GCPadNew.ini", "WiimoteNew.ini"} <= set(listed["dolphin"]), True)
check("and a definition with a path in it is refused",
      any("saves_machine" in problem for problem in schema.validate(
          dict(emulator_catalog.find("dolphin"), saves_machine=["config/Dolphin.ini"]))),
      True)

section("a restore never places another machine's own files")
bundle_path = os.path.join(home, "from-deck.zip")
with zipfile.ZipFile(bundle_path, "w") as bundle:
    bundle.writestr(fullbackup.MANIFEST, json.dumps({"format": fullbackup.FORMAT}))
    bundle.writestr("saves/dolphin/dolphin/config/dolphin-emu/Dolphin.ini", "the Deck's 1280x800")
    bundle.writestr("saves/dolphin/dolphin/data/GC/MemoryCardA.raw", "the Deck's card")
# A Deck's Dolphin pads placed on a PC bound a pad that was not there. Two
# Decks, or one before a reset, differ in screen, dock and controller too.
for _how, _kwargs in (("merging", {"merge": True}), ("replacing", {"merge": False}),
                      ("receiving some games", {"games": []})):
    drop(config, "this PC's screen")
    drop(save, "card")
    fullbackup.restore(bundle_path, keep=False, **_kwargs)
    check("%s: this PC's screen settings stay" % _how,
          open(config).read(), "this PC's screen")
    if _how != "receiving some games":
        check("%s: and the save comes" % _how, open(save).read(), "the Deck's card")
os.remove(config)
fullbackup.restore(bundle_path, keep=False, merge=False)
check("one this machine lacks is not placed either: the emulator writes its own",
      os.path.exists(config), False)

section("after a restore, saves the storage already has are not waiting")
drop(save, "card")
drop(config, "this PC's screen")
here = cloudsync._local_files(SOURCE)
size, mtime = here["dolphin/data/GC/MemoryCardA.raw"]
real_state = cloudsync._remote_state


def storage(files):
    cloudsync._remote_state = lambda remote, source_id, seconds, quick=False: (
        {"device": "deck-1d94c7e0", "at": 5000, "files": files}, "")


try:
    if os.path.isdir(cloudsync.STATE_DIR):
        for name in os.listdir(cloudsync.STATE_DIR):
            os.remove(os.path.join(cloudsync.STATE_DIR, name))
    storage({"dolphin/data/GC/MemoryCardA.raw": {"size": size, "mtime": mtime + 1},
             "dolphin/data/Wii/SYSCONF": {"size": 9, "mtime": 1}})
    check("before: it reads as never sent", cloudsync.changed_since_push("dolphin", "dropbox"), True)
    check("a save a second apart, the size the same, is the same save, and is taken",
          cloudsync.adopt_matching("dropbox"), ["dolphin"])
    check("after: nothing to send", cloudsync.changed_since_push("dolphin", "dropbox"), False)
    check("and a launch sees the storage's own record, so it asks nothing",
          cloudsync.sync_differences("dropbox", "dolphin")["names"], [])

    os.remove(os.path.join(cloudsync.STATE_DIR, "dolphin.json"))
    storage({"dolphin/data/GC/MemoryCardA.raw": {"size": size + 1, "mtime": mtime}})
    check("a save that differs is not taken, and still waits",
          (cloudsync.adopt_matching("dropbox"),
           cloudsync.changed_since_push("dolphin", "dropbox")), ([], True))

    storage({"dolphin/data/GC/MemoryCardA.raw": {"size": size, "mtime": mtime + 2}})
    check("two seconds apart is a different save",
          cloudsync.sync_differences("dropbox", "dolphin")["names"],
          ["dolphin/data/GC/MemoryCardA.raw"])
    storage({"dolphin/data/GC/MemoryCardA.raw": {"size": size, "mtime": mtime + 1}})
    check("one second apart is not",
          cloudsync.sync_differences("dropbox", "dolphin")["names"], [])
finally:
    cloudsync._remote_state = real_state
    savedata._all_sources = real_sources

if __name__ == "__main__":
    summary()
