"""The part of the Plugin class that signs in to somebody else's service.

Two of them, and they are the same shape: RetroAchievements, whose token turns
into the cheevos_* lines appended at launch, and SteamGridDB, whose key is what
makes artwork lookup work for anything libretro has no thumbnail for. Both ask
for a credential, validate it before storing it, and keep it in settings.

Together because the awkward parts are shared. Neither service can be reached
from Game Mode without the plugin fetching on the user's behalf, both fail in
ways that need saying precisely -- a wrong password and an unreachable host are
not the same problem -- and a key that is stored without being validated is a
feature that silently does nothing.

Mixed into `Plugin` rather than called by it -- see plugin_firmware for why.
"""

import asyncio

import appenv
import fileserver

import plugin_base

import cheevos
import sgdb
import store


class Accounts(plugin_base.PluginContext):
    """Third-party sign-in endpoints. See the module docstring."""

    async def cheevos_status(self):
        """Who is signed in, and what achievements are set to do."""
        settings = await self._run(store.get_settings)
        username = (settings.get("cheevos_username") or "").strip()
        return {
            "signed_in": bool(username and (settings.get("cheevos_token") or "").strip()),
            "username": username,
            "enabled": bool(settings.get("cheevos_enable")),
            "hardcore": bool(settings.get("cheevos_hardcore")),
            "unlock_sound": bool(settings.get("cheevos_unlock_sound", True)),
            "steam_toasts": bool(settings.get("cheevos_steam_toasts")),
            "web_key_set": bool((settings.get("cheevos_web_key") or "").strip()),
        }

    async def cheevos_sign_out(self):
        """Forget the token and the key, and stop enabling achievements.

        RetroArch's own stored login is left alone: it was not ours to begin
        with, and someone signing out of this plugin has not asked to be signed
        out of RetroArch.
        """
        await self._run(
            store.set_settings,
            {"cheevos_username": "", "cheevos_token": "", "cheevos_web_key": "",
             "cheevos_enable": False},
        )
        await self.rebuild_launchers()
        return {"ok": True}

    async def start_cheevos_setup(self):
        """Put the RetroAchievements sign-in on a phone or PC, by QR code.

        The only way to sign in: the username, the password and the web API
        key are typed or pasted there, where a keyboard is, and the browser
        is usually signed in to the site the key is copied from. The same
        server and code as a transfer, with uploads off: a sign-in form must
        not also open a writable ROM folder.
        """
        serving = await self._run(fileserver.status)
        if not serving.get("running"):
            started = await self._serve(False)
            if started.get("error"):
                return {"ok": False, "error": started["error"]}
        elif serving.get("accepts_uploads"):
            return {"ok": False, "error": "A file transfer is open. Finish that first."}
        await self._run(fileserver.offer_cheevos_setup, self._cheevos_from_phone)
        return {"ok": True, **await self._run(fileserver.status)}

    async def end_cheevos_setup(self):
        """Take the form down, and the server with it unless a file is moving."""
        await self._run(fileserver.offer_cheevos_setup, None)
        status = await self._run(fileserver.status)
        if status.get("running") and not (
            status.get("uploading") or status.get("paused")
            or status.get("downloading") or status.get("settling")
        ):
            return await self.stop_file_server()
        return {"ok": True, **await self._run(fileserver.status)}

    def _cheevos_from_phone(self, username, password, key):
        """The form's answer, on the server's thread: (ok, error)."""
        future = asyncio.run_coroutine_threadsafe(self._cheevos_sign_in(username, password, key), self.loop)
        return future.result(timeout=90)

    async def _cheevos_sign_in(self, username, password, key):
        """All three, or nothing kept: the password for RetroArch's token,
        then the key checked against the account it signed in to."""
        if not (username.strip() and password and key.strip()):
            return False, "Fill in all three."
        result = await self._run(cheevos.login, username, password)
        if not result.get("ok"):
            return False, result.get("error", "Sign-in failed.")
        ok, error = await self._run(cheevos.check_web_key, result["username"], key)
        if not ok:
            return False, error
        await self._run(
            store.set_settings,
            {
                "cheevos_username": result["username"],
                "cheevos_token": result["token"],
                "cheevos_web_key": key.strip(),
                # Signing in is only ever done in order to use it.
                "cheevos_enable": True,
            },
        )
        await self.rebuild_launchers()
        appenv.logger.info("Signed in to RetroAchievements from another device")
        return True, ""

    async def _save_validated_key(self, key: str, how: str):
        check = await self.validate_sgdb_key(key)
        if not check.get("ok"):
            return {
                "ok": False,
                "error": "That key was %s but SteamGridDB rejected it." % how,
            }
        await self._run(store.set_settings, {"sgdb_api_key": key})
        appenv.logger.info("Saved SteamGridDB key (%s)", how)
        return {"ok": True, "how": how}


    async def validate_sgdb_key(self, api_key: str):
        key = (api_key or "").strip()
        if not key:
            return {"ok": False, "error": "No API key provided."}
        game_id = await self._run(sgdb.search_game, key, "Half-Life")
        if game_id:
            return {"ok": True}
        return {"ok": False, "error": "SteamGridDB rejected that key or is unreachable."}
