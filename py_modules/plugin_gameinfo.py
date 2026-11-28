"""The part of the Plugin class behind a game's Game Info tab: IGDB.

Signing in is done on a phone or PC, by the same QR form as RetroAchievements.
Details are looked up the first time a game's page asks for them, and kept in
game_info.json, so a page opened twice asks IGDB once.

Mixed into `Plugin` rather than called by it -- see plugin_firmware for why.
"""

import asyncio
import os
import time

import appenv
import cloudsync
import emulators
import fileserver
import igdb
import plugin_base
import store
import sysenv

# A game IGDB had nothing for is asked about again after this long.
_RETRY_MISSING_S = 7 * 24 * 3600

# Steam's store category ids for the two features we can vouch for per game.
_ACHIEVEMENTS = 22
_CLOUD_SAVES = 23

# Steam's grid file names, by slot: <appid>p.png is the capsule, and so on.
_GRID_SUFFIXES = {"capsule": "p", "header": "", "hero": "_hero", "logo": "_logo"}


def _fresh(kept, title):
    """Whether a kept lookup still answers for `title`. A pick always does."""
    if kept and kept.get("pinned"):
        return True
    # `for_title`: matched by another name, chosen while the game had this one.
    return bool(kept) and title in (kept.get("title"), kept.get("for_title")) and kept.get("version") == igdb.MATCH_VERSION and (
        not kept.get("missing") or time.time() - kept.get("fetched", 0) < _RETRY_MISSING_S)


def _grid_slots():
    """{app id: slots with art}, across every Steam user on the device."""
    have = {}
    userdata = os.path.join(sysenv.user_home(), ".steam", "steam", "userdata")
    try:
        users = os.listdir(userdata)
    except OSError:
        return have
    by_suffix = sorted(_GRID_SUFFIXES.items(), key=lambda item: -len(item[1]))
    for user in users:
        try:
            names = os.listdir(os.path.join(userdata, user, "config", "grid"))
        except OSError:
            continue
        for name in names:
            stem = name.split(".")[0]
            for slot, suffix in by_suffix:
                if stem.endswith(suffix) and stem[: len(stem) - len(suffix)].isdigit():
                    have.setdefault(stem[: len(stem) - len(suffix)], set()).add(slot)
                    break
    return have


