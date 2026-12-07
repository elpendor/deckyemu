#!/usr/bin/env python3
"""A full backup to a drive: what it carries, what it leaves, and that a second
one only copies what changed.

    python scripts/tests/test_fullbackup.py
"""

import io
import json
import os
import shutil
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import TMP, check, section, summary  # noqa: E402

import appenv  # noqa: E402
import fullbackup  # noqa: E402
import savedata  # noqa: E402
import sysenv  # noqa: E402

_home = os.path.join(TMP, "fullhome")
_media = os.path.join(TMP, "media")
_drive = os.path.join(_media, "deck", "SDCARD")
_previous_home = os.environ.get("DECKYEMU_USER_HOME")
os.environ["DECKYEMU_USER_HOME"] = _home
os.makedirs(_drive, exist_ok=True)


def _drop(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w") as handle:
        handle.write(text)
    return path


_drop(os.path.join(_home, "deckyemu", "roms", "snes", "Made Up Quest.sfc"), "rom")
_drop(os.path.join(_home, "deckyemu", "firmware", "bios.bin"), "bios")
_drop(os.path.join(_home, "deckyemu", "emulators", "plain", "Plain.AppImage"), "app")
_save = _drop(os.path.join(_home, "plain-saves", "slot1.sav"), "save")
os.makedirs(appenv.SETTINGS_DIR, exist_ok=True)
_drop(os.path.join(appenv.SETTINGS_DIR, "library.json"),
      json.dumps({"3000000001": {"title": "Made Up Quest"}}))
_drop(os.path.join(appenv.SETTINGS_DIR, "settings.json"), "{}")
_drop(os.path.join(appenv.SETTINGS_DIR, "rclone.conf"), "token")
_drop(os.path.join(appenv.SETTINGS_DIR, "cloudstate", "plain.json"), "{}")
_grid = os.path.join(_home, ".steam", "steam", "userdata", "42", "config", "grid")
_drop(os.path.join(_grid, "3000000001p.png"), "art")
_drop(os.path.join(_grid, "3000000001_hero.png"), "art")
_drop(os.path.join(_grid, "999p.png"), "not ours")

_real_sources = savedata._all_sources
_real_media, _real_mounted = fullbackup.MEDIA, fullbackup._mounted
savedata._all_sources = lambda empty=False, anywhere=False: [{
    "id": "plain", "name": "Plain", "whole": False,
    "roots": [("saves", os.path.join(_home, "plain-saves"))]}]
fullbackup.MEDIA = _media
fullbackup._mounted = lambda path: path == _drive


def _zip_on_drive():
    """The one backup on the drive, joined from its pieces when it has them."""
    names = fullbackup.backups_on(_drive)
    assert len(names) == 1, names
    first = os.path.join(_drive, names[0])
    if not first.endswith(".001"):
        return zipfile.ZipFile(first)
    stem = first[:-4]
    pieces = sorted(n for n in os.listdir(_drive) if n.startswith(os.path.basename(stem) + "."))
    joined = b"".join(open(os.path.join(_drive, n), "rb").read() for n in pieces)
    return zipfile.ZipFile(io.BytesIO(joined))


try:
    section("the drives a backup can go to")
    check("a mounted drive is offered", [d["path"] for d in fullbackup.drives()], [_drive])

    _sys = os.path.join(TMP, "sysblock")
    _drop(os.path.join(_sys, "sda", "removable"), "1")
    _drop(os.path.join(_sys, "sda", "size"), "262146048")
    _drop(os.path.join(_sys, "nvme0n1", "removable"), "0")
    _drop(os.path.join(_sys, "nvme0n1", "size"), "100")
    # Our own mounts list: a runner whose system disk is /dev/sda1 would
    # otherwise count the fake sda as mounted.
    _mounts = os.path.join(TMP, "mounts")
    _drop(_mounts, "/dev/nvme0n1p8 /home ext4 rw 0 0\n")
    _real_sys, fullbackup.SYS_BLOCK = fullbackup.SYS_BLOCK, _sys
    _real_mounts, fullbackup.PROC_MOUNTS = fullbackup.PROC_MOUNTS, _mounts
    check("an attached drive nothing could mount is named, not hidden",
          fullbackup.unreadable(), [{"name": "sda", "size": 262146048 * 512}])
    _drop(_mounts, "/dev/sda1 /run/media/deck/card ext4 rw 0 0\n")
    check("and one with a partition mounted is not",
          fullbackup.unreadable(), [])
    fullbackup.SYS_BLOCK = _real_sys
    fullbackup.PROC_MOUNTS = _real_mounts

    section("everything, as the checklist starts")
    _result = fullbackup.backup(_drive, fullbackup.PARTS)
    check("the backup succeeds", (_result["ok"], _result["skipped"]), (True, 0))
    check("as one zip", len(fullbackup.backups_on(_drive)), 1)
    with _zip_on_drive() as _bundle:
        _names = set(_bundle.namelist())
        check("uncompressed",
              {i.compress_type for i in _bundle.infolist()}, {zipfile.ZIP_STORED})
        check("ROMs, BIOS and emulators go as they are",
              {"roms/snes/Made Up Quest.sfc", "firmware/bios.bin",
               "emulators/plain/Plain.AppImage"} <= _names, True)
        check("saves use the cloud's layout", "saves/plain/saves/slot1.sav" in _names, True)
        check("settings go, but not this Deck's cloud sync records",
              ("settings/library.json" in _names,
               any(n.startswith("settings/cloudstate") for n in _names)), (True, False))
        check("our games' artwork goes, and nobody else's",
              sorted(n for n in _names if n.startswith("art/")),
              ["art/3000000001_hero.png", "art/3000000001p.png"])
        check("sign-ins go in their own part", "signins/rclone.conf" in _names, True)
        check("and the manifest names what is in it",
              json.loads(_bundle.read(fullbackup.MANIFEST))["parts"], sorted(fullbackup.PARTS))
        check("files keep their contents",
              _bundle.read("roms/snes/Made Up Quest.sfc"), b"rom")

    section("a second backup")
    fullbackup.backup(_drive, ["settings"])
    check("replaces the first once it is complete", len(fullbackup.backups_on(_drive)), 1)

    section("a drive that cannot hold a big file gets pieces")
    _real_table, _real_piece = fullbackup._mount_table, fullbackup.PIECE
    fullbackup._mount_table = lambda: {_drive: ("/dev/sda1", "vfat")}
    fullbackup.PIECE = 700
    try:
        fullbackup.backup(_drive, fullbackup.PARTS)
    finally:
        fullbackup._mount_table, fullbackup.PIECE = _real_table, _real_piece
    _first = fullbackup.backups_on(_drive)
    check("named .zip.001 and on", (len(_first), _first[0].endswith(".zip.001")), (1, True))
    check("more than one piece",
          len([n for n in os.listdir(_drive) if n.startswith(_first[0][:-4])]) > 1, True)
    with _zip_on_drive() as _bundle:
        check("which join into the same zip", _bundle.read("firmware/bios.bin"), b"bios")

    section("no room for two: the old one goes first")
    _pieces_bytes = sum(os.path.getsize(os.path.join(_drive, n)) for n in os.listdir(_drive))
    check("a drive says how much its backups take",
          [d["backup_bytes"] for d in fullbackup.drives()], [_pieces_bytes])
    _seen_old = []
    fullbackup.backup(_drive, ["settings"],
                      lambda _t, _p: _seen_old.append(len(os.listdir(_drive))), True)
    check("the old pieces are gone before the copy starts", max(_seen_old), 1)
    check("leaving just the new one", len(os.listdir(_drive)), 1)

    section("cancelling")
    _cancelled = fullbackup.backup(_drive, fullbackup.PARTS, lambda _t, _p: fullbackup.cancel())
    _real_flush = fullbackup._FLUSH
    check("stops and says so", (_cancelled["ok"], _cancelled.get("cancelled")), (False, True))
    check("leaving the earlier backup and nothing half-written",
          (len(fullbackup.backups_on(_drive)),
           [n for n in os.listdir(_drive) if n.endswith(fullbackup._PARTIAL)]), (1, []))

    section("restoring, from one zip and from pieces")
    _rom = os.path.join(_home, "deckyemu", "roms", "snes", "Made Up Quest.sfc")
    _drop(_rom, "rom")
    os.utime(_rom, (1700000000, 1700000000))
    for _label, _pieces in (("one zip", False), ("pieces", True)):
        for _old in fullbackup.backups_on(_drive):
            for _n in os.listdir(_drive):
                if _n.startswith(_old.split(".zip")[0]):
                    os.remove(os.path.join(_drive, _n))
        _real_table, _real_piece = fullbackup._mount_table, fullbackup.PIECE
        if _pieces:
            fullbackup._mount_table = lambda: {_drive: ("/dev/sda1", "vfat")}
            fullbackup.PIECE = 300
        try:
            fullbackup.backup(_drive, fullbackup.PARTS)
        finally:
            fullbackup._mount_table, fullbackup.PIECE = _real_table, _real_piece
        _path = os.path.join(_drive, fullbackup.backups_on(_drive)[0])
        check("%s: it describes itself" % _label, fullbackup.describe(_path)["parts"],
              sorted(fullbackup.PARTS))
        os.remove(_rom)
        os.remove(_save)
        os.remove(os.path.join(appenv.SETTINGS_DIR, "library.json"))
        _back = fullbackup.restore(_path)
        check("%s: everything comes back" % _label, (_back["ok"], _back["failed"]), (True, 0))
        check("%s: with its contents" % _label,
              (open(_rom).read(), os.path.isfile(_save),
               os.path.isfile(os.path.join(appenv.SETTINGS_DIR, "library.json"))),
              ("rom", True, True))
    check("and its time", int(os.path.getmtime(_rom)), 1700000000)
    check("artwork waits for the games to be re-added",
          sorted(os.listdir(fullbackup.ART_DIR)), ["3000000001_hero.png", "3000000001p.png"])

    _hostile = os.path.join(TMP, "hostile.zip")
    with zipfile.ZipFile(_hostile, "w") as _bundle:
        _bundle.writestr(fullbackup.MANIFEST, json.dumps({"format": fullbackup.FORMAT}))
        _bundle.writestr("roms/../../escaped.txt", "x")
        _bundle.writestr("settings/../outside.json", "x")
    fullbackup.restore(_hostile)
    check("a path that climbs out is refused",
          (os.path.exists(os.path.join(_home, "escaped.txt")),
           os.path.exists(os.path.join(os.path.dirname(appenv.SETTINGS_DIR), "outside.json"))),
          (False, False))
    _plain = os.path.join(TMP, "plain.zip")
    with zipfile.ZipFile(_plain, "w") as _bundle:
        _bundle.writestr("a.txt", "x")
    check("a zip that is not a backup is refused", fullbackup.restore(_plain)["ok"], False)

    # A file where a folder must go: the one file fails, the restore goes on.
    _blocked = os.path.join(TMP, "blocked.zip")
    with zipfile.ZipFile(_blocked, "w") as _bundle:
        _bundle.writestr(fullbackup.MANIFEST, json.dumps({"format": fullbackup.FORMAT}))
        _bundle.writestr("roms/nowhere/Blocked.nes", "x")
        _bundle.writestr("roms/nes/Fine.nes", "x")
    _drop(os.path.join(_home, "deckyemu", "roms", "nowhere"), "a file, not a folder")
    _back = fullbackup.restore(_blocked)
    check("a file that can't be placed is counted, and the rest still come",
          (_back["failed"],
           os.path.isfile(os.path.join(_home, "deckyemu", "roms", "nes", "Fine.nes"))),
          (1, True))
    os.remove(os.path.join(_home, "deckyemu", "roms", "nowhere"))
    os.remove(os.path.join(_home, "deckyemu", "roms", "nes", "Fine.nes"))

    section("a restore over saves played since")
    _drop(_save, "played since")
    _older = os.path.join(TMP, "older.zip")
    with zipfile.ZipFile(_older, "w") as _bundle:
        _bundle.writestr(fullbackup.MANIFEST, json.dumps({"format": fullbackup.FORMAT}))
        _bundle.writestr("saves/plain/saves/slot1.sav", "older")
        _bundle.writestr("saves/gone/saves/slot1.sav", "nowhere")
    _back = fullbackup.restore(_older)
    check("the older save is put back", open(_save).read(), "older")
    _kept_at = os.path.join(savedata.earlier_dir(), _back["kept"])
    check("what it replaced is kept as an earlier copy",
          (bool(_back["kept"]), savedata.made_here(_kept_at)), (True, True))
    with zipfile.ZipFile(_kept_at) as _kept:
        check("holding the newer save", _kept.read("saves/plain/saves/slot1.sav"),
              b"played since")
    check("a save with no place is said, not dropped quietly",
          (_back["ok"], _back["nowhere"], "no place" in _back["error"]), (True, 1, True))
    _again = fullbackup.restore(_older)
    check("an identical save is not kept again", _again["kept"], "")

    section("a backup from another machine's home")
    _library_path = os.path.join(appenv.SETTINGS_DIR, "library.json")
    _library_before = open(_library_path).read()
    _deck_entry = {"title": "Made Up Quest", "core_id": "snes9x",
                   "rom_path": "/home/deck/deckyemu/roms/snes/Made Up Quest.sfc",
                   "launcher_path": "/home/deck/.local/share/deckyemu/data/launchers/q.sh",
                   "core_path": "/home/deckhand/cores/snes9x.so",
                   "discs": ["/home/deck/deckyemu/roms/a.cue"],
                   "sd": "/run/media/deck/SD/x.sfc"}
    _here = os.path.normpath(_home)
    for _label, _manifest in (
            ("named in the manifest", {"home": "/home/deck"}),
            ("an older backup, read from its launchers", {})):
        _from = os.path.join(TMP, "from-deck.zip")
        with zipfile.ZipFile(_from, "w") as _bundle:
            _bundle.writestr(fullbackup.MANIFEST,
                             json.dumps(dict(_manifest, format=fullbackup.FORMAT)))
            _bundle.writestr("settings/library.json", json.dumps({"3000000009": _deck_entry}))
        _real_data = appenv.DATA_DIR
        appenv.DATA_DIR = os.path.join(_home, ".local", "share", "deckyemu", "data")
        try:
            fullbackup.restore(_from)
        finally:
            appenv.DATA_DIR = _real_data
        _got = json.load(open(_library_path))["3000000009"]
        check("%s: ROM, launcher and disc paths move to this home" % _label,
              (_got["rom_path"], _got["launcher_path"], _got["discs"]),
              (_here + "/deckyemu/roms/snes/Made Up Quest.sfc",
               _here + "/.local/share/deckyemu/data/launchers/q.sh",
               [_here + "/deckyemu/roms/a.cue"]))
        check("%s: a look-alike home and a drive path are left alone" % _label,
              (_got["core_path"], _got["sd"]),
              ("/home/deckhand/cores/snes9x.so", "/run/media/deck/SD/x.sfc"))
    section("merging a backup into a machine with games of its own")
    _settings_path = os.path.join(appenv.SETTINGS_DIR, "settings.json")
    _settings_before = open(_settings_path).read()
    _rom_here = _here + "/deckyemu/roms/snes/Only Here.sfc"
    _both_rom = _here + "/deckyemu/roms/snes/Made Up Quest.sfc"
    _drop(_library_path, json.dumps({
        "100": {"title": "Only Here", "rom_path": _rom_here},
        "200": {"title": "Made Up Quest", "rom_path": _both_rom},
    }))
    _drop(_settings_path, json.dumps({"menu_combo": "here", "only_here": 1}))
    _drop(os.path.join(appenv.SETTINGS_DIR, "collections.json"), json.dumps(["Here", "Both"]))
    _merging = os.path.join(TMP, "merging.zip")
    with zipfile.ZipFile(_merging, "w") as _bundle:
        _bundle.writestr(fullbackup.MANIFEST,
                         json.dumps({"format": fullbackup.FORMAT, "home": "/home/deck"}))
        _bundle.writestr("settings/library.json", json.dumps({"3000000009": _deck_entry}))
        _bundle.writestr("settings/settings.json",
                         json.dumps({"menu_combo": "deck", "only_there": 2}))
        _bundle.writestr("settings/collections.json", json.dumps(["Both", "There"]))
    check("it counts the one game only here, not the one both have",
          fullbackup.only_here(_merging), 1)
    fullbackup.restore(_merging, merge=True)
    _lib = json.load(open(_library_path))
    check("the game only here stays, the one both have is the backup's",
          sorted(_lib), ["100", "3000000009"])
    check("this machine's settings win, and the backup's others come along",
          json.load(open(_settings_path)),
          {"menu_combo": "here", "only_here": 1, "only_there": 2})
    check("lists hold both",
          json.load(open(os.path.join(appenv.SETTINGS_DIR, "collections.json"))),
          ["Both", "There", "Here"])
    _drop(_library_path, json.dumps({"100": {"title": "Only Here", "rom_path": _rom_here}}))
    fullbackup.restore(_merging)
    check("replacing still replaces", sorted(json.load(open(_library_path))), ["3000000009"])

    section("what describes this machine stays this machine's")
    _drop(_settings_path, json.dumps({"setup_app_id": 111, "menu_combo": "here"}))
    _machine = os.path.join(TMP, "machine.zip")
    with zipfile.ZipFile(_machine, "w") as _bundle:
        _bundle.writestr(fullbackup.MANIFEST, json.dumps({"format": fullbackup.FORMAT}))
        _bundle.writestr("settings/settings.json", json.dumps(
            {"setup_app_id": 999, "transfer_token": "deck's", "menu_combo": "deck"}))
    fullbackup.restore(_machine)
    check("replacing keeps this machine's setup shortcut, and drops the Deck's link",
          json.load(open(_settings_path)), {"setup_app_id": 111, "menu_combo": "deck"})
    os.remove(os.path.join(appenv.SETTINGS_DIR, "collections.json"))
    _drop(_settings_path, _settings_before)

    check("a backup made now names its home",
          fullbackup.describe(_path).get("home"), sysenv.user_home())
    _drop(_library_path, _library_before)

    section("imported definitions travel with settings")
    _drop(os.path.join(appenv.SETTINGS_DIR, "emulators.d", "made-up.deckyemu.json"), "{}")
    check("the backup carries them",
          "settings/emulators.d/made-up.deckyemu.json" in
          {name for _, name in fullbackup.plan(["settings"])["settings"]}, True)
    os.remove(os.path.join(appenv.SETTINGS_DIR, "emulators.d", "made-up.deckyemu.json"))

    section("archiving some games takes only their emulators and saves")
    _lib_was = open(_library_path).read() if os.path.exists(_library_path) else "{}"
    _drop(_library_path, json.dumps({
        "3400000001": {"title": "Vita", "core_id": "emu:vita3k", "rom_path": "/x"},
        "3400000002": {"title": "Cube", "core_id": "emu:dolphin", "rom_path": "/y"}}))
    _emus_here = os.path.join(_home, "deckyemu", "emulators")
    _drop(os.path.join(_emus_here, "vita3k", "Vita3K.AppImage"), "app")
    _drop(os.path.join(_emus_here, "dolphin", "Dolphin.AppImage"), "app")
    _sources_were = savedata._all_sources
    savedata._all_sources = lambda empty=False, anywhere=False: [
        {"id": one, "name": one, "whole": False,
         "roots": [("saves", os.path.join(_home, "saves-" + one))]}
        for one in ("vita3k", "dolphin")]
    _drop(os.path.join(_home, "saves-vita3k", "v.sav"), "s")
    _drop(os.path.join(_home, "saves-dolphin", "d.sav"), "s")
    try:
        _some = fullbackup.plan(["emulators", "saves"], ["3400000001"])
        _every = fullbackup.plan(["emulators", "saves"])
    finally:
        savedata._all_sources = _sources_were
        shutil.rmtree(os.path.join(_emus_here, "vita3k"))
        shutil.rmtree(os.path.join(_emus_here, "dolphin"))
        _drop(_library_path, _lib_was)
    check("the picked game's emulator and saves, and no other's",
          sorted(name.split("/")[1] for files in _some.values() for _, name in files),
          ["vita3k", "vita3k"])
    check("with every game, every emulator and save",
          {"dolphin", "vita3k"} <= {name.split("/")[1] for files in _every.values()
                                    for _, name in files}, True)

    section("restoring some of it: parts, and games by their ROMs")
    # ROMs are most of a backup (22 GB, 12 of them three Switch games, on the
    # backup this was built for), so they can be picked per game. A game comes
    # back whole -- its discs and its updates with it -- or not at all.
    _roms_dir = os.path.join(_home, "deckyemu", "roms")
    _pick_lib = {
        "3100000001": {"title": "Nes Game", "platform": "NES",
                       "rom_path": "/home/deck/deckyemu/roms/nes/Nes Game.zip"},
        "3100000002": {"title": "Two Discs", "platform": "PS2",
                       "rom_path": "/home/deck/deckyemu/roms/ps2/Two Discs.m3u"},
        "3100000003": {"title": "Big Switch", "platform": "Switch",
                       "rom_path": "/home/deck/deckyemu/roms/switch/Big.nsp"},
        "3100000004": {"title": "Installed", "platform": "PS3",
                       "rom_path": "/home/deck/.config/rpcs3/dev_hdd0/game/X/EBOOT.BIN"},
    }
    _picking = os.path.join(TMP, "picking.zip")
    with zipfile.ZipFile(_picking, "w") as _bundle:
        _bundle.writestr(fullbackup.MANIFEST, json.dumps(
            {"format": fullbackup.FORMAT, "home": "/home/deck"}))
        _bundle.writestr("settings/library.json", json.dumps(_pick_lib))
        _bundle.writestr("roms/nes/Nes Game.zip", "n" * 10)
        _bundle.writestr("roms/ps2/Two Discs.m3u", "Two Discs (Disc 1).chd\nTwo Discs (Disc 2).chd\n")
        _bundle.writestr("roms/ps2/Two Discs (Disc 1).chd", "d" * 100)
        _bundle.writestr("roms/ps2/Two Discs (Disc 2).chd", "d" * 100)
        _bundle.writestr("roms/ps2/Two Discs (Disc 3).chd", "not on the sheet")
        _bundle.writestr("roms/switch/Big.nsp", "s" * 1000)
        _bundle.writestr("updates-dlc/3100000003/update.nsp", "u" * 50)
        _bundle.writestr("roms/snes/Stray.sfc", "x" * 5)
        _bundle.writestr("art/3100000001p.png", "art")
        _bundle.writestr("art/3100000002_hero.png", "art")
        _bundle.writestr("firmware/picked-bios.bin", "bios")
    _seen = fullbackup.contents(_picking)
    check("the parts it holds", [part["id"] for part in _seen["parts"]],
          ["roms", "firmware", "settings"])
    check("the games whose files it carries, an installed one left out",
          [(game["id"], game["bytes"]) for game in _seen["games"]],
          [("3100000001", 10), ("3100000002", 200 + len(
              "Two Discs (Disc 1).chd\nTwo Discs (Disc 2).chd\n")),
           ("3100000003", 1050)])
    check("and the ROM files no game owns", _seen["other_bytes"], 5 + len("not on the sheet"))

    def _restored(*names):
        return [os.path.isfile(os.path.join(_roms_dir, name)) for name in names]

    def _clear():
        for _top in ("nes", "ps2", "switch"):
            shutil.rmtree(os.path.join(_roms_dir, _top), ignore_errors=True)
        for _name in ("snes/Stray.sfc", "../firmware/picked-bios.bin"):
            if os.path.exists(os.path.join(_roms_dir, _name)):
                os.remove(os.path.join(_roms_dir, _name))
        shutil.rmtree(os.path.join(_home, "deckyemu", "updates-dlc"), ignore_errors=True)

    _library_kept = open(_library_path).read()
    _back = fullbackup.restore(_picking, games=["3100000002"])
    check("restored", _back["ok"], True)
    check("the game picked comes back with every disc its sheet names",
          _restored("ps2/Two Discs.m3u", "ps2/Two Discs (Disc 1).chd", "ps2/Two Discs (Disc 2).chd"),
          [True, True, True])
    check("the games not picked do not, nor their updates",
          _restored("nes/Nes Game.zip", "switch/Big.nsp")
          + [os.path.isdir(os.path.join(_home, "deckyemu", "updates-dlc", "3100000003"))],
          [False, False, False])
    check("ROM files no game owns still come back", _restored("snes/Stray.sfc"), [True])
    check("and the other parts", os.path.isfile(
        os.path.join(_home, "deckyemu", "firmware", "picked-bios.bin")), True)
    check("the game list has the picked game, and not one with no files anywhere",
          sorted(json.load(open(_library_path))), ["3100000002"])
    check("which is said by name", _back["missing"], ["Installed"])
    check("in words", "1 game wasn't in what came over" in _back["error"], True)
    check("only the picked game's artwork waits for Steam",
          sorted(os.listdir(fullbackup.ART_DIR)), ["3100000002_hero.png"])

    _clear()
    _drop(os.path.join(_roms_dir, "nes", "Nes Game.zip"), "mine")
    fullbackup.restore(_picking, games=["3100000002"])
    check("a game not picked whose ROM is already here stays listed",
          "3100000001" in json.load(open(_library_path)), True)
    check("and its ROM here is left as it is",
          open(os.path.join(_roms_dir, "nes", "Nes Game.zip")).read(), "mine")

    _clear()
    fullbackup.restore(_picking, games=[])
    check("with no game picked, no ROM file comes back at all",
          _restored("snes/Stray.sfc", "ps2/Two Discs.m3u"), [False, False])

    section("some games picked bring only the emulators they start in")
    # Two Genesis games sent from a Deck set up again every emulator here
    # and installed the Deck's ports besides: the whole list came with them.
    _emu_dir = os.path.join(_home, "deckyemu", "emulators")
    _emu_list = os.path.join(appenv.SETTINGS_DIR, "emulators.json")
    _emu_before = open(_emu_list).read() if os.path.exists(_emu_list) else None
    _drop(_emu_list, json.dumps([{"id": "mine"}]))
    _setup_state = os.path.join(appenv.SETTINGS_DIR, "emulator_setup.json")
    _setup_before = open(_setup_state).read() if os.path.exists(_setup_state) else None
    _drop(_setup_state, json.dumps({"mine": {"v": "here"}, "dolphin": {"v": "here"}}))
    _with_emus = os.path.join(TMP, "with-emulators.zip")
    with zipfile.ZipFile(_with_emus, "w") as _bundle:
        _bundle.writestr(fullbackup.MANIFEST, json.dumps(
            {"format": fullbackup.FORMAT, "home": "/home/deck"}))
        _bundle.writestr("settings/library.json", json.dumps({
            "3300000001": {"title": "Genesis Deck", "core_id": "genesis_plus_gx",
                           "rom_path": "/home/deck/deckyemu/roms/genesis/G.md"},
            "3300000002": {"title": "Vita", "core_id": "emu:vita3k",
                           "rom_path": "/home/deck/deckyemu/roms/psvita/V.vpk"}}))
        _bundle.writestr("settings/emulators.json", json.dumps(
            [{"id": "vita3k"}, {"id": "shipwright"}]))
        _bundle.writestr("settings/emulator_setup.json", json.dumps(
            {"dolphin": {"v": "there"}, "vita3k": {"v": "there"}}))
        _bundle.writestr("roms/genesis/G.md", "g")
        _bundle.writestr("roms/psvita/V.vpk", "v")
        _bundle.writestr("emulators/vita3k/Vita3K.AppImage", "app")
        _bundle.writestr("emulators/shipwright/soh.appimage", "app")
        _bundle.writestr("saves/retroarch/saves/G.srm", "s")
        _bundle.writestr("saves/vita3k/ux0/user/save.bin", "s")
        _bundle.writestr("saves/dolphin/GC/card.raw", "s")

    with fullbackup.open_backup(_with_emus) as _opened:
        _picked_saves = sorted(
            name for name in fullbackup._selection(
                _opened, fullbackup._manifest(_opened), None, ["3300000001"])[0]
            if name.startswith("saves/"))
    check("a game picked brings its emulator's saves, and no other's",
          _picked_saves, ["saves/retroarch/saves/G.srm"])
    with fullbackup.open_backup(_with_emus) as _opened:
        _all_saves = sorted(
            name for name in fullbackup._selection(
                _opened, fullbackup._manifest(_opened), None, None)[0]
            if name.startswith("saves/"))
    check("every game picked brings every save",
          len(_all_saves), 3)

    def _emus():
        listed = sorted(one["id"] for one in json.load(open(_emu_list)))
        return listed, sorted(name for name in ("vita3k", "shipwright")
                              if os.path.isdir(os.path.join(_emu_dir, name)))

    _only = fullbackup.restore(_with_emus, merge=True, games=["3300000001"])
    check("a RetroArch game alone brings no emulator, and keeps this list",
          (_only["emulators"], _emus()), ([], (["mine"], [])))
    _again = fullbackup.restore(_with_emus, merge=True, games=["3300000001"])
    check("a game already here as it is is said to be, not skipped in silence",
          "Genesis Deck was already on this" in _again["error"], True)
    import hardware  # noqa: E402
    _word = hardware.word
    hardware.word = lambda: "PC"
    try:
        _pc = fullbackup.restore(_with_emus, merge=True, games=["3300000001"])
    finally:
        hardware.word = _word
    check("on a PC the note says PC, and the game's own title is left alone",
          "Genesis Deck was already on this PC" in _pc["error"], True)
    check("this machine's record of its emulators' settings stays",
          json.load(open(_setup_state)), {"mine": {"v": "here"}, "dolphin": {"v": "here"}})
    fullbackup.restore(_with_emus, merge=True, games=["3300000002"])
    check("a Vita game brings Vita3K and nothing else",
          _emus(), (["mine", "vita3k"], ["vita3k"]))
    # The other machine's record is of its own config, which never comes:
    # Vita3K is set up here as a fresh install would be.
    check("and no record of Vita3K's settings comes with it",
          json.load(open(_setup_state)), {"mine": {"v": "here"}, "dolphin": {"v": "here"}})
    check("every game brings every emulator",
          fullbackup.restore(_with_emus, merge=True)["emulators"], None)
    check("all of the list then", _emus()[0], ["mine", "shipwright", "vita3k"])
    for _name in ("vita3k", "shipwright"):
        shutil.rmtree(os.path.join(_emu_dir, _name), ignore_errors=True)
    if _emu_before is None:
        os.remove(_emu_list)
    else:
        _drop(_emu_list, _emu_before)
    if _setup_before is None:
        os.remove(_setup_state)
    else:
        _drop(_setup_state, _setup_before)
    _drop(_library_path, _library_kept)

    _clear()
    _drop(_library_path, json.dumps({"3100000003": _pick_lib["3100000003"]}))
    check("a game here the restore leaves out counts as only here",
          (fullbackup.only_here(_picking), fullbackup.only_here(_picking, None, ["3100000002"])),
          (0, 1))
    check("and is one of those a replace removes",
          [one["app_id"] for one in fullbackup.leaving(_picking, False, None, ["3100000002"])],
          [3100000003])
    check("without the settings, the game list is not touched",
          (fullbackup.only_here(_picking, ["roms"], None),
           fullbackup.leaving(_picking, False, ["roms"], None)), (0, []))
    fullbackup.restore(_picking, parts=["firmware"])
    check("restoring one part leaves the rest alone",
          (sorted(json.load(open(_library_path))), _restored("nes/Nes Game.zip")),
          (["3100000003"], [False]))
    _clear()
    _drop(_library_path, _library_kept)

    section("games kept outside ~/deckyemu go in the backup too")
    # Found restoring a Deck onto a desktop: an installed PS3 game, two Vita
    # games, a PS4 game and a Wii U ROM in another tool's folder were listed
    # and had no files, because the backup only carried ~/deckyemu/roms.
    import ps3_games  # noqa: E402
    import vita_games  # noqa: E402

    _ps3 = os.path.join(_home, *ps3_games.GAME_ROOT.split("/"), "NPUB00001")
    _drop(os.path.join(_ps3, "USRDIR", "EBOOT.BIN"), "ps3")
    _drop(os.path.join(_home, *ps3_games.EXDATA_DIR.split("/"), "game.rap"), "rap")
    _vita = os.path.join(_home, *vita_games.GAMES_DIR.split("/"), "PCSE00001")
    _drop(os.path.join(_vita, "eboot.bin"), "vita")
    _ps4 = os.path.join(_home, "deckyemu", "games", "ps4", "CUSA00001")
    _drop(os.path.join(_ps4, "eboot.bin"), "ps4")
    _drop(os.path.join(_ps4, "sce_sys", "param.sfo"), "sfo")
    _other = os.path.join(_home, "otherlauncher", "roms", "wiiu")
    _drop(os.path.join(_other, "Big Game.wua"), "wiiu")
    _kept_library = open(_library_path).read()
    _outside = {
        "3200000001": {"title": "PS3 Game", "platform": "PS3", "system": "Sony - PlayStation 3",
                       "rom_path": os.path.join(_ps3, "USRDIR", "EBOOT.BIN")},
        "3200000002": {"title": "Vita Game", "platform": "Vita",
                       "system": "Sony - PlayStation Vita",
                       "rom_path": os.path.join(_vita, "eboot.bin")},
        "3200000003": {"title": "PS4 Game", "platform": "PS4", "system": "Sony - PlayStation 4",
                       "rom_path": os.path.join(_ps4, "eboot.bin")},
        "3200000004": {"title": "Wii U Game", "platform": "Wii U", "system": "Nintendo - Wii U",
                       "rom_path": os.path.join(_other, "Big Game.wua"),
                       "discs": [os.path.join(_other, "Big Game.wua")]},
        "3200000005": {"title": "Gone", "platform": "NES",
                       "rom_path": os.path.join(_home, "nowhere", "gone.nes")},
    }
    _drop(_library_path, json.dumps(_outside))
    _files = fullbackup.game_files()
    check("each game's files are found, wherever they are",
          sorted((key, sorted(name for _, name in found)) for key, found in _files.items()),
          [("3200000001", ["home/%s/NPUB00001/USRDIR/EBOOT.BIN" % ps3_games.GAME_ROOT]),
           ("3200000002", ["home/%s/PCSE00001/eboot.bin" % vita_games.GAMES_DIR]),
           ("3200000003", ["games/ps4/CUSA00001/eboot.bin", "games/ps4/CUSA00001/sce_sys/param.sfo"]),
           ("3200000004", ["external/3200000004/Big Game.wua"])])
    _folder_game = os.path.join(_home, "deckyemu", "roms", "ps3", "Folder Game.ps3")
    _drop(os.path.join(_folder_game, "PS3_GAME", "USRDIR", "EBOOT.BIN"), "ps3")
    _drop(os.path.join(_folder_game, "PS3_DISC.SFB"), "sfb")
    check("a game whose ROM is a folder under roms/ carries the folder",
          sorted(name for _, name in fullbackup._one_game(
              "3200000009", {"rom_path": _folder_game})),
          ["roms/ps3/Folder Game.ps3/PS3_DISC.SFB",
           "roms/ps3/Folder Game.ps3/PS3_GAME/USRDIR/EBOOT.BIN"])
    shutil.rmtree(_folder_game)
    check("the backup's checklist lists them with their sizes",
          [(game["title"], game["bytes"]) for game in fullbackup.local_games()["games"]],
          [("PS3 Game", 3), ("PS4 Game", 3 + 3), ("Vita Game", 4), ("Wii U Game", 4)])
    _out = os.path.join(TMP, "outside.zip")
    fullbackup.write(_out, ["roms", "settings"], games=["3200000001", "3200000004"])
    with zipfile.ZipFile(_out) as _bundle:
        _names = set(_bundle.namelist())
        _said = json.loads(_bundle.read(fullbackup.MANIFEST))["games"]
    check("a backup of some games carries only theirs, and the licences beside them",
          sorted(name for name in _names if name.split("/")[0] in ("home", "external", "games")),
          sorted(["home/%s/NPUB00001/USRDIR/EBOOT.BIN" % ps3_games.GAME_ROOT,
                  "home/%s/game.rap" % ps3_games.EXDATA_DIR,
                  "external/3200000004/Big Game.wua"]))
    check("and its manifest names each game's files", sorted(_said), ["3200000001", "3200000004"])
    fullbackup.write(_out, ["roms", "settings"])

    # Onto a machine that has none of them, with this home's paths as the
    # other machine's.
    for _path in (_ps3, _vita, _ps4, os.path.dirname(_other)):
        shutil.rmtree(_path, ignore_errors=True)
    os.remove(os.path.join(_home, *ps3_games.EXDATA_DIR.split("/"), "game.rap"))
    _seen = fullbackup.contents(_out)
    check("a restore offers each of them as a game",
          [game["title"] for game in _seen["games"]],
          ["PS3 Game", "PS4 Game", "Vita Game", "Wii U Game"])
    _back = fullbackup.restore(_out)
    check("installed games go back where their emulator looks, with the licence",
          [os.path.isfile(path) for path in (
              os.path.join(_ps3, "USRDIR", "EBOOT.BIN"), os.path.join(_vita, "eboot.bin"),
              os.path.join(_ps4, "sce_sys", "param.sfo"),
              os.path.join(_home, *ps3_games.EXDATA_DIR.split("/"), "game.rap"))],
          [True, True, True, True])
    _filed = os.path.join(_home, "deckyemu", "roms", "wii-u", "Big Game.wua")
    _listed = json.load(open(_library_path))
    check("a ROM from another tool's folder is filed under ~/deckyemu/roms",
          (os.path.isfile(_filed), os.path.exists(_other)), (True, False))
    check("and the list points there, discs too",
          (_listed["3200000004"]["rom_path"], _listed["3200000004"]["discs"]),
          (_filed, [_filed]))
    check("a game with no files anywhere is left off", "3200000005" in _listed, False)

    _drop(os.path.join(_other, "Big Game.wua"), "theirs")
    os.remove(_filed)
    fullbackup.restore(_out)
    check("a ROM already in its old place here is used there, not copied",
          (os.path.exists(_filed), json.load(open(_library_path))["3200000004"]["rom_path"]),
          (False, os.path.join(_other, "Big Game.wua")))
    for _path in (_ps3, _vita, _ps4, os.path.dirname(_other),
                  os.path.join(_home, "deckyemu", "roms", "wii-u")):
        shutil.rmtree(_path, ignore_errors=True)
    _drop(_library_path, _kept_library)

    section("adding to a machine keeps its newer saves")
    # Moving a Deck's games to a PC played on since: the PC's save of a game
    # both have is the later one, and an add must not put the older back.
    import struct as _struct
    import time as _time

    _here = os.path.join(TMP, "newer-save.sav")
    with open(_here, "w", encoding="utf-8") as _handle:
        _handle.write("played on here")
    _now = int(_time.time())
    os.utime(_here, (_now, _now))

    def _member(text, when):
        info = zipfile.ZipInfo("saves/x/newer-save.sav")
        info.extra = _struct.pack("<HHBl", 0x5455, 5, 1, when)
        info.file_size = len(text)
        info.CRC = __import__("zlib").crc32(text.encode())
        return info

    check("an older save coming is kept out",
          fullbackup._newer_here(_member("old save", _now - 3600), _here), True)
    check("a newer one coming goes in",
          fullbackup._newer_here(_member("newer save", _now + 3600), _here), False)
    check("the same save is not counted as newer, whatever its time",
          fullbackup._newer_here(_member("played on here", _now - 3600), _here), False)

    section("adding to a machine: its own files and games stay")
    _snes = os.path.join(_home, "deckyemu", "roms", "snes")
    _twin_here = _drop(os.path.join(_snes, "Twin Game (USA).sfc"), "mine")
    _clash = _drop(os.path.join(_snes, "Clash.sfc"), "my dump")
    _drop(_library_path, json.dumps({
        "500": {"title": "Twin Game", "system": "snes", "rom_path": _twin_here},
        "600": {"title": "Lost One", "system": "snes",
                "rom_path": os.path.join(_snes, "Lost One.sfc")},
    }))
    _adding = os.path.join(TMP, "adding.zip")
    with zipfile.ZipFile(_adding, "w") as _bundle:
        _bundle.writestr(fullbackup.MANIFEST,
                         json.dumps({"format": fullbackup.FORMAT, "home": "/home/deck"}))
        _bundle.writestr("settings/library.json", json.dumps({
            "3000000020": {"title": "Twin  game", "system": "snes",
                           "rom_path": "/home/deck/deckyemu/roms/snes/Twin Game.sfc"},
            "3000000021": {"title": "Lost One", "system": "snes",
                           "rom_path": "/home/deck/deckyemu/roms/snes/Lost One.sfc"},
        }))
        _bundle.writestr("roms/snes/Twin Game.sfc", "theirs")
        _bundle.writestr("roms/snes/Lost One.sfc", "lost")
        _bundle.writestr("roms/snes/Clash.sfc", "their dump")
    _listed = {game["title"]: game.get("missing_here")
               for game in fullbackup.contents(_adding)["games"]}
    check("the picker marks the game this machine has lost",
          _listed, {"Twin  game": False, "Lost One": True})
    check("and the game this machine already has",
          {game["title"]: game.get("here") for game in fullbackup.contents(_adding)["games"]},
          {"Twin  game": True, "Lost One": False})
    _result = fullbackup.restore(_adding, merge=True)
    _lib = json.load(open(_library_path))
    check("the game here in another file stays as this machine's, once",
          sorted(_lib), ["3000000021", "500"])
    check("and the other file is not brought", os.path.exists(os.path.join(
        _snes, "Twin Game.sfc")), False)
    check("a file here that differs is kept", open(_clash).read(), "my dump")
    check("the lost game's file comes back",
          open(os.path.join(_snes, "Lost One.sfc")).read(), "lost")
    check("the end says what was kept",
          ("Twin Game" in _result["error"] or "Twin  game" in _result["error"],
           "differed" in _result["error"]), (True, True))

    section("a file already here is not copied again")
    with zipfile.ZipFile(_adding) as _bundle:
        _info = _bundle.getinfo("roms/snes/Lost One.sfc")
    _when = fullbackup._mtime(_info)
    _lost = os.path.join(_snes, "Lost One.sfc")
    os.utime(_lost, (_when, _when))
    check("the same size and time is the same file",
          fullbackup._same_file(_info, _lost), True)
    _drop(_lost, "LOST")
    os.utime(_lost, (_when + 60, _when + 60))
    check("another time is not", fullbackup._same_file(_info, _lost), False)

    section("leftovers of removed games")
    _drop(_library_path, json.dumps({"500": {"title": "Twin Game"}}))
    _icon = _drop(os.path.join(_home, "deckyemu", "icons", "77.png"), "icon")
    _dlc = _drop(os.path.join(_home, "deckyemu", "updates-dlc", "77", "Old Game v2.nsp"), "dlc")
    _mine = _drop(os.path.join(_home, "deckyemu", "icons", "500.png"), "icon")
    _found = fullbackup.leftovers()
    check("found by an app id no game has",
          sorted((item["kind"], item["name"]) for item in _found),
          [("icons", ""), ("updates-dlc", "Old Game v2.nsp")])
    _plan = {name for files in fullbackup.plan(["roms", "settings"]).values()
             for _, name in files}
    check("and left out of a backup",
          ("icons/77.png" in _plan, "updates-dlc/77/Old Game v2.nsp" in _plan,
           "icons/500.png" in _plan), (False, False, True))
    _drop(_library_path, "not json")
    check("an unreadable game list makes nothing a leftover", fullbackup.leftovers(), [])
    _drop(_library_path, json.dumps({"500": {"title": "Twin Game"}}))
    check("deleting takes only what is still left over",
          fullbackup.delete_leftovers([item["path"] for item in _found] + [_mine])[0], 2)
    check("the game's own icon stays",
          (os.path.exists(_icon), os.path.exists(os.path.dirname(_dlc)), os.path.exists(_mine)),
          (False, False, True))
    _drop(_library_path, _library_before)

    section("firmware an emulator unpacked itself is installed after a restore")
    _drop(_library_path, json.dumps({
        "700": {"title": "Vita Game", "core_id": "emu:vita3k", "rom_path": "/x/eboot.bin"},
        "701": {"title": "NES Game", "core_id": "fceumm", "rom_path": "/x/a.nes"},
    }))
    import emulators as _emulators
    _real_list = _emulators.list_emulators
    _emulators.list_emulators = lambda: [{"id": "vita3k"}, {"id": "pcsx2"}]
    _need = fullbackup.firmware_to_install()
    check("the Vita game's emulator is missing its firmware and fonts",
          [(item["id"], item["requirement"], item["fetch"]) for item in _need],
          [("vita3k", "PS Vita firmware", True), ("vita3k", "PS Vita font package", True)])
    _drop(os.path.join(_home, ".local", "share", "Vita3K", "Vita3K", "os0",
                       "psp2bootconfig.skprx"), "fw")
    check("installed firmware is not asked for again",
          [item["requirement"] for item in fullbackup.firmware_to_install()],
          ["PS Vita font package"])

    section("installed BIOS files and keys travel, and go back in")
    import emu_firmware as _fw
    import emulator_catalog as _catalog
    _ps2 = next(r for r in _catalog.find("pcsx2")["firmware"] if r["name"] == "PS2 BIOS")
    _bios = _drop(os.path.join(_fw._destination(_ps2), "SCPH39004.bin"), "b" * 64)
    _carried = dict((member, path) for path, member in fullbackup._installed_firmware())
    check("a BIOS installed into PCSX2 is in the backup's firmware",
          _carried.get("firmware/SCPH39004.bin"), _bios)
    os.remove(_bios)
    _drop(os.path.join(_home, "deckyemu", "firmware", "SCPH39004.bin"), "b" * 64)
    check("restored into the firmware folder, it is installed at the end",
          [(i["id"], i["requirement"], i["waiting"]) for i in fullbackup.firmware_to_install()
           if i["id"] == "pcsx2"], [("pcsx2", "PS2 BIOS", True)])
    os.remove(os.path.join(_home, "deckyemu", "firmware", "SCPH39004.bin"))
    _emulators.list_emulators = _real_list
    _drop(_library_path, _library_before)

    section("a drive that fails mid-write")
    _before = fullbackup.backups_on(_drive)
    _real_write = fullbackup._Pieces._write

    def _broken(self, view):
        raise OSError(5, "Input/output error")

    fullbackup._Pieces._write = _broken
    try:
        _failed = fullbackup.backup(_drive, ["roms"])
    finally:
        fullbackup._Pieces._write = _real_write
    check("fails the backup rather than skipping files", _failed["ok"], False)
    check("and keeps the one already there", fullbackup.backups_on(_drive), _before)

    section("a game added back to Steam under a new id")
    import store  # noqa: E402
    _drop(os.path.join(appenv.SETTINGS_DIR, "library.json"), json.dumps({"3000000001": {
        "app_id": 3000000001, "title": "Made Up Quest", "core_id": "mgba_libretro",
        "core_path": "/nowhere/mgba_libretro.so", "collection": "Handhelds",
        "launcher_path": "/launchers/made-up-quest.sh"}}))
    _drop(os.path.join(_home, "deckyemu", "icons", "3000000001.png"), "icon")
    _drop(os.path.join(_home, "deckyemu", "patches", "3000000001", "fix.ips"), "patch")
    _drop(os.path.join(fullbackup.ART_DIR, "3000000001p.png"), "art")
    _drop(os.path.join(fullbackup.ART_DIR, "3000000001_hero.png"), "art")
    _plan = {name for files in fullbackup.plan(["roms", "settings"]).values() for _, name in files}
    check("the backup carries game icons and patches",
          {"icons/3000000001.png", "patches/3000000001/fix.ips"} <= _plan, True)
    _games = fullbackup.games_to_readd()
    check("each game comes with what Steam needs",
          [(g["app_id"], g["exe"], g["start_dir"], g["collection"]) for g in _games],
          [(3000000001, "/launchers/made-up-quest.sh", "/launchers", "Handhelds")])
    check("and the missing libretro core is named", fullbackup.cores_to_install(), ["mgba_libretro"])
    check("the restored artwork fills Steam's slots",
          sorted(fullbackup.restored_art(3000000001)), ["capsule", "hero"])
    check("moving to the new id works", fullbackup.rekey_game(3000000001, 4000000002), (True, ""))
    check("the record moves, with its id",
          (list(store.get_library()), store.get_library()["4000000002"]["app_id"]),
          (["4000000002"], 4000000002))
    check("and so do its icon, patches and artwork",
          (os.path.isfile(os.path.join(_home, "deckyemu", "icons", "4000000002.png")),
           os.path.isdir(os.path.join(_home, "deckyemu", "patches", "4000000002")),
           sorted(fullbackup.restored_art(4000000002))),
          (True, True, ["capsule", "hero"]))
    check("an unknown id is refused", fullbackup.rekey_game(1, 2)[0], False)

    section("what is left out, and what is refused")
    _other = os.path.join(_media, "deck", "OTHER")
    os.makedirs(_other, exist_ok=True)
    fullbackup._mounted = lambda path: path in (_drive, _other)
    fullbackup.backup(_other, ["settings"])
    with zipfile.ZipFile(os.path.join(_other, fullbackup.backups_on(_other)[0])) as _bundle:
        check("an unticked part is not included",
              any(n.startswith("signins/") for n in _bundle.namelist()), False)
    check("a drive that is not connected is refused",
          fullbackup.backup(os.path.join(TMP, "nowhere"), ["settings"])["ok"], False)
    _real_usage = fullbackup.shutil.disk_usage
    fullbackup.shutil.disk_usage = lambda _p: fullbackup.shutil._ntuple_diskusage(1, 1, 1)
    try:
        _full = fullbackup.backup(_other, ["roms", "emulators"])
    finally:
        fullbackup.shutil.disk_usage = _real_usage
    check("a drive without room says so before writing",
          (_full["ok"], "Not enough room" in _full["error"]), (False, True))

    section("to a phone or PC: made while it downloads")
    import fileserver
    import urllib.request

    os.makedirs(os.path.join(TMP, "net-inbox"), exist_ok=True)
    _served = fileserver.start(os.path.join(TMP, "net-inbox"), uploads=False)
    if _served.get("error"):
        print("SKIP file server (%s)" % _served["error"])
    else:
        try:
            _outcome = []

            def _producer(send):
                result = fullbackup.stream(send, fullbackup.PARTS)
                _outcome.append(result)
                return result["ok"]

            fileserver.offer_download(
                name="DeckyEmu-backup-x.zip", size=1, producer=_producer,
                emulators=["ROMs"], heading="DeckyEmu archive")
            _url = "http://127.0.0.1:%d/%s/" % (_served["port"], fileserver.current_token())
            with urllib.request.urlopen(_url, timeout=5) as _page:
                check("the page names it", b"<h1>DeckyEmu archive</h1>" in _page.read(), True)
            with urllib.request.urlopen(_url + "download", timeout=30) as _response:
                _got = _response.read()
                _chunked = _response.headers.get("Transfer-Encoding")
            check("sent in chunks, so a cut-off download shows as failed", _chunked, "chunked")
            with zipfile.ZipFile(io.BytesIO(_got)) as _bundle:
                check("a whole, readable zip", _bundle.testzip(), None)
                check("holding the backup", _bundle.read("roms/snes/Made Up Quest.sfc"), b"rom")
            check("and the backup says it finished", _outcome[-1]["ok"], True)

            def _broken(_data):
                raise OSError("connection reset")

            check("a download cut off is reported, not finished",
                  fullbackup.stream(_broken, ["roms"])["ok"], False)
        finally:
            fileserver.offer_download("")
            fileserver.stop()

    section("a backup sent to this Deck")
    _sent = os.path.join(fullbackup.arrivals(), "DeckyEmu-backup-sent.zip")
    with open(_sent, "wb") as _handle:
        fullbackup.stream(_handle.write, ["settings"])
    with open(os.path.join(fullbackup.arrivals(), "deckyemu-saves-1.zip"), "wb") as _handle:
        _handle.write(b"not ours")
    check("is offered to restore, and nothing else there is",
          [one["name"] for one in fullbackup.on_deck()], ["DeckyEmu-backup-sent.zip"])
finally:
    savedata._all_sources = _real_sources
    fullbackup.MEDIA, fullbackup._mounted = _real_media, _real_mounted
    if _previous_home is None:
        os.environ.pop("DECKYEMU_USER_HOME", None)
    else:
        os.environ["DECKYEMU_USER_HOME"] = _previous_home

section("ejecting only says so when the drive is unmounted")
_real_table, _real_run = fullbackup._mount_table, fullbackup.subprocess.run
_ran = []
try:
    fullbackup.subprocess.run = lambda args, **_: (
        _ran.append(args) or type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    fullbackup._mount_table = lambda: {"/m/card": ("/dev/mmcblk0p1", "ext4"),
                                       "/m/stick": ("/dev/sda1", "vfat")}
    check("an SD card is left mounted, and not called safe to pull",
          (fullbackup.eject("/m/card"), _ran), ((False, ""), []))
    check("a USB drive is unmounted, even one mounted elsewhere",
          (fullbackup.eject("/m/stick"), _ran[-1][3] if _ran else None), ((True, ""), "/dev/sda1"))
finally:
    fullbackup._mount_table, fullbackup.subprocess.run = _real_table, _real_run

section("finding a drive to mount, nested or flat")
_real_run = fullbackup.subprocess.run
_flat = [{"path": "/dev/sda", "fstype": None, "mountpoint": None, "rm": True, "tran": "usb",
          "type": "disk"},
         {"path": "/dev/sda1", "fstype": "vfat", "mountpoint": None, "rm": True, "tran": None,
          "type": "part"},
         {"path": "/dev/nvme0n1p1", "fstype": "vfat", "mountpoint": None, "rm": False,
          "tran": "nvme", "type": "part"}]
_nested = [dict(_flat[0], children=[dict(_flat[1], rm=False)]), _flat[2]]
try:
    for _label, _listing in (("flat", _flat), ("nested", _nested)):
        _ran = []

        def _fake(args, _listing=_listing, **_):
            _ran.append(args)
            out = json.dumps({"blockdevices": _listing}) if args[0] == "lsblk" else "Mounted"
            return type("R", (), {"returncode": 1, "stdout": out, "stderr": ""})()

        fullbackup.subprocess.run = _fake
        fullbackup.mount_removable()
        check("a %s listing mounts the USB partition only" % _label,
              [args[3] for args in _ran if args[0] == "udisksctl"], ["/dev/sda1"])
finally:
    fullbackup.subprocess.run = _real_run

section("a ROM straight in the home folder is filed alone")
_lib = os.path.join(TMP, "external-library.json")
_home_dir = "/home/someone"
with open(_lib, "w", encoding="utf-8") as _handle:
    json.dump({"7": {"rom_path": _home_dir + "/game.iso",
                     "discs": [_home_dir + "/game-2.iso"],
                     "launcher_path": _home_dir + "/.local/share/deckyemu/launchers/g.sh",
                     "icon": _home_dir + "/.cache/icon.png"}}, _handle)
fullbackup._file_external(_lib, {"7": "/r/ps2"})
with open(_lib, encoding="utf-8") as _handle:
    _filed = json.load(_handle)["7"]
check("its ROM and discs move to the system folder",
      (_filed["rom_path"], _filed["discs"]), ("/r/ps2/game.iso", ["/r/ps2/game-2.iso"]))
check("its launcher and hidden files under home stay where they are",
      (_filed["launcher_path"], _filed["icon"]),
      (_home_dir + "/.local/share/deckyemu/launchers/g.sh", _home_dir + "/.cache/icon.png"))


if __name__ == "__main__":
    summary()
