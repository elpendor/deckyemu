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
import calendar
import os
import stat
import time

import appenv
import cheevos
import ingame
import launch_gate
import launchers
import platforms
import plugin_base
import ra_overrides
import store

#: Actions that are one command each, sent as they are.
_PLAIN = ("FAST_FORWARD", "RESET", "MENU_TOGGLE")
#: How long after launch RetroArch may still be identifying the game.
_IDENTIFY_SECONDS = 90
#: Actions on the slots' files alone.
_FILES = ("DELETE_SLOT", "RESTORE_SLOT")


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

        chosen = ingame.speed_of(ingame.last_ratio(self._ingame_config(entry))) or "default"
        upcoming = settings.get("fastforward_speed", "3") if chosen == "default" else chosen
        running = ingame.speed_of(ingame.last_ratio(ingame.launch_copy_path(appid))) or upcoming

        return {
            "ok": True,
            "running": bool(launched),
            "system": self._ingame_system(entry),
            "hardcore": ingame.hardcore(settings, self._ingame_config_dir()),
            "slots": slots,
            "session": int(launched),
            "speed": chosen,
            "fastforward": running,
            "next_speed": upcoming if upcoming != running else "",
        }

    @staticmethod
    def _ingame_slot(folder, stem, slot):
        path = ingame.slot_path(folder, stem, slot)
        info = {"slot": slot, "saved_at": 0, "thumbnail": "", "restorable": False}
        if not os.path.exists(path):
            info["restorable"] = os.path.exists(ingame.deleted_path(folder, stem, slot))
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
        """One action. `slot` is for the *_SLOT ones.

        LOAD_SLOT is one command: RetroArch loads a slot by number, unlike
        saving, which has to step its current slot there. DELETE_SLOT moves a slot aside and RESTORE_SLOT brings it back: files
        only, so neither needs RetroArch.

        One at a time per game: a save is a run of slot steps, and two runs
        interleaved would save into neither slot asked for.
        """
        appid = int(appid)
        lock = self._ingame_locks.setdefault(appid, asyncio.Lock())
        async with lock:
            return await self._ingame_command(appid, command, slot)

    async def ingame_quit(self, appid: int):
        """Ask the game's RetroArch to quit, as Quit in its own menu does.

        For Steam's Exit game (cleanExit.ts). Steam's own way is two signals a
        millisecond apart, INT then TERM, and RetroArch takes a second signal
        during its shutdown as "exit now": it ends without writing what a core
        saves only on unloading -- Beetle GBA's battery save, measured on a
        desktop, Dec 2026. A quit through the command pipe is the clean exit.

        Twice, for RetroArch's "press Quit twice" setting, which takes the
        first as asking; a RetroArch already gone by the second is fine.
        False when there is no pipe: not a RetroArch game, or not running.
        """
        try:
            fd = os.open(ingame.pipe_path(int(appid)), os.O_WRONLY | getattr(os, "O_NONBLOCK", 0))
        except OSError:
            return {"ok": False}
        try:
            if not stat.S_ISFIFO(os.fstat(fd).st_mode):
                return {"ok": False}
            # So the clean, quick exit that follows is not taken for a game
            # that closed by itself. See `launchdiag`.
            await self._run(launch_gate.mark_quit, int(appid))
            for index in range(2):
                if index:
                    await asyncio.sleep(ingame.STEP_SECONDS)
                try:
                    os.write(fd, b"QUIT\n")
                except OSError:
                    # Nobody reading: RetroArch has already gone.
                    break
        finally:
            os.close(fd)
        appenv.logger.info("Asked RetroArch to quit for %s", appid)
        return {"ok": True}

    #: appid -> the lock ingame_command holds while it talks to RetroArch.
    _ingame_locks: dict = {}

    async def _ingame_command(self, appid, command, slot):
        if command.endswith("_SLOT") and not (isinstance(slot, int) and 0 <= slot < ingame.SLOTS):
            return {"ok": False, "error": "No such slot."}
        if command not in _PLAIN + _FILES + ("SAVE_SLOT", "LOAD_SLOT"):
            return {"ok": False, "error": "Unknown action."}
        if command in ("SAVE_SLOT", "LOAD_SLOT") and ingame.hardcore(
            store.get_settings(), self._ingame_config_dir()
        ):
            return {"ok": False, "error": "Save states are off in RetroAchievements hardcore mode."}
        game = await self._run(self._ingame_game, appid)
        if not game:
            return {"ok": False, "error": "This game is not in DeckyEmu's library."}
        _entry, folder, stem = game
        if command in _FILES:
            change = ingame.delete_slot if command == "DELETE_SLOT" else ingame.restore_slot
            if await self._run(change, folder, stem, slot):
                return {"ok": True}
            return {"ok": False, "error": "That slot has changed. Look again."}

        try:
            fd = os.open(ingame.pipe_path(appid), os.O_WRONLY | getattr(os, "O_NONBLOCK", 0))
        except OSError:
            return {"ok": False, "error": "Start the game from Steam again to use this."}
        try:
            if not stat.S_ISFIFO(os.fstat(fd).st_mode):
                return {"ok": False, "error": "Start the game from Steam again to use this."}
            if command == "SAVE_SLOT":
                error = await self._ingame_save(fd, folder, stem, slot, appid)
            elif command == "LOAD_SLOT":
                await self._ingame_load(fd, slot, appid)
                error = ""
            elif command == "RESET":
                # Twice: RetroArch's "press Quit/Close/Reset twice" setting
                # takes the first as asking. The page has already asked.
                await self._ingame_send(fd, ["RESET", "RESET"])
                error = ""
            else:
                os.write(fd, command.encode() + b"\n")
                error = ""
        finally:
            os.close(fd)
        return {"ok": not error, "error": error}

    #: RetroArch's current slot, by (appid, launch), as the last save or load
    #: left it. It saves a dozen steps each; a wrong guess is caught by
    #: settle_save.
    _ingame_slot_now: dict = {}

    @staticmethod
    async def _ingame_send(fd, lines):
        for index, line in enumerate(lines):
            if index:
                await asyncio.sleep(ingame.STEP_SECONDS)
            os.write(fd, line.encode() + b"\n")

    async def _ingame_load(self, fd, slot, appid):
        """Load `slot`, with RetroArch's current slot turned to it first: its
        "Loaded state from slot" message names the current slot, not the one
        loaded, and its own save hotkey then saves where the player is."""
        key = (appid, self._ingame_launched(appid))
        steps = ingame.select_steps(slot, self._ingame_slot_now.pop(key, None))
        # By number, so the right slot loads even if a step was lost.
        await self._ingame_send(fd, steps + ["LOAD_STATE_SLOT %d" % slot])
        self._ingame_slot_now[key] = slot

    async def _ingame_save(self, fd, folder, stem, slot, appid):
        """Save into `slot` and make sure that is where it went. "" or an error."""
        key = (appid, self._ingame_launched(appid))
        current = self._ingame_slot_now.pop(key, None)
        aside = await self._run(ingame.copy_aside, folder, stem)
        started = time.time()
        await self._ingame_send(fd, ingame.save_steps(slot, current))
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
        # Where RetroArch saved is where it now is, even when that was wrong.
        if written:
            self._ingame_slot_now[key] = ingame.slot_of(written)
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
        # Named but not loaded: the set is still being fetched, and the count
        # follows the "loaded" line.
        if log["game_id"] and not log["loaded"]:
            return {"state": "loading"}
        if not log["game_id"]:
            # Starting the core, hashing the ROM, signing in and fetching the
            # set take seconds, more for a large ROM: soon after launch it is
            # still at it. Until the launch reaches RetroArch the launch time
            # and the log are the last run's, so that counts as loading too.
            launched = self._ingame_launched(int(appid))
            if (not await self._run(ingame.started, int(appid))
                    or time.time() - launched < _IDENTIFY_SECONDS):
                return {"state": "loading"}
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

    async def ingame_unlocks(self, appid: int, cursor: str = ""):
        """Achievements unlocked since `cursor`, for Steam notifications.

        `enabled` is False when the setting is off or achievements are, and
        the page then stops asking. Called every second or two while a game
        runs: a stat of the log, and a read of only what is new.
        """
        settings = await self._run(store.get_settings)
        if not (settings.get("cheevos_steam_toasts") and settings.get("cheevos_enable")):
            return {"enabled": False}
        game = await self._run(self._ingame_game, int(appid))
        if not game:
            return {"enabled": False}
        path = launchers.launch_log_path(game[0].get("launcher_path", ""))
        cursor, found = await self._run(ingame.new_unlocks, path, cursor)
        unlocks = [{"id": i, "title": t, "description": "", "points": 0, "rarity": 0.0, "badge": ""} for i, t in found]
        key = (settings.get("cheevos_web_key") or "").strip()
        if unlocks and key:
            log = await self._run(ingame.cheevos_from_log, path)
            username = (settings.get("cheevos_username") or "").strip()
            listed = await self._ingame_progress(username, key, log["game_id"]) if log["game_id"] else None
            by_id = {a["id"]: a for a in (listed or {}).get("achievements", [])}
            for unlock in unlocks:
                known = by_id.get(unlock["id"])
                if known:
                    unlock.update(
                        description=known["description"],
                        points=known["points"],
                        rarity=known["rarity"],
                        badge=known["badge"].replace("_lock.png", ".png"),
                    )
        return {"enabled": True, "cursor": cursor, "unlocks": unlocks}

    async def library_achievements(self, appid: int):
        """A game's RetroAchievements for its Your Stuff tab.

        {"ok": False} when there's nothing to show: achievements off, no web
        API key, or a game never identified by RetroArch. The game id is kept
        from the last run that named it.
        """
        settings = await self._run(store.get_settings)
        username = (settings.get("cheevos_username") or "").strip()
        key = (settings.get("cheevos_web_key") or "").strip()
        if not (settings.get("cheevos_enable") and username and key):
            return {"ok": False}
        game = await self._run(self._ingame_game, int(appid))
        if not game:
            return {"ok": False}
        log = await self._run(
            ingame.cheevos_from_log, launchers.launch_log_path(game[0].get("launcher_path", "")))
        game_id = log["game_id"] or (await self._run(store.get_ra_games)).get(str(appid), 0)
        if not game_id:
            return {"ok": False}
        if log["game_id"]:
            await self._run(store.remember_ra_game, appid, log["game_id"])
        progress = await self._ingame_progress(username, key, game_id)
        if progress is None:
            return {"ok": False, "error": "unreachable"}
        unlocked_now = {achievement_id for achievement_id, _ in log["session"]}
        now = int(time.time())
        achievements = []
        for item in progress["achievements"]:
            earned_at = 0
            if item["earned_at"]:
                try:
                    earned_at = calendar.timegm(time.strptime(item["earned_at"], "%Y-%m-%d %H:%M:%S"))
                except ValueError:
                    earned_at = 0
            earned = item["earned"] or item["id"] in unlocked_now
            achievements.append(dict(
                item, earned=earned, earned_at=earned_at or (now if earned else 0),
                badge=item["badge"].replace("_lock.png", ".png")))
        return {"ok": True, "achievements": achievements}

    async def _ingame_progress(self, username, key, game_id):
        cached = self._cheevos_cache.get((game_id, key))
        if cached and time.time() - cached[0] < self._CHEEVOS_TTL:
            return cached[1]
        kept = cached[1] if cached else await self._run(store.get_ra_progress, self._ra_key(username, game_id))
        if not kept:
            return await self._fetch_progress(username, key, game_id)
        # The last list at once, and a fresh one for the next to ask.
        self._cheevos_cache[(game_id, key)] = (time.time(), kept)
        self.loop.create_task(self._fetch_progress(username, key, game_id))
        return kept

    async def _fetch_progress(self, username, key, game_id):
        progress = await self._run(cheevos.game_progress, username, key, game_id)
        if progress is not None:
            self._cheevos_cache[(game_id, key)] = (time.time(), progress)
            await self._run(store.save_ra_progress, self._ra_key(username, game_id), progress)
        return progress

    @staticmethod
    def _ra_key(username, game_id):
        return "%s:%s" % (username.lower(), game_id)

    #: Between lookups when naming a whole library, to stay well inside
    #: RetroAchievements' rate limit.
    _RA_IDENTIFY_GAP = 2.0

    def _queue_ra_identify(self, app_id: int, fetch: bool = True) -> None:
        lock = getattr(self, "_ra_identify_lock", None)
        if lock is None:
            lock = self._ra_identify_lock = asyncio.Lock()

        async def identify():
            async with lock:
                asked = False
                try:
                    asked = await self._identify_ra_game(int(app_id), fetch)
                except Exception as problem:  # background work: log, never raise
                    appenv.logger.warning("RetroAchievements lookup for %s failed: %s", app_id, problem)
                if asked and not fetch:
                    await asyncio.sleep(self._RA_IDENTIFY_GAP)

        self.loop.create_task(identify())

    async def _identify_ra_game(self, app_id, fetch):
        """Look a game up on RetroAchievements. Returns whether it was asked."""
        settings = await self._run(store.get_settings)
        if not settings.get("cheevos_enable"):
            return False
        if str(app_id) in await self._run(store.get_ra_games):
            return False
        game = await self._run(self._ingame_game, app_id)
        if not game:
            return False
        entry = game[0]
        arcade = entry.get("system", "") in platforms.ARCADE_SYSTEMS
        digest = await self._run(cheevos.rom_hash, entry.get("rom_path", ""), arcade)
        game_id = await self._run(cheevos.game_for_hash, digest)
        appenv.logger.info("RetroAchievements id for %s: %s", app_id, game_id)
        if game_id is None:
            return bool(digest)
        await self._run(store.remember_ra_game, app_id, game_id)
        username = (settings.get("cheevos_username") or "").strip()
        key = (settings.get("cheevos_web_key") or "").strip()
        if game_id and fetch and username and key:
            await self._fetch_progress(username, key, game_id)
        return bool(digest)

    async def _identify_ra_library(self):
        """Name the games added before they were named when added. Each is
        looked up once; one RetroAchievements knows nothing of is kept as 0."""
        if not (await self._run(store.get_settings)).get("cheevos_enable"):
            return
        known = await self._run(store.get_ra_games)
        for entry in (await self._run(store.get_library)).values():
            app_id = entry.get("app_id")
            if app_id and str(app_id) not in known and ingame.is_retroarch(entry):
                self._queue_ra_identify(app_id, fetch=False)


    # --- finding things ---------------------------------------------------
    def _ingame_game(self, appid):
        """(entry, states folder, content stem) for a RetroArch game of ours,
        or None."""
        entry = next((e for e in store.get_library().values() if e.get("app_id") == appid), None)
        if not entry or not ingame.is_retroarch(entry):
            return None
        core = next((c for c in self._cores if c.get("path") == entry.get("core_path")), {})
        rom = entry.get("rom_path", "")
        logged = ingame.state_from_log(launchers.launch_log_path(entry.get("launcher_path", "")))
        if logged:
            return (entry, *logged)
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