class GameInfo(plugin_base.PluginContext):
    """IGDB sign-in and lookups. See the module docstring."""

    async def igdb_status(self):
        settings = await self._run(store.get_settings)
        return {"signed_in": bool(settings.get("igdb_client_id") and settings.get("igdb_client_secret"))}

    async def igdb_sign_out(self):
        await self._run(store.set_settings, {
            "igdb_client_id": "", "igdb_client_secret": "",
            "igdb_token": "", "igdb_token_expires": 0,
        })
        await self._run(store.clear_game_infos)
        return {"ok": True}

    async def start_igdb_setup(self):
        """Put the IGDB sign-in on a phone or PC, by QR code."""
        serving = await self._run(fileserver.status)
        if not serving.get("running"):
            started = await self._serve(False)
            if started.get("error"):
                return {"ok": False, "error": started["error"]}
        elif serving.get("accepts_uploads"):
            return {"ok": False, "error": "A file transfer is open. Finish that first."}
        await self._run(fileserver.offer_account_form, "igdb", self._igdb_from_phone)
        return {"ok": True, **await self._run(fileserver.status)}

    async def end_igdb_setup(self):
        await self._run(fileserver.offer_account_form, "igdb", None)
        return await self.end_cheevos_setup()

    def _igdb_from_phone(self, client_id, client_secret):
        """The form's answer, on the server's thread: (ok, error)."""
        future = asyncio.run_coroutine_threadsafe(
            self._igdb_sign_in(client_id.strip(), client_secret.strip()), self.loop)
        return future.result(timeout=60)

    async def _igdb_sign_in(self, client_id, client_secret):
        if not (client_id and client_secret):
            return False, "Fill in both."
        token, expires, error = await self._run(igdb.fetch_token, client_id, client_secret)
        if error:
            return False, error
        # A token proves the pair; one query proves IGDB takes it.
        found, status = await self._run(igdb.query, client_id, token, "fields name; limit 1;")
        if found is None:
            return False, "Twitch accepted it, but IGDB answered %s." % (status or "nothing")
        await self._run(store.set_settings, {
            "igdb_client_id": client_id, "igdb_client_secret": client_secret,
            "igdb_token": token, "igdb_token_expires": expires,
        })
        appenv.logger.info("Signed in to IGDB from another device")
        return True, ""

    async def _igdb_token(self, settings, renew=False):
        token = settings.get("igdb_token") or ""
        if token and not renew and int(settings.get("igdb_token_expires") or 0) > time.time():
            return token
        token, expires, error = await self._run(
            igdb.fetch_token, settings["igdb_client_id"], settings["igdb_client_secret"])
        if error:
            appenv.logger.warning("IGDB token refused: %s", error)
            return ""
        await self._run(store.set_settings, {"igdb_token": token, "igdb_token_expires": expires})
        return token

    async def game_infos(self):
        """Every game's details already fetched, keyed by app id."""
        known = await self._run(store.get_game_infos)
        features = await self._features()
        return {app_id: features(app_id, info) for app_id, info in known.items()
                if not info.get("missing")
                and (info.get("pinned") or info.get("version") == igdb.MATCH_VERSION)}

    async def _features(self):
        """A function adding the Achievements and Cloud Saves features a game
        has now to its details, as Steam's Game Info lists them.

        Worked out on every answer rather than kept with the details: a game
        gets a RetroAchievements id when first played with achievements on,
        and cloud saves are switched on and off in the panel.
        """
        library = await self._run(store.get_library)
        ra_games = await self._run(store.get_ra_games)
        settings = await self._run(store.get_settings)
        cloud = bool(settings.get("cloud_saves") and settings.get("cloud_after_play")
                     and (settings.get("cloud_remote") or "").strip())
        sources = set()
        if cloud:
            # Installed emulators whose saves a backup copies, saves or not.
            sources = {source["id"] for source in await self._run(cloudsync._sources, None, True)}

        def add(app_id, info):
            if not info or info.get("missing"):
                return info
            entry = library.get(str(app_id)) or {}
            core_id = entry.get("core_id") or ""
            source = emulators.emulator_id(core_id) if emulators.is_emulator_id(core_id) else "retroarch"
            extra = []
            if ra_games.get(str(app_id)):
                extra.append(_ACHIEVEMENTS)
            if cloud and source in sources:
                extra.append(_CLOUD_SAVES)
            base = [c for c in info.get("categories") or [] if c not in (_ACHIEVEMENTS, _CLOUD_SAVES)]
            return dict(info, categories=base + extra)

        return add

    async def _igdb_find(self, body):
        """(IGDB's answer, "") or (None, why): "signed_out" or "unreachable".

        Renews the token once if IGDB refuses it.
        """
        settings = await self._run(store.get_settings)
        client_id = settings.get("igdb_client_id") or ""
        if not (client_id and settings.get("igdb_client_secret")):
            return None, "signed_out"
        token = await self._igdb_token(settings)
        if not token:
            return None, "unreachable"
        found, status = await self._run(igdb.query, client_id, token, body)
        if status == 401:
            token = await self._igdb_token(settings, renew=True)
            found, status = await self._run(igdb.query, client_id, token, body) if token else (None, 0)
        if found is None:
            appenv.logger.warning("IGDB query failed (%s)", status)
            return None, "unreachable"
        return found, ""

    async def game_info(self, app_id: int):
        """This game's details, fetched from IGDB if they aren't kept yet.

        {"ours": False} for an app this plugin didn't add; "info" is None when
        IGDB isn't signed in or has nothing close enough.
        """
        entry = (await self._run(store.get_library)).get(str(app_id))
        if not entry:
            return {"ours": False, "info": None}
        title = entry.get("title") or ""
        kept = (await self._run(store.get_game_infos)).get(str(app_id))
        if _fresh(kept, title):
            return {"ours": True, "info": (await self._features())(app_id, None if kept.get("missing") else kept)}

        found, why = await self._igdb_find(igdb.search_body(title))
        if found is None:
            # Kept nothing, so it is tried again; the caller hears why.
            return {"ours": True, "info": None, "error": why}

        match = igdb.best_match(found, title, entry.get("system") or "")
        info = {"title": title, "fetched": int(time.time()), "version": igdb.MATCH_VERSION}
        info.update(igdb.details(match) if match else {"missing": True})
        await self._run(store.remember_game_info, app_id, info)
        if match:
            appenv.logger.info("IGDB: %r is %r (id %s)", title, info["name"], info["igdb_id"])
        return {"ours": True, "info": (await self._features())(app_id, None if info.get("missing") else info)}

    async def missing_metadata(self):
        """What a fill-in would do: games short of artwork, and of details.

        A slot looked for before and not found doesn't count; nor does a game
        IGDB had nothing for lately. Details only while IGDB is signed in.
        """
        library = await self._run(store.get_library)
        have = await self._run(_grid_slots)
        tried = await self._run(store.get_art_tried)
        kept = await self._run(store.get_game_infos)
        signed_in = (await self.igdb_status())["signed_in"]
        art, details = [], []
        for app_id, entry in library.items():
            title = entry.get("title") or ""
            if entry.get("rom_path"):
                missing = [slot for slot in _GRID_SUFFIXES
                           if slot not in have.get(app_id, ()) and slot not in tried.get(app_id, ())]
                if missing:
                    art.append({
                        "app_id": int(app_id), "title": title, "missing": missing,
                        "rom_path": entry["rom_path"], "core_id": entry.get("core_id") or "",
                        "system": entry.get("system") or "",
                    })
            if signed_in and not _fresh(kept.get(app_id), title):
                details.append({"app_id": int(app_id), "title": title})
        return {"art": art, "details": details, "igdb": signed_in}

    async def note_art_tried(self, app_id: int, slots: list):
        """These slots were looked for and not found; stop counting them."""
        await self._run(store.remember_art_tried, app_id, [s for s in slots if s in _GRID_SUFFIXES])
        return {"ok": True}

    async def game_details_source(self, app_id: int):
        """Which IGDB game this game's details come from, for its editor."""
        signed_in = (await self.igdb_status())["signed_in"]
        kept = (await self._run(store.get_game_infos)).get(str(app_id)) or {}
        return {
            "signed_in": signed_in,
            "pinned": bool(kept.get("pinned")),
            "info": (await self._features())(app_id, None if not kept or kept.get("missing") else kept),
        }

    async def igdb_candidates(self, app_id: int, term: str = ""):
        """IGDB's games for `term` (the game's title if empty), likeliest first."""
        entry = (await self._run(store.get_library)).get(str(app_id)) or {}
        term = (term or "").strip() or entry.get("title") or ""
        found, _why = await self._igdb_find(igdb.search_body(term))
        if found is None:
            return {"ok": False, "error": "IGDB could not be reached.", "term": term, "candidates": []}
        rows = igdb.ranked(found, term, entry.get("system") or "")
        return {"ok": True, "error": "", "term": term,
                "candidates": [igdb.describe(candidate, entry.get("system") or "")
                               for _score, candidate in rows]}

    async def pick_game_info(self, app_id: int, igdb_id: int):
        """Pin this game's details to one IGDB game, or to none with 0."""
        entry = (await self._run(store.get_library)).get(str(app_id))
        if not entry:
            return {"ok": False, "error": "That game isn't in the library.", "info": None}
        info = {"title": entry.get("title") or "", "fetched": int(time.time()),
                "version": igdb.MATCH_VERSION, "pinned": True}
        if igdb_id:
            found, _why = await self._igdb_find(igdb.by_id_body(igdb_id))
            if not found:
                return {"ok": False, "error": "IGDB could not be reached.", "info": None}
            info.update(igdb.details(found[0]))
        else:
            info["missing"] = True
        await self._run(store.remember_game_info, app_id, info)
        appenv.logger.info("IGDB: %r pinned to %s", info["title"], igdb_id or "nothing")
        return {"ok": True, "error": "", "info": (await self._features())(app_id, None if info.get("missing") else info)}

    async def rematch_game_info(self, app_id: int, name: str):
        """Look the details up again by `name`, as after choosing the game's
        artwork; details picked by hand are kept. "kept" says that happened.
        """
        entry = (await self._run(store.get_library)).get(str(app_id))
        name = (name or "").strip()
        if not entry or not name:
            return {"ok": False, "kept": False, "info": None, "error": "Nothing to look up."}
        known = (await self._run(store.get_game_infos)).get(str(app_id)) or {}
        if known.get("pinned"):
            info = (await self._features())(app_id, None if known.get("missing") else known)
            return {"ok": True, "kept": True, "info": info, "error": ""}
        found, why = await self._igdb_find(igdb.search_body(name))
        if found is None:
            return {"ok": False, "kept": False, "info": None, "error": why}
        match = igdb.best_match(found, name, entry.get("system") or "")
        info = {"title": name, "for_title": entry.get("title") or "",
                "fetched": int(time.time()), "version": igdb.MATCH_VERSION}
        info.update(igdb.details(match) if match else {"missing": True})
        await self._run(store.remember_game_info, app_id, info)
        appenv.logger.info("IGDB: rematched %r by %r: %s", info["for_title"], name,
                           info.get("igdb_id") or "nothing")
        info = (await self._features())(app_id, None if info.get("missing") else info)
        return {"ok": True, "kept": False, "info": info, "error": ""}

    def _queue_game_details(self, app_id: int) -> None:
        """Fetch a newly added game's details without holding up the add.

        One lookup at a time, so a batch add asks IGDB for one game after
        another rather than all at once. Nothing happens while signed out.
        """
        lock = getattr(self, "_details_lock", None)
        if lock is None:
            lock = self._details_lock = asyncio.Lock()

        async def fetch():
            async with lock:
                try:
                    await self.game_info(app_id)
                except Exception as problem:  # background work: log, never raise
                    appenv.logger.warning("IGDB lookup for new game %s failed: %s", app_id, problem)

        self.loop.create_task(fetch())
