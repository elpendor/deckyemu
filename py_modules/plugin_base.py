"""What every part of the Plugin class may assume about the rest of it.

`Plugin` is assembled from mixins -- see main.py -- and each one calls helpers
that live on the composed object rather than in its own file. That works,
because Python resolves the attribute at call time on the instance, and it left
each mixin silently depending on twelve members that nothing declared. Reading
plugin_audit.py told you it used `self._run`; nothing told you what `_run` was,
which class owned it, or that adding a thirteenth such call is a decision.

So the shared surface is written down once, here, and every mixin says it needs
it. Three things follow:

* A type checker stops reporting eighty-one attribute errors that were never
  wrong, and starts reporting the one that is -- a helper renamed on `Plugin`
  now fails at the mixins that use it, in the editor, rather than on the Deck.
* The dependency is visible. A mixin reaching for something new has to add it
  here, which is a small deliberate act rather than an invisible one.
* Nothing changes at runtime. These are declarations; the bodies live on
  `Plugin`, which supplies every one of them.

Deliberately not an ABC and deliberately not instantiable: it declares, it does
not implement. `Plugin` inherits the mixins, the mixins inherit this, and the
real methods further along the MRO satisfy it.
"""

import asyncio
from typing import Any, Awaitable, Callable, Optional


class PluginContext:
    """The members a mixin may use from the composed Plugin. See the module docstring."""

    # --- state the plugin holds ------------------------------------------
    #: The event loop the plugin runs on; used to schedule background work.
    loop: asyncio.AbstractEventLoop
    #: The detected RetroArch install, or None when there is not one. Re-read by
    #: `refresh_retroarch`, so never cache it across an await.
    _install: Optional[dict]
    #: The registered standalone emulators, as the catalog shapes them. Rebuilt
    #: by `_refresh_emulators`, and stale for the same reason `_install` is.
    _emulators: list
    #: The libretro cores found in the detected install. Rebuilt by
    #: `refresh_retroarch`, and empty when there is no RetroArch.
    _cores: list

    # --- running things --------------------------------------------------
    def _run(
        self, func: Callable[..., Any], *args: Any, **kwargs: Any
    ) -> Awaitable[Any]:
        """Run a blocking call in the executor. Every filesystem touch goes through this.

        Keyword arguments pass through, which this said nothing about for a
        while: a mixin reading only the declaration had no way to know it could
        write `self._run(f, path, create=False)` rather than a lambda.
        """
        raise NotImplementedError

    def _detach(
        self, coro: Any, event: str, *args: Any, once: bool = False
    ) -> "asyncio.Task[None]":
        """Start background work whose end the UI is waiting on `event` to hear.

        `once=True` makes it one of each by `event` and `args`: starting it
        again while it runs returns the running task and starts nothing, so a
        panel that lost its own "running" flag cannot launch a second install on
        top of the first. Opt-in, because it turns a second request into a
        no-op, which is right for an install and not something to assume of work
        that has its own way of refusing a second one.
        """
        raise NotImplementedError

    def _run_emulator_tool(
        self, emulator: dict, args: list, allow: Any = (), seconds: int = 600,
        on_line: Any = None, display: bool = False, env_overrides: Any = None,
        wrapper: Any = (),
    ) -> Awaitable[Any]:
        """Run an emulator as a command-line tool, with no window.

        Every parameter is repeated from the implementation in plugin_firmware,
        defaults included: a declaration that is merely close enough is worse
        than none, because it reads as checked. This one had drifted two
        parameters and a default behind -- `env_overrides` and `wrapper` were
        added for the config-priming run, and `seconds` said 0 here against 600
        there -- and nothing noticed, because mypy leaves the bodies of
        unannotated defs alone and every caller happened to pass `seconds`.
        """
        raise NotImplementedError

    def _watch_launches(self) -> Any:
        """Answer launchers waiting for their saves. Started as a task by _main."""
        raise NotImplementedError

    def _queue_game_details(self, app_id: int) -> None:
        """Fetch a newly added game's IGDB details in the background, one
        game at a time. Called by `plugin_shortcuts`, done in `plugin_gameinfo`.
        """
        raise NotImplementedError

    def _queue_ra_identify(self, app_id: int, fetch: bool = True) -> None:
        """Name a newly added game on RetroAchievements in the background, and
        fetch its list. Called by `plugin_shortcuts`, done in `plugin_ingame`.
        """
        raise NotImplementedError

    def _note_cloud_state(self) -> None:
        """Tell the launcher whether waiting for cloud saves is worth it.

        Declared here because startup calls it and `plugin_transfers` implements
        it -- the same arrangement every other cross-mixin call uses.
        """
        raise NotImplementedError

    @staticmethod
    def _subprocess_env() -> dict:
        """The environment a system binary needs: Steam's runtime stripped, HOME set."""
        raise NotImplementedError

    def _run_flatpak(self, argv: list) -> Awaitable[dict]:
        """Run one flatpak command to completion; `{"ok": ...}` and the reason if not."""
        raise NotImplementedError

    @classmethod
    def _parse_percent(cls, text: str) -> int:
        """The last sane percentage in a line of a program's output, or -1.

        Undeclared here until the RetroArch installer moved out, although three
        mixins were already calling it -- which is the gap this file exists to
        close, found by the one thing that looks: a mixin that had to say what
        it needed.
        """
        raise NotImplementedError

    def _refresh_emulators(self) -> Awaitable[list]:
        """Re-read the registered emulators and return them."""
        raise NotImplementedError

    def _upgrade_emulator_recipes(self) -> Awaitable[None]:
        """Carry changed catalog entries onto the emulators registered from them."""
        raise NotImplementedError

    def list_cores(self) -> Awaitable[list]:
        """The installed cores, re-scanned. What a ROM can actually be run with."""
        raise NotImplementedError

    def refresh_retroarch(self) -> Awaitable[dict]:
        """Re-detect RetroArch and its cores, and return the status.

        Anything that deletes or installs has to call this before returning: the
        detected install, the core list and the registered emulators are held on
        this object, and a caller who asks after a reset gets the state from
        before it with nothing about the answer looking stale.
        """
        raise NotImplementedError

    def _flatpak_uninstall(self, app_id: str, delete_data: bool = False) -> Awaitable[dict]:
        """Remove one flatpak for this user; `{"ok": ...}` and the reason if not."""
        raise NotImplementedError

    def uninstall_emulator(
        self, entry_id: str, delete_data: bool = False
    ) -> Awaitable[dict]:
        """Remove a catalog emulator, optionally with the data it wrote."""
        raise NotImplementedError

    def _forget_game(self, app_id: int, entry: dict) -> Awaitable[None]:
        """Delete what DeckyEmu keeps for one game besides its ROM and record."""
        raise NotImplementedError

    def _delete_game_files(self, rom_path: str) -> Awaitable[int]:
        """Delete the ROM or install DeckyEmu put on the disk for one game."""
        raise NotImplementedError

    @staticmethod
    def _stray_launchers(referenced: set) -> list:
        """Launcher scripts in our own directory that nothing in `referenced` claims."""
        raise NotImplementedError

    # --- resolving what a game is ----------------------------------------
    def _core_by_id(self, core_id: str) -> Optional[dict]:
        """The core or emulator entry behind a core id, or None."""
        raise NotImplementedError

    def _emulator_for_core_id(self, core_id: str) -> Optional[dict]:
        """The standalone emulator behind a core id, or None for a libretro core."""
        raise NotImplementedError

    @classmethod
    def _entry_platform(cls, settings: dict, core: Optional[dict], entry: Any = None) -> str:
        """The platform label for a game, which decides its collection."""
        raise NotImplementedError

    @classmethod
    def _collection_name(cls, settings: dict, platform: str) -> str:
        """The collection a game belongs in under the current settings."""
        raise NotImplementedError

    @classmethod
    def _entry_for(
        cls, settings: dict, app_id: int, title: str, rom_path: str, core_id: str,
        core: Optional[dict], launcher_path: str, system: str = "",
        previous: Optional[dict] = None,
    ) -> dict:
        """The registry record for one game. Pass `previous` to keep its fields."""
        raise NotImplementedError

    @classmethod
    def _launch_options(cls, settings: dict, entry: dict) -> dict:
        """How one game launches: its own overrides resolved over the globals."""
        raise NotImplementedError

    @staticmethod
    def _menu_combo(settings: dict) -> str:
        """The controller combo that opens RetroArch's menu."""
        raise NotImplementedError

    # --- what a picked file turns out to be -------------------------------
    @staticmethod
    def _ps3_package_state(pkg_path: str) -> dict:
        """What a PS3 .pkg is, and whether RPCS3 has already unpacked it."""
        raise NotImplementedError

    @staticmethod
    def _ps4_package_state(pkg_path: str) -> dict:
        """What a PS4 .pkg is, and whether shadPS4 already has it unpacked."""
        raise NotImplementedError

    @staticmethod
    def _vita_package_state(pkg_path: str) -> dict:
        """What a Vita .pkg is, whether it is installed, and whether its key is here."""
        raise NotImplementedError

    # --- endpoints one part calls on another ------------------------------
    def prepare_shortcut(
        self, title: str, core_id: str, rom_path: str, system: str = "",
        title_id: str = "", launch_name: str = "",
    ) -> Awaitable[dict]:
        """Write a launcher and return the fields Steam needs.

        `launch_name` is a bare filename beside the game, run in its place. Only
        a multi-disc set whose emulator cannot read a playlist uses it.
        """
        raise NotImplementedError

    def rebuild_launchers(self) -> Awaitable[dict]:
        """Rewrite every launcher script from the current settings."""
        raise NotImplementedError

    def plugin_version(self) -> Awaitable[dict]:
        """What this build is: the version, the commit CI stamped, and its notes.

        Wanted by more than the Updates tab -- a diagnostic report leads with it,
        because "which build is this" is the first question any bug report has
        to answer and the last one anybody thinks to include.
        """
        raise NotImplementedError

    # --- used across the mixins split out of main.py ----------------------
    def _romset_names(self, rom_path: str, romset: Any = None) -> Awaitable[Any]:
        """A ROM set's full title and search hint (plugin_probe.py)."""
        raise NotImplementedError

    def _download_art(self, urls: dict) -> Awaitable[dict]:
        """Fetch artwork by slot, as data URIs (plugin_probe.py)."""
        raise NotImplementedError

    def _recheck_emulator_setups(self) -> Awaitable[None]:
        """Re-apply emulator settings an emulator rewrote (plugin_startup.py)."""
        raise NotImplementedError

    @staticmethod
    def _system_for(core: Any, resolved: str = "", fallback: str = "") -> str:
        """Which of a core's systems a game is (plugin_collections.py)."""
        raise NotImplementedError

    def _share_firmware(self, core_ids: list) -> Awaitable[Any]:
        """Link firmware the given cores need (plugin_firmware.py)."""
        raise NotImplementedError

    def update_game(
        self, app_id: int, title: str, core_id: str, rom_path: str = "",
        options: Optional[dict] = None, system: str = "",
    ) -> Awaitable[dict]:
        """Change a tracked game (plugin_shortcuts.py)."""
        raise NotImplementedError
