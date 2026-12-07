#!/usr/bin/env python3
"""The startup pass that names the library's games on RetroAchievements.

    python scripts/tests/test_ra_library_pass.py
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import REPO_ROOT, check, section, summary  # noqa: E402

sys.path.insert(0, REPO_ROOT)

import cheevos  # noqa: E402
import ingame  # noqa: E402
import main  # noqa: E402
import store  # noqa: E402

plugin = main.Plugin()
plugin.loop = asyncio.new_event_loop()
asyncio.set_event_loop(plugin.loop)
plugin._RA_IDENTIFY_GAP = 0


def run(coro):
    return plugin.loop.run_until_complete(coro)


def drain():
    pending = [task for task in asyncio.all_tasks(plugin.loop) if not task.done()]
    if pending:
        run(asyncio.gather(*pending))


queued = []
real = (plugin._queue_ra_identify, ingame.is_retroarch, cheevos.game_for_hash,
        cheevos.rom_hash)
ingame.is_retroarch = lambda entry: True
store.clear_library()
store.remember_game(987011, {"app_id": 987011, "title": "One", "rom_path": "/nowhere/one.sfc"})
try:
    section("with achievements off")
    store.set_settings({"cheevos_enable": False})
    plugin._queue_ra_identify = lambda app_id, fetch=True: queued.append(app_id)
    run(plugin._identify_ra_library())
    check("no game is queued", queued, [])

    section("with achievements on")
    store.set_settings({"cheevos_enable": True})
    run(plugin._identify_ra_library())
    check("a game not yet named is queued", queued, [987011])

    section("a game with nothing to look up")
    plugin._queue_ra_identify = real[0]
    asked = []
    cheevos.rom_hash = lambda path, arcade=False: ""
    cheevos.game_for_hash = lambda digest: asked.append(digest) or 0
    plugin._ingame_game = lambda app_id: ({"rom_path": "", "system": "snes"}, "", "")
    check("is not counted as a lookup, so the pass does not wait after it",
          run(plugin._identify_ra_game(987011, False)), False)
finally:
    (plugin._queue_ra_identify, ingame.is_retroarch, cheevos.game_for_hash,
     cheevos.rom_hash) = (real[0], real[1], real[2], real[3])
    del plugin._ingame_game
    drain()

if __name__ == "__main__":
    summary()
