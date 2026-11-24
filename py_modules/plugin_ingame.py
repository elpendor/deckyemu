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
import ingame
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
