"""The panel's side of a full backup to a drive. See fullbackup.py."""

import asyncio
import os
import threading

import appenv

import cloudsync
import emulator_catalog
import fileserver
import fullbackup
import livetransfer
import plugin_base
import store

#: How the download page lists what a backup holds.
_PART_NAMES = {"roms": "ROMs", "saves": "saves", "emulators": "emulators",
               "firmware": "BIOS and firmware", "settings": "settings and games",
               "signins": "cloud sign-ins"}

#: One download of a backup at a time: a second would read every file again.
_sending = threading.Lock()


class FullBackup(plugin_base.PluginContext):
    async def full_backup_drives(self):
        """Drives a backup can go to, with their free space. Mounts any
        removable drive SteamOS left unmounted first."""
        await self._run(fullbackup.mount_removable)
        return {"ok": True, "drives": await self._run(fullbackup.drives),
                "unreadable": await self._run(fullbackup.unreadable),
                "on_deck": await self._run(fullbackup.on_deck),
                "arrivals": await self._run(fullbackup.arrivals)}

    async def full_backup_sizes(self):
        """What each part would carry, for the checklist, and the games the
        ROMs part can be narrowed to."""
        return {"ok": True, "sizes": await self._run(fullbackup.sizes),
                **await self._run(fullbackup.local_games)}

    async def cancel_full_backup(self):
        """Stop a running backup at its next block."""
        await self._run(fullbackup.cancel)
        return {"ok": True}

    async def start_full_backup(self, drive: str, include=None, replace_first=False,
                                games=None):
        """Start a backup; it reports on `full_backup_progress` and ends on
        `full_backup_done`."""
        include = list(include or fullbackup.PARTS)
        games = _picked(games)
        loop = asyncio.get_running_loop()

        def progress(text, percent):
            asyncio.run_coroutine_threadsafe(
                appenv.emit("full_backup_progress", text, percent), loop)

        async def run():
            # No sleeping mid-copy: a drive cut off halfway through a file.
            awake = await self._run(fullbackup.stay_awake, "Backing up to a drive")
            try:
                result = await self._run(fullbackup.backup, drive, include, progress,
                                         bool(replace_first), games)
            finally:
                await self._run(fullbackup.release, awake)
            ejected, _ = await self._run(fullbackup.eject, drive)
            await appenv.emit("full_backup_done", bool(result.get("ok")),
                              result.get("error") or "", result.get("files") or 0,
                              bool(ejected))

        self._detach(run(), "full_backup_done", False, "", 0, False, once=True)
        return {"ok": True, "started": True}

    async def full_restore_contents(self, path: str):
        """What a backup holds, for picking parts and games to restore."""
        return await self._run(fullbackup.contents, path)

    async def full_restore_check(self, path: str, parts=None, games=None):
        """How many games here the backup lacks, so the panel can ask whether
        to merge or replace. 0 means there is nothing to ask. `parts` and
        `games` are what was picked; None is all of it. `here` is how many
        games this machine has: with any, a restore merges unless told not to,
        since a merge also keeps saves played here since."""
        library = await self._run(store.get_library)
        return {"ok": True, "here": len(library or {}), "only_here": await self._run(
            fullbackup.only_here, path, _picked(parts), _picked(games))}

    async def start_full_restore(self, path: str, keep: bool = True, merge: bool = False,
                                 parts=None, games=None):
        """Start restoring a backup found on a connected drive, sent here, or
        chosen with the file browser; it reports on `full_restore_progress`
        and ends on `full_restore_done`.

        A chosen file is accepted when it reads as a backup. Only one sent here
        is removed afterwards: a chosen one is the user's own copy, and so is
        one restored in part, which still holds what was not picked.
        """
        parts, games = _picked(parts), _picked(games)
        known = [os.path.join(drive["path"], name)
                 for drive in await self._run(fullbackup.drives) for name in drive["backups"]]
        sent = [one["path"] for one in await self._run(fullbackup.on_deck)]
        live = await self._run(livetransfer.known, path)
        if path not in known + sent and not live:
            if not os.path.isfile(path):
                return {"ok": False, "error": "That archive is no longer there."}
            described = await self._run(fullbackup.describe, path)
            if not described.get("ok"):
                return {"ok": False, "error": described.get("error")
                        or "That file isn't a DeckyEmu archive."}
        loop = asyncio.get_running_loop()

        def progress(text, percent, cancellable=True):
            asyncio.run_coroutine_threadsafe(
                appenv.emit("full_restore_progress", text, percent, cancellable), loop)

        def after(text):
            # What follows the copy, said as it happens: setting emulators up
            # runs some of them for a moment, and the dialog sat on "Done"
            # with a full bar for a minute, which read as stuck. Nothing is
            # left to cancel by then, so the panel hides Cancel.
            progress(text, -1, False)

        # Read before the restore replaces the records that say what they are.
        going = await self._run(fullbackup.leaving, path, bool(merge), parts, games)
        before = set(await self._run(store.get_library) or {})

        async def run():
            awake = await self._run(fullbackup.stay_awake, "Restoring a backup")
            try:
                result = await self._run(fullbackup.restore, path, progress, keep,
                                         bool(merge), parts, games)
            finally:
                await self._run(fullbackup.release, awake)
            # The restore rewrote the emulator list and may have brought
            # RetroArch's cores, but what this plugin holds in memory is from
            # before it. Left stale, an emulator removed earlier and brought
            # back here still read as gone, and rebuilding the launchers then
            # skipped every game it runs, leaving them nothing to start.
            if result.get("written"):
                after("Reading what came over")
            await self.refresh_retroarch()
            # And an emulator the restore copied over is set up as an install
            # would set it up. One missing here is reinstalled by the panel
            # afterwards, which does this itself. Not after a restore that
            # failed, was cancelled or wrote none of what setup touches.
            # With some games picked, only the emulators they start in.
            touched = parts is None or bool({"emulators", "settings", "firmware"} & set(parts))
            only = None if games is None else set(result.get("emulators") or [])
            for emulator in list(self._emulators) if result.get("written") and touched else []:
                entry = emulator_catalog.find(emulator.get("id") or "")
                if not entry or (entry.get("source") or {}).get("kind") == "byo":
                    continue
                if only is not None and entry["id"] not in only:
                    continue
                if not await self._run(fullbackup.emulator_present, entry):
                    continue
                after("Setting up %s" % entry.get("name", emulator.get("id")))
                failed = await self._set_up_emulator(entry, emulator)
                if failed:
                    appenv.logger.warning("After the restore: %s", failed)
            left = []
            # Only what the restored list really no longer has: a restore that
            # failed or was cancelled before the list was written still has
            # every game, and none of them is removed.
            listed = await self._run(store.get_library)
            going_now = [one for one in going if str(one["app_id"]) not in listed]
            if going_now:
                after("Removing %d game%s" % (len(going_now), "" if len(going_now) == 1 else "s"))
                # A game the restore no longer lists is removed the way removing
                # it by hand removes it: its launcher, its files, and -- in the
                # panel, which alone can reach Steam -- its shortcut and shelf.
                # Left behind, they were "shortcuts need attention" after every
                # restore onto a machine with games, and Delete all missed them.
                for one in going_now:
                    if one.get("becomes"):
                        await self._run(fullbackup.move_game_folders,
                                        one["app_id"], one["becomes"])
                    await self._forget_game(one["app_id"], one["entry"])
                    if one["delete_rom"]:
                        await self._delete_game_files(one["entry"].get("rom_path", ""))
                    left.append({"app_id": one["app_id"],
                                 "title": one["entry"].get("title") or "",
                                 "collection": one["entry"].get("collection") or ""})
                if left:
                    appenv.logger.info("Restore removed %d game(s) it no longer lists: %s",
                                       len(left), ", ".join(g["title"] for g in left))
            # The restored saves against the storage, once: what already
            # matches is marked sent rather than listed as "not copied".
            settings = await self._run(store.get_settings)
            remote = (settings.get("cloud_remote") or "").rstrip(":")
            if result.get("written") and settings.get("cloud_saves") and remote:
                after("Checking your cloud saves")
                adopted = await self._run(cloudsync.adopt_matching, remote)
                appenv.logger.info("After the restore, %d emulator(s) already match %s: %s",
                                   len(adopted), remote, ", ".join(adopted) or "none")
            whole = parts is None and games is None
            if result.get("ok") and not result.get("nowhere") and path in sent and whole:
                # Sent over for this restore and now spent; it is also where it
                # came from, and holding 10 GB twice on the Deck helps nobody.
                await self._run(os.remove, path)
            if live:
                await self._run(livetransfer.finished, path)
            # Every game the list gained is added to Steam, picked or not: one
            # swapped for the other side's copy lost its shortcut above, and
            # one left out whose ROM is here is listed under the other side's
            # id, which has no shortcut on this machine.
            gained = [key for key in listed if key not in before]
            to_add = None if games is None else [str(game) for game in games] + gained
            todo = dict(await self._run(fullbackup.still_to_do, only, to_add), leaving=left)
            await appenv.emit("full_restore_done", bool(result.get("ok")),
                              result.get("error") or "", todo)

        self._detach(run(), "full_restore_done", False, "", None, once=True)
        return {"ok": True, "started": True}

    async def live_send_start(self):
        """Offer this device's DeckyEmu to another on the network; see
        `livetransfer`. Returns the code to show."""
        return await self._run(livetransfer.start_sending)

    async def live_send_status(self):
        return await self._run(livetransfer.sending_status)

    async def live_send_stop(self):
        await self._run(livetransfer.stop_sending)
        return {"ok": True}

    async def live_discover(self):
        """The devices on this network offering theirs."""
        return {"ok": True, "devices": await self._run(livetransfer.discover)}

    async def live_pair(self, address: str, port: int, code: str):
        """Pair with one, by the code it shows. Its `path` then restores like
        a backup's."""
        return await self._run(livetransfer.pair, address, port, code)

    async def full_restore_games(self):
        """The restored games, with what Steam needs to add each back."""
        return {"ok": True, "games": await self._run(fullbackup.games_to_readd),
                "cores": await self._run(fullbackup.cores_to_install)}

    async def full_restore_art(self, app_id: int):
        """One restored game's artwork, ready for Steam."""
        return {"ok": True, "art": await self._run(fullbackup.restored_art, app_id)}

    async def full_restore_rekey(self, old: int, new: int):
        """Move a re-added game's record and files to its new app id."""
        ok, error = await self._run(fullbackup.rekey_game, old, new)
        return {"ok": ok, "error": error}

    async def full_restore_finished(self):
        """The restored games are back in Steam: drop the artwork kept for them."""
        await self._run(fullbackup.forget_restored_art)
        return {"ok": True}

    async def start_full_backup_network(self, include=None, games=None):
        """Offer a backup as a download on the transfer server, made as it
        downloads. Each download reports on `full_backup_progress` and ends on
        `full_backup_done`."""
        include = [part for part in (include or fullbackup.PARTS) if part in fullbackup.PARTS]
        if not include:
            return {"ok": False, "error": "Nothing was chosen."}
        games = _picked(games)
        _, total = await self._run(fullbackup.measure, include, games)
        serving = await self._run(fileserver.status)
        if not serving.get("running"):
            started = await self._serve(False)
            if started.get("error"):
                return {"ok": False, "error": started["error"]}
        loop = asyncio.get_running_loop()

        def emit(*args):
            asyncio.run_coroutine_threadsafe(appenv.emit(*args), loop)

        def producer(send):
            if not _sending.acquire(blocking=False):
                return False
            awake = fullbackup.stay_awake("Backing up to a phone or PC")
            try:
                emit("full_backup_progress", "Starting", 0)
                result = fullbackup.stream(
                    send, include, lambda text, percent: emit("full_backup_progress", text, percent),
                    games)
            finally:
                fullbackup.release(awake)
                _sending.release()
            emit("full_backup_done", bool(result.get("ok")), result.get("error") or "",
                 result.get("files") or 0, False)
            return bool(result.get("ok"))

        await self._run(
            lambda: fileserver.offer_download(
                name=fullbackup.default_name(), size=total, producer=producer,
                emulators=[_PART_NAMES[part] for part in include], heading="DeckyEmu archive"))
        return {"ok": True, **await self._run(fileserver.status)}

    async def end_full_backup_network(self):
        """Withdraw the download, and stop the server if nothing else is moving.
        A download already under way finishes."""
        await self._run(fileserver.offer_download, "")
        status = await self._run(fileserver.status)
        if status.get("running") and not (
                status.get("uploading") or status.get("paused") or status.get("downloading")):
            return await self.stop_file_server()
        return {"ok": True}


def _picked(values):
    """A list from the panel as strings, or None for "all of it"."""
    if values is None:
        return None
    return [str(value) for value in values] if isinstance(values, (list, tuple)) else None
