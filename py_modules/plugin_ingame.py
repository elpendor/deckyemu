"""The service side of the page beside Steam's in-game menu.

Three calls, for src/OverlayPage.tsx: what to show for the running game, an
action on it, and its fast forward speed. How each is done, and why it is done
that way, is in ingame.py.

Mixed into `Plugin` rather than called by it, like the others: the service
exposes the methods it finds on the plugin object. Nothing here may be
instantiated alone.
"""

import asyncio
import base64
import os
import stat
import time

import appenv
import cheevos
import ingame
import launchers
import platforms
import plugin_base
import ra_overrides
import store

#: Actions that are one command each, sent as they are.
_PLAIN = ("FAST_FORWARD", "RESET", "MENU_TOGGLE")


class InGame(plugin_base.PluginContext):

    # --- what the page shows ---------------------------------------------
    async def ingame_info(self, appid: int):
        """The running game as the page shows it, or `ok: False` if the page
        has nothing to offer for it."""
        return await self._run(self._ingame_info, int(appid))

    def _ingame_info(self, appid):
        game = self._ingame_game(appid)
        if not game:
            return {"ok": False}
        entry, folder, stem = game
        settings = store.get_settings()
        launched = self._ingame_launched(appid)

        slots = []
        for slot in range(ingame.SLOTS):
            slots.append(self._ingame_slot(folder, stem, slot))
        undo = ingame.slot_path(folder, stem, ingame.UNDO_SLOT)
        # Only an undo from this session: an older one would restore a moment
        # the player never left.
        can_undo = launched and os.path.exists(undo) and os.path.getmtime(undo) >= launched

        chosen = ingame.speed_of(ingame.last_ratio(self._ingame_config(entry))) or "default"
        upcoming = settings.get("fastforward_speed", "3") if chosen == "default" else chosen
        running = ingame.speed_of(ingame.last_ratio(ingame.launch_copy_path(appid))) or upcoming

        return {
            "ok": True,
            "running": bool(launched),
            "system": self._ingame_system(entry),
            "hardcore": ingame.hardcore(settings, self._ingame_config_dir()),
            "slots": slots,
            "can_undo": bool(can_undo),
            "session": int(launched),
            "speed": chosen,
            "fastforward": running,
            "next_speed": upcoming if upcoming != running else "",
        }

    @staticmethod
    def _ingame_slot(folder, stem, slot):
        path = ingame.slot_path(folder, stem, slot)
        info = {"slot": slot, "saved_at": 0, "thumbnail": ""}
        if not os.path.exists(path):
            return info
        info["saved_at"] = int(os.path.getmtime(path))
        try:
            with open(path + ".png", "rb") as handle:
                info["thumbnail"] = "data:image/png;base64," + base64.b64encode(handle.read()).decode()
        except OSError:
            pass
        return info

    # --- acting on the game -----------------------------------------------
    async def ingame_command(self, appid: int, command: str, slot: int = -1):
        """One action. `slot` is for SAVE_SLOT and LOAD_SLOT.

        LOAD_SLOT keeps the moment it replaces in the undo slot first, and
        UNDO_LOAD goes back to it, so a load pressed by mistake costs nothing.
        """
        appid = int(appid)
        if command in ("SAVE_SLOT", "LOAD_SLOT") and not (isinstance(slot, int) and 0 <= slot < ingame.SLOTS):
            return {"ok": False, "error": "No such slot."}
        if command not in _PLAIN + ("SAVE_SLOT", "LOAD_SLOT", "UNDO_LOAD"):
            return {"ok": False, "error": "Unknown action."}
        if command in ("SAVE_SLOT", "LOAD_SLOT", "UNDO_LOAD") and ingame.hardcore(
            store.get_settings(), self._ingame_config_dir()
        ):
            return {"ok": False, "error": "Save states are off in RetroAchievements hardcore mode."}
        game = await self._run(self._ingame_game, appid)
        if not game:
            return {"ok": False, "error": "This game is not in DeckyEmu's library."}
        _entry, folder, stem = game

        try:
            fd = os.open(ingame.pipe_path(appid), os.O_WRONLY | getattr(os, "O_NONBLOCK", 0))
        except OSError:
            return {"ok": False, "error": "Start the game from Steam again to use this."}
        try:
            if not stat.S_ISFIFO(os.fstat(fd).st_mode):
                return {"ok": False, "error": "Start the game from Steam again to use this."}
            if command == "SAVE_SLOT":
                error = await self._ingame_save(fd, folder, stem, slot)
            elif command == "LOAD_SLOT":
                error = await self._ingame_save(fd, folder, stem, ingame.UNDO_SLOT)
                if not error:
                    os.write(fd, b"LOAD_STATE_SLOT %d\n" % slot)
            elif command == "UNDO_LOAD":
                os.write(fd, b"LOAD_STATE_SLOT %d\n" % ingame.UNDO_SLOT)
                error = ""
            else:
                os.write(fd, command.encode() + b"\n")
                error = ""
        finally:
            os.close(fd)
        return {"ok": not error, "error": error}

    async def _ingame_save(self, fd, folder, stem, slot):
        """Save into `slot` and make sure that is where it went. "" or an error."""
        aside = await self._run(ingame.copy_aside, folder, stem)
        started = time.time()
        for index, line in enumerate(ingame.save_steps(slot)):
            if index:
                await asyncio.sleep(ingame.STEP_SECONDS)
            os.write(fd, line.encode() + b"\n")
        for _ in range(50):
            await asyncio.sleep(0.1)
            if any(m >= started - 1 for m in ingame.states_of(folder, stem).values()):
                break
        else:
            return "RetroArch did not save."
        await asyncio.sleep(0.5)  # the screenshot is written after the state
        written = await self._run(ingame.settle_save, folder, stem, slot, aside, started)
        if written and written != ingame.slot_path(folder, stem, slot):
            appenv.logger.info("A save meant for slot %d landed in %s; moved", slot, os.path.basename(written))
        return ""

    async def ingame_set_speed(self, appid: int, speed: str):
        """Fast forward speed for this game from its next launch. "default"
        follows the setting in the RetroArch tab."""
        if speed != "default" and speed not in ra_overrides.FASTFORWARD_SPEEDS:
            return {"ok": False, "error": "Unknown speed."}
        game = await self._run(self._ingame_game, int(appid))
        if not game:
            return {"ok": False, "error": "This game is not in DeckyEmu's library."}
        await self._run(ingame.set_game_speed, self._ingame_config(game[0]), speed)
        return {"ok": True}

    # --- achievements -----------------------------------------------------
    #: (game id, key) -> (fetched at, progress). RetroAchievements rate-limits
    #: its API, and a page opened every few minutes needs no fresher list.
    _cheevos_cache: dict = {}
    _CHEEVOS_TTL = 60

    async def ingame_achievements(self, appid: int):
        """The running game's achievements, for the page.

        `state` is "off" (not signed in or switched off), "unidentified" (no
        set for this game, or RetroArch still loading it) or "ok". The count,
        mode and this run's unlocks come from RetroArch's log; the full list
        needs the web API key and comes from RetroAchievements.
        """
        settings = await self._run(store.get_settings)
        if not (settings.get("cheevos_enable") and (settings.get("cheevos_token") or "").strip()):
            return {"state": "off"}
        game = await self._run(self._ingame_game, int(appid))
        if not game:
            return {"state": "off"}
        log = await self._run(ingame.cheevos_from_log, launchers.launch_log_path(game[0].get("launcher_path", "")))
        if not log["game_id"]:
            return {"state": "unidentified"}

        username = (settings.get("cheevos_username") or "").strip()
        key = (settings.get("cheevos_web_key") or "").strip()
        progress = await self._ingame_progress(username, key, log["game_id"]) if key else None
        unlocked_now = {achievement_id for achievement_id, _ in log["session"]}
        achievements = []
        for item in (progress or {}).get("achievements", []):
            if item["id"] in unlocked_now and not item["earned"]:
                # Earned since the list was fetched; the log is newer.
                item = dict(item, earned=True, badge=item["badge"].replace("_lock.png", ".png"))
            achievements.append(item)
        return {
            "state": "ok",
            "user": log["user"] or username,
            "hardcore": log["hardcore"],
            "earned": max(log["earned"] + len(unlocked_now), sum(a["earned"] for a in achievements)),
            "total": log["total"] or len(achievements),
            "points": sum(a["points"] for a in achievements if a["earned"]),
            "points_total": (progress or {}).get("points_total", 0),
            "session": [{"id": i, "title": t} for i, t in log["session"]],
            "achievements": achievements,
            "has_key": bool(key),
        }

    async def _ingame_progress(self, username, key, game_id):
        cached = self._cheevos_cache.get((game_id, key))
        if cached and time.time() - cached[0] < self._CHEEVOS_TTL:
            return cached[1]
        progress = await self._run(cheevos.game_progress, username, key, game_id)
        if progress is not None:
            self._cheevos_cache[(game_id, key)] = (time.time(), progress)
        return progress

    # --- finding things ---------------------------------------------------
    def _ingame_game(self, appid):
        """(entry, states folder, content stem) for a RetroArch game of ours,
        or None."""
        entry = next((e for e in store.get_library().values() if e.get("app_id") == appid), None)
        if not entry or not ingame.is_retroarch(entry):
            return None
        core = next((c for c in self._cores if c.get("path") == entry.get("core_path")), {})
        rom = entry.get("rom_path", "")
        folder = ingame.states_folder(self._ingame_config_dir(), rom, core.get("short_name", ""))
        return entry, folder, ingame.content_stem(rom)

    def _ingame_config_dir(self):
        return (self._install or {}).get("config_dir", "")

    @staticmethod
    def _ingame_config(entry):
        return ingame.game_config_path(appenv.DATA_DIR, entry.get("launcher_path", ""))

    @staticmethod
    def _ingame_launched(appid):
        """When the game last started, from the config copy its launcher
        writes once per launch; 0 if it never has. Not the pipe's times:
        every command written to it moves them."""
        try:
            return os.path.getmtime(ingame.launch_copy_path(appid))
        except OSError:
            return 0.0

    @staticmethod
    def _ingame_system(entry):
        return platforms.display_name(entry.get("system", "")) or entry.get("platform", "")
