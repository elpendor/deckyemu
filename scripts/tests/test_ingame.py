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
      _body.index("mkfifo") < _body.index("exec /usr/bin/retroarch"), True)
check("and is its stdin", _body.rstrip().endswith("<&3"), True)
check("a game that cannot have one still starts, reading nothing", "else exec 3</dev/null" in _body, True)
_own = ingame.game_config_path(appenv.DATA_DIR, _path)
check("the game's own config exists, appended after the global one",
      (os.path.exists(_own), _own in _body.split("--appendconfig=")[1].split(" ")[0].split("|")[-1]), (True, True))
launchers.remove_launcher(_path)
check("and goes when the game does", os.path.exists(_own), False)

summary()
