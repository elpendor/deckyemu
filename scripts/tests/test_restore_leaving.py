#!/usr/bin/env python3
"""A restore removes the games it no longer lists, and Delete all removes every
shortcut of ours, so nothing is left in Steam that cannot start.

    python scripts/tests/test_restore_leaving.py

Found on a desktop that had games of its own when a Deck's backup was restored
over it: the backup's list replaced the desktop's, the desktop's games kept
their Steam shortcuts and launchers, and "shortcuts need attention" counted
them. Delete all then removed only the games it had records for, deleted the
left-behind launchers, and left those shortcuts in Steam unable to start.
"""

import asyncio
import json
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import REPO_ROOT, TMP, check, section, summary  # noqa: E402

sys.path.insert(0, REPO_ROOT)

import appenv  # noqa: E402
import emulators as emulators_module  # noqa: E402
import fullbackup  # noqa: E402
import launchers  # noqa: E402
import main  # noqa: E402
import romshelf  # noqa: E402
import steam_shortcuts  # noqa: E402
import store  # noqa: E402

plugin = main.Plugin()
plugin.loop = asyncio.new_event_loop()
asyncio.set_event_loop(plugin.loop)


def run(coro):
    return plugin.loop.run_until_complete(coro)


def _drop(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


roms = romshelf.library_dir(create=True)
only_here_rom = _drop(os.path.join(roms, "snes", "Only Here.sfc"), "rom")
shared_rom = _drop(os.path.join(roms, "snes", "Shared.sfc"), "rom")
reused_rom = _drop(os.path.join(roms, "snes", "Reused.sfc"), "rom")
only_here_launcher = _drop(os.path.join(launchers.LAUNCHER_DIR, "only-here.sh"), "#!/bin/sh\n")
shared_launcher = _drop(os.path.join(launchers.LAUNCHER_DIR, "shared-here.sh"), "#!/bin/sh\n")
reused_launcher = _drop(os.path.join(launchers.LAUNCHER_DIR, "reused.sh"), "#!/bin/sh\n")


def _here():
    store.clear_library()
    store.remember_games({
        "101": {"app_id": 101, "title": "Only Here", "rom_path": only_here_rom,
                "launcher_path": only_here_launcher, "collection": "SNES"},
        "102": {"app_id": 102, "title": "Shared (here)", "rom_path": shared_rom,
                "launcher_path": shared_launcher},
        "103": {"app_id": 103, "title": "Reused", "rom_path": reused_rom,
                "launcher_path": reused_launcher},
    })


# The backup has the shared ROM under another id and launcher, and the reused
# game under another id with the same launcher, whose shortcut re-adding reuses.
backup = os.path.join(TMP, "leaving.zip")
with zipfile.ZipFile(backup, "w") as bundle:
    bundle.writestr(fullbackup.MANIFEST, json.dumps({"format": fullbackup.FORMAT}))
    bundle.writestr("settings/library.json", json.dumps({
        "201": {"app_id": 201, "title": "Shared", "rom_path": shared_rom,
                "launcher_path": os.path.join(launchers.LAUNCHER_DIR, "shared.sh")},
        "203": {"app_id": 203, "title": "Reused", "rom_path": reused_rom,
                "launcher_path": reused_launcher},
    }))


def restore(merge, games=None):
    # Its own capture: run inside the whole suite, an earlier file may have
    # put something else in place of the harness's emit.
    heard = []
    real_emit = appenv.emit

    async def emit(event, *args):
        heard.append((event, args))

    appenv.emit = emit
    try:
        started = run(plugin.start_full_restore(backup, False, merge, None, games))
        task = plugin._detached_tasks().get(("full_restore_done", False, "", None))
        if task is not None:
            run(task)
    finally:
        appenv.emit = real_emit
    done = [args for event, args in heard if event == "full_restore_done"]
    return started, (done[-1] if done else None)


section("what the panel is told before it asks")
_here()
asked = run(plugin.full_restore_check(backup))
check("this machine's games are counted, so a restore here merges by default",
      (asked.get("here"), asked.get("only_here")), (3, 1))
store.clear_library()
check("an empty machine has none, so the archive's settings come as they are",
      run(plugin.full_restore_check(backup)).get("here"), 0)
_here()

section("replacing everything")
_here()
started, done = restore(False)
check("it starts", started.get("ok"), True)
leaving = (done[2] or {}).get("leaving") if done else None
check("the games the backup doesn't list are handed to the panel, with their shelf",
      sorted((g["app_id"], g["collection"]) for g in leaving or []),
      [(101, "SNES"), (102, "")])
check("their launchers are deleted",
      (os.path.exists(only_here_launcher), os.path.exists(shared_launcher)), (False, False))
check("a ROM only they used is deleted, one the backup uses stays",
      (os.path.exists(only_here_rom), os.path.exists(shared_rom)), (False, True))
check("a game whose shortcut the backup's reuses keeps its launcher and ROM",
      (os.path.exists(reused_launcher), os.path.exists(reused_rom)), (True, True))
check("the list is the backup's", sorted(store.get_library()), ["201", "203"])

section("what the plugin holds in memory is read again")
# An emulator removed before the restore and brought back by it: held as gone,
# the launcher rebuild skipped its games and left them nothing to run.
plugin._emulators = []
_real_list = emulators_module.list_emulators
emulators_module.list_emulators = lambda: [{"id": "vita3k", "name": "Vita3K"}]
try:
    _here()
    restore(False)
    check("the restored emulator list is the one held",
          [one.get("id") for one in plugin._emulators], ["vita3k"])
finally:
    emulators_module.list_emulators = _real_list

section("merging")
only_here_rom = _drop(only_here_rom, "rom")
only_here_launcher = _drop(only_here_launcher, "#!/bin/sh\n")
shared_launcher = _drop(shared_launcher, "#!/bin/sh\n")
_here()
import sysenv  # noqa: E402
dlc_here = _drop(os.path.join(sysenv.user_dir("updates-dlc"), "102", "update.nsp"), "dlc")
started, done = restore(True)
leaving = (done[2] or {}).get("leaving") if done else None
check("only the duplicate of a backup game leaves", [g["app_id"] for g in leaving or []], [102])
check("the game only here stays, with its files",
      ("101" in store.get_library(), os.path.exists(only_here_rom),
       os.path.exists(only_here_launcher)), (True, True, True))
check("the duplicate's launcher goes, the ROM the backup uses stays",
      (os.path.exists(shared_launcher), os.path.exists(shared_rom)), (False, True))
check("its updates and DLC go to the backup's copy of the game, not away",
      (os.path.exists(dlc_here), os.path.exists(os.path.join(
          sysenv.user_dir("updates-dlc"), "201", "update.nsp"))), (False, True))

section("merging some games: a game swapped for the backup's copy")
shared_launcher = _drop(shared_launcher, "#!/bin/sh\n")
_here()
started, done = restore(True, ["203"])
todo = (done[2] or {}) if done else {}
check("its shortcut goes, and the backup's copy is handed over to be added",
      ([g["app_id"] for g in todo.get("leaving") or []], 201 in (todo.get("games") or [])),
      ([102], True))

section("merging some games: one left out whose ROM is already here")
store.clear_library()
store.remember_games({"101": {"app_id": 101, "title": "Only Here", "rom_path": only_here_rom,
                              "launcher_path": only_here_launcher}})
started, done = restore(True, [])
todo = (done[2] or {}) if done else {}
check("listed under the backup's ids, so handed over to be added to Steam",
      sorted(set(todo.get("games") or []) & {201, 203}), [201, 203])

section("moving a game's folders onto an id that has one")
_from = _drop(os.path.join(sysenv.user_dir("patches"), "501", "a.ips"), "a")
_drop(os.path.join(sysenv.user_dir("patches"), "502", "b.ips"), "b")
_clash = _drop(os.path.join(sysenv.user_dir("patches"), "501", "b.ips"), "mine")
check("what is missing moves in, what is there is not replaced",
      fullbackup.move_game_folders(501, 502), 1)
check("so the one already there is kept, and the other stays where it was",
      (open(os.path.join(sysenv.user_dir("patches"), "502", "b.ips")).read(),
       os.path.exists(os.path.join(sysenv.user_dir("patches"), "502", "a.ips")),
       os.path.exists(_clash)), ("b", True, True))

section("a restore that wrote no list removes nothing")
_here()
no_list = os.path.join(TMP, "no-list.zip")
with zipfile.ZipFile(no_list, "w") as bundle:
    bundle.writestr(fullbackup.MANIFEST, json.dumps({"format": fullbackup.FORMAT}))
backup = no_list
started, done = restore(False)
check("nothing is handed over", (done[2] or {}).get("leaving") if done else None, [])
check("and every game is still listed", sorted(store.get_library()), ["101", "102", "103"])

section("emulators are set up again only after a restore that wrote something")
_set_up = []
_real = (emulators_module.list_emulators, fullbackup.emulator_present, plugin._set_up_emulator)


async def _record_setup(entry, emulator):
    _set_up.append(emulator.get("id"))
    return ""


emulators_module.list_emulators = lambda: [{"id": "vita3k", "name": "Vita3K"}]
fullbackup.emulator_present = lambda entry: True
plugin._set_up_emulator = _record_setup
try:
    restore(False)
    check("not after one that wrote nothing", _set_up, [])
    backup = os.path.join(TMP, "leaving.zip")
    _here()
    restore(True)
    check("but after one that did", _set_up, ["vita3k"])
    _set_up.clear()
    _here()
    restore(True, ["201"])
    check("not for a game picked that does not start in it", _set_up, [])
    fullbackup.emulator_present = lambda entry: False
    _here()
    _, done = restore(True, ["201"])
    check("nor is it installed for that game", (done[2] or {}).get("emulators"), [])
    # 203, left out, is listed in place of this machine's 103: adding it
    # reuses 103's shortcut, which runs the same launcher.
    check("and only that game, and the one the list gained, are added back to Steam",
          (done[2] or {}).get("games"), [201, 203])
finally:
    emulators_module.list_emulators, fullbackup.emulator_present = _real[0], _real[1]
    plugin._set_up_emulator = _real[2]

section("Delete all reaches shortcuts no game claims")
store.clear_library()
store.remember_game(301, {"app_id": 301, "title": "Listed"})
store.set_settings({"setup_app_id": 999})
real_ours = steam_shortcuts.ours
steam_shortcuts.ours = lambda *a, **k: [
    {"app_id": 301, "exe": "a", "launcher_exists": True},
    {"app_id": 302, "exe": "b", "launcher_exists": False},
    {"app_id": 999, "exe": "setup", "launcher_exists": True},
]
try:
    cleared = run(plugin.clear_library())
finally:
    steam_shortcuts.ours = real_ours
check("the unclaimed shortcut is handed over, the setup shortcut is not",
      cleared.get("unclaimed"), [302])

if __name__ == "__main__":
    summary()
