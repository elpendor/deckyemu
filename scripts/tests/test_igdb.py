"""Picking the IGDB game for a ROM, and what the Game Info tab gets from it.

    python scripts/tests/test_igdb.py

Made-up titles throughout.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402  -- points appenv at scratch

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "py_modules"))

import igdb  # noqa: E402
import plugin_gameinfo  # noqa: E402


def game(gid, name, *platforms, **rest):
    return dict(id=gid, name=name, platforms=[{"name": p} for p in platforms], **rest)


section("matching")
found = [
    game(1, "Blob Quest", "PlayStation 2"),
    game(2, "Blob Quest", "PlayStation"),
    game(3, "Blob Quest 2", "PlayStation"),
]
check("the one on the game's own system wins a tie",
      igdb.best_match(found, "Blob Quest (USA)", "Sony - PlayStation")["id"], 2)
check("PlayStation 2 is not PlayStation",
      igdb.best_match(found[:1] + found[2:], "Blob Quest", "Sony - PlayStation")["id"], 1)
check("a maker's prefix and a slash are read through",
      igdb.best_match([game(4, "Pixel Racer", "Sega Mega Drive/Genesis")],
                      "Pixel Racer", "Sega - Mega Drive - Genesis")["id"], 4)
found = [
    game(20, "Blob Quest+", "Super Nintendo Entertainment System", game_type=5),
    game(21, "Blob Quest", "PC (Microsoft Windows)", game_type=9, total_rating_count=26),
    game(22, "Blob Quest", "Super Nintendo Entertainment System", game_type=0, total_rating_count=900),
    game(23, "Blob Quest", "Super Nintendo Entertainment System", game_type=11),
]
check("a hack whose name normalizes the same loses to the game",
      igdb.best_match(found, "Blob Quest", "Nintendo - Super Nintendo Entertainment System")["id"], 22)
check("but is still found when it is all there is",
      igdb.best_match(found[:1], "Blob Quest+", "Nintendo - Super Nintendo Entertainment System")["id"], 20)
check("nothing close enough is no match",
      igdb.best_match([game(5, "Entirely Other Thing", "Wii")], "Blob Quest", "Nintendo - Wii"), None)
check("quotes can't break out of the search",
      igdb.search_body('Say "Hi" (Europe)').startswith('search "Say  Hi";'), True)

section("details")
info = igdb.details(game(
    9, "Blob Quest", "PlayStation", summary=" A blob. ", first_release_date=946684800,
    game_modes=[1, 3, 5],
    involved_companies=[
        {"developer": True, "publisher": False, "company": {"name": "Blobworks"}},
        {"developer": True, "publisher": True, "company": {"name": "Big Pub"}},
        {"developer": False, "publisher": True, "company": {"name": "Big Pub"}},
    ],
    franchises=[{"name": "Blob"}]))
check("developers and publishers, each once",
      (info["developers"], info["publishers"]), (["Blobworks", "Big Pub"], ["Big Pub"]))
check("modes become Steam's features, with controller support",
      info["categories"], [2, 9, igdb.CONTROLLER_CATEGORY])
check("the rest as given", (info["summary"], info["release"], info["franchises"]),
      ("A blob.", 946684800, ["Blob"]))

section("which artwork slots Steam has")
import tempfile  # noqa: E402
home = tempfile.mkdtemp()
os.environ["DECKYEMU_USER_HOME"] = home
grid = os.path.join(home, ".steam", "steam", "userdata", "42", "config", "grid")
os.makedirs(grid)
for name in ("100p.png", "100.jpg", "100_hero.png", "200_logo.png", "200_icon.png", "notes.txt"):
    open(os.path.join(grid, name), "w").close()
have = plugin_gameinfo._grid_slots()
check("every slot by its file name", sorted(have["100"]), ["capsule", "header", "hero"])
check("and nothing taken for one it isn't", (sorted(have["200"]), len(have)), (["logo"], 2))
check("a kept lookup counts only for its own title and rule",
      [plugin_gameinfo._fresh(k, "Blob Quest") for k in (
          {"title": "Blob Quest", "version": igdb.MATCH_VERSION},
          {"title": "Blob Quest", "version": igdb.MATCH_VERSION - 1},
          {"title": "Blob Quest 2", "version": igdb.MATCH_VERSION},
          {"title": "Blob Quest", "version": igdb.MATCH_VERSION, "missing": True, "fetched": 0})],
      [True, False, False, False])
check("a match made by the artwork's name holds before and after the rename is saved",
      [plugin_gameinfo._fresh({"title": "Blob Quest", "for_title": "blob_quest_v2",
                               "version": igdb.MATCH_VERSION}, t) for t in ("blob_quest_v2", "Blob Quest")],
      [True, True])
check("a pick answers whatever the game is called now",
      plugin_gameinfo._fresh({"title": "Old Name", "version": 0, "pinned": True, "missing": True}, "New"), True)
check("the picker describes what sets namesakes apart",
      igdb.describe(game(7, "Blob Quest", "Nintendo DS", game_type=8, first_release_date=1230000000)),
      {"id": 7, "name": "Blob Quest", "year": 2008, "platforms": ["Nintendo DS"], "kind": "remake"})

section("signing out keeps what was picked by hand")
import store  # noqa: E402
store.remember_game_info(1, {"title": "Blob Quest", "pinned": True, "igdb_id": 5})
store.remember_game_info(2, {"title": "Pixel Racer", "igdb_id": 6})
store.clear_game_infos()
check("only the pick is left", sorted(store.get_game_infos()), ["1"])
check("a picker row leads with the game's own system",
      igdb.describe(game(8, "Blob Quest", "Satellaview", "Super Nintendo Entertainment System"),
                    "Nintendo - Super Nintendo Entertainment System")["platforms"],
      ["Super Nintendo Entertainment System", "Satellaview"])

section("a batch of adds is looked up one game at a time")
import asyncio  # noqa: E402


class _Fake(plugin_gameinfo.GameInfo):
    running = peak = 0
    seen = []

    async def game_info(self, app_id):
        _Fake.running += 1
        _Fake.peak = max(_Fake.peak, _Fake.running)
        await asyncio.sleep(0.01)
        _Fake.seen.append(app_id)
        _Fake.running -= 1
        if app_id == 2:
            raise RuntimeError("IGDB fell over")


async def _batch():
    fake = _Fake()
    fake.loop = asyncio.get_running_loop()
    for app_id in (1, 2, 3):
        fake._queue_game_details(app_id)
    await asyncio.sleep(0.2)

asyncio.run(_batch())
check("all three, in order, never two at once, past a failure",
      (_Fake.seen, _Fake.peak), ([1, 2, 3], 1))

section("the features Steam's Game Info lists, as they are now")


class _Features(plugin_gameinfo.GameInfo):
    async def _run(self, f, *a):
        return f(*a)


store.remember_game(11, {"title": "Blob Quest", "core_id": "snes9x"})
store.remember_game(12, {"title": "Pixel Racer", "core_id": "snes9x"})
store.remember_ra_game(11, 1556)
store.set_settings({"cloud_saves": False})
_add = asyncio.run(_Features()._features())
check("Achievements only where RetroAchievements knows the game, and the rest kept",
      (_add(11, {"categories": [2, 28, 22]})["categories"], _add(12, {"categories": [2, 28]})["categories"]),
      ([2, 28, 22], [2, 28]))
check("no Cloud Saves while cloud saves are off", 23 in _add(11, {"categories": [2]})["categories"], False)
check("nothing added to a game with no details", _add(11, None), None)

summary()
