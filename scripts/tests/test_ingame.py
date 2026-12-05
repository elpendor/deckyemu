#!/usr/bin/env python3
"""The in-game page: where states are, which slot a save ends up in, and speeds.

    python scripts/tests/test_ingame.py

The ways this goes wrong are quiet ones. A states folder worked out wrongly
shows empty slots and reports saves that worked as failed. A slot step
RetroArch drops puts a save in the wrong slot, overwriting somebody's other
save, which is why a save is settled afterwards rather than trusted.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import TMP, check, section, summary  # noqa: E402  -- points appenv at scratch

import appenv  # noqa: E402
import ingame  # noqa: E402
import launchers  # noqa: E402


def _config(name, **values):
    folder = os.path.join(TMP, "ra-" + name)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "retroarch.cfg"), "w", encoding="utf-8") as handle:
        handle.writelines('%s = "%s"\n' % pair for pair in values.items())
    return folder


ROM = "/roms/gba/Made Up Quest (USA).zip"

section("where RetroArch keeps a game's states")
plain = _config("plain")
check("by default, a folder per core under the config's states",
      ingame.states_folder(plain, ROM, "Beetle GBA"), os.path.join(plain, "states", "Beetle GBA"))
moved = _config("moved", savestate_directory="/data/states", sort_savestates_enable="false")
check("a moved folder, unsorted", ingame.states_folder(moved, ROM, "Beetle GBA"), "/data/states")
both = _config("both", savestate_directory="/data/states", sort_savestates_by_content_enable="true")
check("sorted by content folder, then by core",
      ingame.states_folder(both, ROM, "Beetle GBA"), os.path.join("/data/states", "gba", "Beetle GBA"))
beside = _config("beside", savestates_in_content_dir="true")
check("kept beside the content", ingame.states_folder(beside, ROM, "Beetle GBA"), "/roms/gba")
check("named after the content without its extension", ingame.content_stem(ROM), "Made Up Quest (USA)")
check("slot 0 has no number, the others do, and -1 is auto",
      [os.path.basename(ingame.slot_path("/s", "g", n)) for n in (0, 3, -1)],
      ["g.state", "g.state3", "g.state.auto"])

section("saving into a slot from whatever slot is current")
check("all the way down, then n + 1 up, then save",
      ingame.save_steps(2), ["STATE_SLOT_MINUS"] * ingame.FLOOR_STEPS + ["STATE_SLOT_PLUS"] * 3 + ["SAVE_STATE"])
check("from a known slot, only the steps between",
      (ingame.save_steps(9, 0), ingame.save_steps(1, 9), ingame.save_steps(2, 2)),
      (["STATE_SLOT_PLUS"] * 9 + ["SAVE_STATE"], ["STATE_SLOT_MINUS"] * 8 + ["SAVE_STATE"], ["SAVE_STATE"]))
check("a load turns the slot without saving",
      (ingame.select_steps(0, 2), ingame.select_steps(1)),
      (["STATE_SLOT_MINUS"] * 2, ["STATE_SLOT_MINUS"] * ingame.FLOOR_STEPS + ["STATE_SLOT_PLUS"] * 2))
check("a state file's name says its slot",
      [ingame.slot_of(ingame.slot_path("/s", "g.x", n)) for n in (0, 3, 9, -1)], [0, 3, 9, -1])

folder = os.path.join(TMP, "states-settle")
os.makedirs(folder, exist_ok=True)


def _write(slot, data, png=None):
    path = ingame.slot_path(folder, "game", slot)
    with open(path, "wb") as handle:
        handle.write(data)
    if png is not None:
        with open(path + ".png", "wb") as handle:
            handle.write(png)
    return path


def _read(slot, png=False):
    path = ingame.slot_path(folder, "game", slot) + (".png" if png else "")
    with open(path, "rb") as handle:
        return handle.read()


_write(1, b"slot one", b"shot one")
_write(2, b"slot two", b"shot two")
aside = ingame.copy_aside(folder, "game")
started = os.path.getmtime(ingame.slot_path(folder, "game", 1)) + 5
# RetroArch was meant to save into 2 but lost a step and saved into 1.
os.utime(_write(1, b"new save", b"new shot"), (started, started))
written = ingame.settle_save(folder, "game", 2, aside, started)
check("the save RetroArch put in the wrong slot is found", os.path.basename(written), "game.state1")
check("and moved to the slot that was chosen", (_read(2), _read(2, png=True)), (b"new save", b"new shot"))
check("while the slot it landed in gets its own back", (_read(1), _read(1, png=True)), (b"slot one", b"shot one"))

started += 10
os.utime(_write(3, b"third"), (started, started))
ingame.settle_save(folder, "game", 3, ingame.copy_aside(folder, "game"), started)
check("a save that went where it was meant to is left alone", _read(3), b"third")
check("and a save that never arrived is reported as nothing written",
      ingame.settle_save(folder, "game", 3, {}, started + 100), "")

section("deleting a slot")
_slot_one = ingame.slot_path(folder, "game", 1)
check("moves it and its picture aside", (ingame.delete_slot(folder, "game", 1), os.path.exists(_slot_one),
      os.path.exists(_slot_one + ".png")), (True, False, False))
check("where the page does not take it for a slot", _slot_one in ingame.states_of(folder, "game"), False)
check("and it comes back as it was",
      (ingame.restore_slot(folder, "game", 1), _read(1), _read(1, png=True)), (True, b"slot one", b"shot one"))
ingame.delete_slot(folder, "game", 1)
_write(1, b"saved since")
check("but never over a save made since", (ingame.restore_slot(folder, "game", 1), _read(1)), (False, b"saved since"))
check("an empty slot has nothing to delete", ingame.delete_slot(folder, "game", 0), False)
ingame.delete_slot(folder, "game", 1)
ingame.restore_slot(folder, "game", 1)
check("a deleted save without a picture does not get an older one back",
      os.path.exists(_slot_one + ".png"), False)

section("fast forward speed for one game")
game_config = os.path.join(TMP, "games", "made-up.cfg")
ingame.set_game_speed(game_config, "6")
check("a chosen speed is written as RetroArch's ratio", ingame.last_ratio(game_config), "6.000000")
check("and read back as the setting's key", ingame.speed_of(ingame.last_ratio(game_config)), "6")
with open(game_config, "a", encoding="utf-8") as handle:
    handle.write('some_other_key = "kept"\n')
ingame.set_game_speed(game_config, "default")
check("default removes it, and keeps what else is there",
      open(game_config, encoding="utf-8").read(), 'some_other_key = "kept"\n')

section("RetroAchievements hardcore turns save states off")
signed_in = {"cheevos_enable": True, "cheevos_username": "someone", "cheevos_token": "t"}
check("DeckyEmu's setting decides when it is writing achievements",
      (ingame.hardcore(dict(signed_in, cheevos_hardcore=True), plain),
       ingame.hardcore(dict(signed_in, cheevos_hardcore=False), plain)), (True, False))
hard = _config("hard", cheevos_enable="true")
check("otherwise RetroArch's own config, whose default is hardcore",
      (ingame.hardcore({}, hard), ingame.hardcore({}, plain)), (True, False))

section("a RetroArch launcher hands RetroArch a command pipe")
_path = launchers.write_launcher(
    {"kind": "native", "exe": "/usr/bin/retroarch", "config_dir": plain},
    "Made Up Quest", "/cores/mgba_libretro.so", ROM, hide_osd="keep",
)
_body = open(_path, encoding="utf-8").read()
check("the pipe is made before RetroArch starts",
      _body.index("mkfifo") < _body.index("_dke_t0="), True)
check("and is its stdin",
      _body.split("_dke_t0=$(date +%s)\n")[1].split("\n")[0].endswith("<&3"), True)
check("a game that cannot have one still starts, reading nothing", "else exec 3</dev/null" in _body, True)
_own = ingame.game_config_path(appenv.DATA_DIR, _path)
check("the game's own config exists, appended after the global one",
      (os.path.exists(_own), _own in _body.split("--appendconfig=")[1].split(" ")[0].split("|")[-1]), (True, True))
launchers.remove_launcher(_path)
check("and goes when the game does", os.path.exists(_own), False)

section("the states folder, as RetroArch logs it")
_log = os.path.join(TMP, "states.log")
with open(_log, "w", encoding="utf-8") as handle:
    handle.write('[INFO] [Override] Redirecting save state to "/s/Core Runtime Name/Made Up (USA).state".\n')
check("is the folder the core named at run time, not its info file",
      ingame.state_from_log(_log), ("/s/Core Runtime Name", "Made Up (USA)"))
check("and is nothing without a log", ingame.state_from_log(os.path.join(TMP, "no-such.log")), None)

section("achievements, as RetroArch logs them")
_log = os.path.join(TMP, "cheevos.log")
with open(_log, "w", encoding="utf-8") as handle:
    handle.write("\n".join([
        "[INFO] [RCHEEVOS] someone logged in successfully",
        '[INFO] [RCHEEVOS] Identified game: 4242 "Made Up Quest" (0123abcd)',
        "[INFO] [RCHEEVOS] Game 4242 loaded, hardcore disabled",
        "[INFO] [RCHEEVOS] You have 3 of 40 achievements unlocked",
        "[INFO] [RCHEEVOS] Awarding achievement 77: First Steps",
        "[INFO] [RCHEEVOS] Unlocked unofficial achievement 78: Not Counted",
    ]) + "\n")
_found = ingame.cheevos_from_log(_log)
check("the game RetroArch identified", _found["game_id"], 4242)
check("the account, the mode and the count at the start",
      (_found["user"], _found["hardcore"], _found["earned"], _found["total"]), ("someone", False, 3, 40))
check("and what was unlocked this run, unofficial ones left out", _found["session"], [(77, "First Steps")])
check("a launch that has not reached RetroArch has no command pipe to write to",
      ingame.started(424242), False)
check("a run where nothing was identified says so",
      ingame.cheevos_from_log(os.path.join(TMP, "no-such.log"))["game_id"], 0)
check("a game is ready once its set has loaded", _found["loaded"], True)
_fetching = os.path.join(TMP, "fetching.log")
with open(_fetching, "w", encoding="utf-8") as handle:
    handle.write('[INFO] [RCHEEVOS] Identified game: 4242 "Made Up Quest" (0123abcd)\n')
check("and not while its set is still being fetched, so 0 of 0 is never shown early",
      ingame.cheevos_from_log(_fetching)["loaded"], False)

section("unlocks as they happen")
_live = os.path.join(TMP, "live.log")
with open(_live, "w", encoding="utf-8") as handle:
    handle.write("[INFO] [RCHEEVOS] Awarding achievement 1: Last Launch\n")
_cursor, _found = ingame.new_unlocks(_live)
check("what was logged before the first look is not news", _found, [])
with open(_live, "a", encoding="utf-8") as handle:
    handle.write("[INFO] [RCHEEVOS] Awarding achievement 2: Fresh\n[INFO] [RCHEEVOS] Awarding achievement 3: Half")
_cursor, _found = ingame.new_unlocks(_live, _cursor)
check("a new unlock is, and a line still being written waits", _found, [(2, "Fresh")])
with open(_live, "a", encoding="utf-8") as handle:
    handle.write(" Done\n")
_cursor, _found = ingame.new_unlocks(_live, _cursor)
check("until it is whole", (_found, ingame.new_unlocks(_live, _cursor)[1]), ([(3, "Half Done")], []))
os.remove(_live)
with open(_live, "w", encoding="utf-8") as handle:
    handle.write("[INFO] [RCHEEVOS] Awarding achievement 4: Next Launch\n")
check("a new launch's log is read from its start", ingame.new_unlocks(_live, _cursor)[1], [(4, "Next Launch")])

section("achievements, as RetroAchievements lists them")
import cheevos  # noqa: E402

check("a key that is not one is refused before any request",
      cheevos.check_web_key("someone", "too-short")[0], False)
_answer = {
    "Title": "Made Up Quest", "NumDistinctPlayers": 200,
    "Achievements": {
        "1": {"ID": 1, "Title": "Later", "Points": 5, "BadgeName": "111", "DisplayOrder": 2, "NumAwarded": 20},
        "2": {"ID": 2, "Title": "Earned", "Points": 10, "BadgeName": "222", "DisplayOrder": 3, "NumAwarded": 150,
              "DateEarned": "2026-11-20 10:00:00"},
        "3": {"ID": 3, "Title": "First", "Points": 1, "BadgeName": "333", "DisplayOrder": 1, "NumAwarded": 199},
    },
}
_real_get = cheevos.net.get_json
cheevos.net.get_json = lambda url, headers=None, failure=None: _answer
try:
    _progress = cheevos.game_progress("someone", "k" * 32, 4242)
finally:
    cheevos.net.get_json = _real_get
check("earned first, then RetroAchievements' own order",
      [a["title"] for a in _progress["achievements"]], ["Earned", "First", "Later"])
check("an earned badge in colour, a locked one greyed",
      [a["badge"].rsplit("/", 1)[1] for a in _progress["achievements"]], ["222.png", "333_lock.png", "111_lock.png"])
check("rarity is the share of players who have it", _progress["achievements"][0]["rarity"], 75.0)
check("and the points the set is worth", _progress["points_total"], 16)

summary()
