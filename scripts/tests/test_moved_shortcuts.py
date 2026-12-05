#!/usr/bin/env python3
"""A game brought from another device is pointed at this one's shortcut, not
removed as a duplicate.

    python scripts/tests/test_moved_shortcuts.py

A transfer from a Deck to a PC left the PC's game list holding the Deck's
Steam ids. Steam on the PC listed the Deck's shortcuts as well, installed on
the Deck, so the restore took them for present and never re-added the games.
The library check then saw the PC's own shortcut for each game, running a
registered launcher under an id nobody knew, and called it a duplicate.
Removing those, as offered, would have left the games with nothing that plays
on the PC. The check now tells the two apart: a record whose own id has no
shortcut here takes this shortcut back instead.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import REPO_ROOT, check, section, summary  # noqa: E402

sys.path.insert(0, REPO_ROOT)

import launchers  # noqa: E402
import main  # noqa: E402
import steam_shortcuts  # noqa: E402
import store  # noqa: E402

LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)


class _Audit(main.Plugin):
    def _run(self, function, *args, **kwargs):
        future = LOOP.create_future()
        try:
            future.set_result(function(*args, **kwargs))
        except Exception as error:  # noqa: BLE001 - surfaced by the await below
            future.set_exception(error)
        return future


def _launcher(name):
    os.makedirs(launchers.LAUNCHER_DIR, exist_ok=True)
    path = os.path.join(launchers.LAUNCHER_DIR, name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("#!/bin/sh\n")
    return path


_kirby = _launcher("kirby-s-adventure-19a2916f.sh")
_mario = _launcher("super-mario-bros-eb631c48.sh")

# Kirby's record carries the Deck's id; Mario's is this machine's own.
DECK_ID, PC_ID, MARIO_ID, SECOND_ID = 2957803073, 2709205237, 3804391788, 3000000001
store.remember_game(DECK_ID, {"title": "Kirby's Adventure", "launcher_path": _kirby})
store.remember_game(MARIO_ID, {"title": "Super Mario Bros.", "launcher_path": _mario})

_real_ours = steam_shortcuts.ours


def _shortcut(app_id, title, exe):
    return {"app_id": app_id, "title": title, "exe": exe,
            "launcher": os.path.basename(exe), "launcher_exists": True}


_plugin = _Audit()
try:
    section("a record from another device")
    steam_shortcuts.ours = lambda: [
        _shortcut(PC_ID, "Kirby's Adventure", _kirby),
        _shortcut(MARIO_ID, "Super Mario Bros.", _mario),
    ]
    _report = LOOP.run_until_complete(_plugin.audit_library())
    check("this machine's shortcut is the game's, not a duplicate",
          [(i["app_id"], i["kind"], i.get("entry_id")) for i in _report["unknown_shortcuts"]],
          [(PC_ID, "moved", str(DECK_ID))])

    section("a real duplicate is still one")
    steam_shortcuts.ours = lambda: [
        _shortcut(PC_ID, "Kirby's Adventure", _kirby),
        _shortcut(DECK_ID, "Kirby's Adventure", _kirby),
        _shortcut(MARIO_ID, "Super Mario Bros.", _mario),
        _shortcut(SECOND_ID, "Super Mario Bros.", _mario),
    ]
    _report = LOOP.run_until_complete(_plugin.audit_library())
    check("with the record's own shortcut here, the others are duplicates",
          sorted((i["app_id"], i["kind"]) for i in _report["unknown_shortcuts"]),
          [(PC_ID, "duplicate"), (SECOND_ID, "duplicate")])

    section("two shortcuts here for a record from elsewhere")
    steam_shortcuts.ours = lambda: [
        _shortcut(PC_ID, "Kirby's Adventure", _kirby),
        _shortcut(SECOND_ID, "Kirby's Adventure", _kirby),
        _shortcut(MARIO_ID, "Super Mario Bros.", _mario),
    ]
    _report = LOOP.run_until_complete(_plugin.audit_library())
    check("one takes the record back, the other is a duplicate of it",
          sorted(i["kind"] for i in _report["unknown_shortcuts"]), ["duplicate", "moved"])

    section("fixing it, as the panel's check does on its own")
    steam_shortcuts.ours = lambda: [
        _shortcut(PC_ID, "Kirby's Adventure", _kirby),
        _shortcut(MARIO_ID, "Super Mario Bros.", _mario),
    ]
    _health = LOOP.run_until_complete(_plugin.shortcut_health())
    check("the panel has nothing to report", (_health["unknown"], _health["moved"]), (0, 0))
    # Only this test's games: run inside test_backend.py, the library still
    # holds the ones earlier tests added.
    check("because the record moved to this machine's id",
          sorted(key for key in store.get_library()
                 if key in {str(DECK_ID), str(PC_ID), str(MARIO_ID)}),
          sorted([str(PC_ID), str(MARIO_ID)]))
    steam_shortcuts.ours = lambda: [
        _shortcut(PC_ID, "Kirby's Adventure", _kirby),
        _shortcut(MARIO_ID, "Super Mario Bros.", _mario),
    ]
    _report = LOOP.run_until_complete(_plugin.audit_library())
    check("and the check has nothing left to say", _report["unknown_shortcuts"], [])
finally:
    steam_shortcuts.ours = _real_ours

if __name__ == "__main__":
    summary()
