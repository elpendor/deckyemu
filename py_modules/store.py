"""Persistent settings and the registry of games this plugin has added to Steam."""

import os
import threading

import appenv

import jsonstore

SETTINGS_PATH = os.path.join(appenv.SETTINGS_DIR, "settings.json")
LIBRARY_PATH = os.path.join(appenv.SETTINGS_DIR, "library.json")
#: Every collection name this plugin has filed a game into, ever.
#:
#: Its own file rather than a key in settings.json, because it is neither a
#: setting nor derived from one: it is a record of what was done to somebody's
#: Steam library, and the only thing that can say which shelves are ours to
#: tidy away once no game names them any more.
COLLECTIONS_PATH = os.path.join(appenv.SETTINGS_DIR, "collections.json")
#: Each game's RetroAchievements game id, from its ROM's hash when added or
#: from a launch log, kept so a later run with achievements off doesn't lose
#: it. 0 when the ROM was looked up and matched no game.
RA_GAMES_PATH = os.path.join(appenv.SETTINGS_DIR, "ra_games.json")
#: Artwork slots a fill-in looked for and found nothing for, per app id, so
#: they stop counting as missing.
ART_TRIED_PATH = os.path.join(appenv.SETTINGS_DIR, "art_tried.json")
#: IGDB details per app id, for the Game Info tab. A cache: losing it costs
#: only a refetch.
GAME_INFO_PATH = os.path.join(appenv.SETTINGS_DIR, "game_info.json")
#: The last RetroAchievements list per account and game, so a game page has
#: one to show before RetroAchievements answers. A cache, like the above.
RA_PROGRESS_PATH = os.path.join(appenv.SETTINGS_DIR, "ra_progress.json")

#: How a per-system collection is named when nothing says otherwise.
#:
#: One constant because it was four literals: the default here, and a separate
#: fallback in each of the three places that read the setting -- two in the
#: backend and one in the frontend -- which had drifted to a *different* string
#: from this one. A settings file with the key missing or blank therefore
#: produced names in one format while every default said another.
DEFAULT_COLLECTION_TEMPLATE = "[{name}] {platform}"

DEFAULT_SETTINGS = {
    # SteamGridDB API key. Empty means "use libretro thumbnails only".
    "sgdb_api_key": "",
    # There was a "github_token" here, for the period when this repository was
    # private and the update check needed credentials to see its own releases.
    # It is gone rather than merely unused: a credential nothing reads is still
    # a credential sitting in a file. `forget_removed` clears it from installs
    # that stored one, and must keep doing so for as long as any device might
    # still be carrying it.
    # auto | libretro | sgdb
    "art_source": "auto",
    # RetroAchievements. Off until a login exists, because enabling it without
    # one only produces a "not logged in" notice at every launch.
    "cheevos_enable": False,
    # Hardcore disables save states, rewind, slowdown and cheats. RetroArch
    # defaults it on; this defaults it off, because switching achievements on
    # from here is not a request to lose save states.
    "cheevos_hardcore": False,
    "cheevos_unlock_sound": True,
    "cheevos_steam_toasts": False,
    "cheevos_username": "",
    # The Connect token from one login. Password-equivalent for achievements,
    # so it is stored like sgdb_api_key and never sent to the frontend.
    "cheevos_token": "",
    # The account's web API key, for reading achievement progress (see
    # cheevos.game_progress). A secret like the token, never sent to the UI.
    "cheevos_web_key": "",
    # IGDB, through a Twitch application. The secret and the token it buys are
    # secrets like the ones above; the client id alone is not.
    "igdb_client_id": "",
    "igdb_client_secret": "",
    "igdb_token": "",
    "igdb_token_expires": 0,
    # How much of RetroArch's on-screen chatter to suppress when a game starts.
    # keep | startup | all
    #
    # `all`, because a game launched from Steam should look like a game from
    # Steam. `startup` took away the load animation and left the rest -- save
    # state confirmations, shader notices, the autoconfig line -- which is a
    # frontend's chrome appearing over somebody's console game.
    #
    # The cost is real and worth knowing: RetroArch's own error text goes with
    # it, so a core that cannot find its BIOS fails quietly rather than saying
    # so on screen. What replaces it is the panel, which checks firmware before
    # the shortcut is made and says what is missing there instead.
    "hide_osd": "all",
    # Controller shortcut that opens RetroArch's menu. A key of
    # launchers.MENU_COMBOS; "off" leaves the user's own retroarch.cfg alone.
    # Defaulted on because RetroArch sets no combo of its own and the Deck never
    # sees the Guide button it would otherwise use. RetroArch cores only.
    "menu_combo": "start_select",
    # How fast RetroArch's fast forward runs. A key of
    # ra_overrides.FASTFORWARD_SPEEDS. 3x rather than RetroArch's unlimited,
    # which on a Deck is too fast to play through. RetroArch cores only.
    "fastforward_speed": "3",
    # Group added games into a Steam collection so they are findable in Big
    # Picture rather than lost among every other non-Steam shortcut.
    "add_to_collection": True,
    "collection_name": "DeckyEmu",
    # When set, each system gets its own collection: "[DeckyEmu] Nintendo 64".
    #
    # On, because a shelf per console is what the library is *for* -- one
    # collection holding every system is the pile this was meant to replace, and
    # it only gets worse the more you add. `_pin_collection_layout` keeps an
    # install that already has games on whatever it was using, since changing
    # where games are filed under somebody is not a default's job.
    "collection_per_platform": True,
    # How a per-platform collection is named. `{name}` is the collection name
    # above, `{platform}` the system. A literal \n is turned into a newline,
    # though Steam most likely renders it as a space.
    "collection_template": DEFAULT_COLLECTION_TEMPLATE,
    # short | full -- "SNES" rather than "Super Nintendo Entertainment System".
    "platform_names": "short",
    # Apply each custom emulator's fullscreen switch when launching.
    "emulator_fullscreen": True,
    # The one Steam shortcut used to open any emulator's own window.
    #
    # One rather than one per emulator, and hidden from the library. Several
    # emulators will only do certain jobs through their own UI -- installing PS3
    # firmware, importing Switch firmware -- and gamescope composites nothing
    # Steam did not launch, so a shortcut is the only door. It is also a door
    # used once and then never again, so N of them permanently in the library is
    # a poor trade for something nobody looks at twice. This one is repointed at
    # whichever emulator is being opened.
    "setup_app_id": 0,
    # Keep the transfer address the same between sessions, so a trusted device can
    # bookmark it and skip both the address and the code.
    #
    # Off by default, because it changes what the link *is*. Normally the port,
    # the token and the code are all minted per session, so nothing outlives the
    # transfer: a guest who scanned the QR once cannot come back. Remembering
    # turns the bookmarked URL into a standing credential that works whenever the
    # server is running, until it is reset. That is the right trade for your own
    # laptop and the wrong one for a house guest, so it is asked for rather than
    # assumed.
    "transfer_remember": False,
    # The port and token to reuse. Both are recorded from whatever the first
    # remembered session actually bound and minted, rather than hardcoded -- a
    # fixed port would be one more thing to collide with. Cleared by the reset,
    # which is what invalidates every bookmark at once.
    "transfer_port": 0,
    "transfer_token": "",
    # Copy save data to storage the user owns. Off until somebody asks, because
    # this is the one feature here that sends their files somewhere else.
    #
    # Switching it on is what fetches rclone -- nobody is asked to install a
    # binary to unlock a setting, the same way the motion server arrives with
    # motion. The row under Tools is a report and a way back from a removal.
    "cloud_saves": False,
    # The rclone remote and path saves are copied to, as `remote:path`. Not
    # secret and not a credential: the credentials live in rclone's own config,
    # which this never reads and the frontend never sees.
    "cloud_remote": "",
    # The remotes whose sign-in has expired or been revoked, by name: set when
    # rclone says so, cleared when a copy or a renewed sign-in works.
    "cloud_signin_lost": [],
    # Which provider account each remote is signed in to, {name: account id},
    # learned at sign-in. A second sign-in to the same account renews that
    # remote instead of adding a duplicate of it.
    "cloud_identities": {},
    # Whether a game closing copies that emulator's saves up on its own.
    #
    # On, because a cloud save nobody remembers to press is a manual backup with
    # extra steps. It costs a little of somebody's connection every time a game
    # ends, which is the argument for the switch -- it is not the argument for
    # the default, since only the saves that actually changed are sent.
    "cloud_after_play": True,
    # Whether a game starting looks for saves this Deck does not have, and asks
    # when both sides changed.
    #
    # On, and the pair to the switch above: one puts saves up when you stop
    # playing and this one brings them down before you start, which is the half
    # that makes a second device work at all. It is a switch because it is the
    # one that costs a launch a moment -- the Deck waits on an answer from a
    # provider before the game opens its saves -- and somebody on a slow
    # connection, or with one Deck and no interest in the rest, should be able
    # to say no to that without giving up the copies going up.
    "cloud_before_play": True,
    # When saves last went up, as unix seconds. Written by the copy, read by the
    # panel: an automatic thing that never says it happened is indistinguishable
    # from one that is broken.
    "cloud_last_sync": 0,
    #: Which emulators the last copy up actually covered. "Has a copy been and
    #: gone without taking this one?" was asked from timestamps before, and the
    #: answer was always yes: the record beside the saves is written a few
    #: seconds before this stamp, so every emulator looked older than the copy
    #: that had just carried it.
    "cloud_last_ids": [],
    #: And which storage that copy went to. A storage just set up has received
    #: nothing, so every emulator is "waiting" and none of it is a fault --
    #: that is what setting one up looks like. Without this the panel called a
    #: fresh storage a problem the moment one game was played.
    "cloud_last_remote": "",
    # Which launchers.FORMAT_VERSION the scripts on disk were written in, so a
    # fix to how they are generated reaches games that already exist. Written by
    # startup rather than by anyone, and declared here because this dict is what
    # says which keys settings.json has -- one key that was written and read but
    # never listed is one the allowlist below would have dropped.
    "launcher_format": 0,
    # Which emulators declared a motion server when the launchers were last
    # written, as a sorted comma-joined list of ids. A launcher names the server
    # it starts, so this set is baked into every one on disk -- and it moves
    # without a release, whenever a definition declaring DSU is imported, edited
    # or removed. `launcher_format` cannot see that; this can. Listed here for
    # the same reason as the line above: a key the allowlist does not know is a
    # key it drops.
    "motion_emulators": "",
    # Remembered so the file picker reopens where the user left off.
    "last_rom_dir": "",
    # Remembered per-system so picking a core twice in a row is one tap.
    "last_core_by_ext": {},
    # The orange dot on the plugin's Quick Access icon when a newer release
    # exists. On, because a self-distributed plugin has no other way to say so:
    # nothing else notifies about DeckyEmu's releases, so this is the only
    # notice for this
    # one.
    #
    # Off is a real preference rather than a courtesy. Steam has its own
    # notification
    # setting of its own for plugin updates, and a plugin cannot read it --
    # DeckyEmu cannot read Steam's -- so somebody who has
    # already said "do not tell me about plugin updates" would be told anyway.
    # This is the only way to answer them.
    "show_update_dot": True,
    # The dot on the plugin's switch button, pointing at the standalone
    # version: True once the button is pressed, so it never shows again.
    "standalone_offer_answered": False,
    # Which layout the added-games list uses. Off is the grouped list: every
    # system under a heading in one scroll, so what you own is visible on the
    # way past. On is one tab per system, which L1 and R1 page -- fewer presses
    # to a known system, and nothing about the others while you are there.
    #
    # Neither wins outright, which is why this is a switch rather than a
    # decision. A library of a few games spread thinly across many systems reads
    # better grouped; one with a lot of games on a few systems reads better
    # tabbed, and a tab is worth its own row only when it is full.
    "added_games_tabs": False,
}

_lock = threading.Lock()
# Its own lock, and it has to be: the library writes below remember collections
# as they go, and `_lock` is not reentrant.
_collections_lock = threading.Lock()
_game_info_lock = threading.Lock()


_read_json = jsonstore.read_json


def _write_json(path, payload):
    # `private` on every file this module writes, not only the one with the
    # secrets in it. settings.json holds the SteamGridDB key, the GitHub token
    # and the RetroAchievements Connect token, which is password-equivalent --
    # the same value launchers.write_override_config already restricts where it
    # writes it. Set unconditionally across all of them because a mode that
    # depends on what is being written is one that will be wrong the first time
    # the contents change, and library.json records where every ROM on the
    # device lives.
    jsonstore.write_json(path, payload, private=True)


def get_settings():
    with _lock:
        stored = _read_json(SETTINGS_PATH, {})
        merged = dict(DEFAULT_SETTINGS)
        if isinstance(stored, dict):
            merged.update(stored)
        return merged


def stored_keys():
    """Which settings were actually written, as opposed to merged in as defaults.

    A new setting needs to tell "this user has never seen it" apart from "this
    user chose what happens to be the default", which get_settings cannot show
    because it merges the two. That is what makes a one-time migration run once.
    """
    stored = _read_json(SETTINGS_PATH, {})
    return set(stored) if isinstance(stored, dict) else set()


#: Settings that existed once and no longer do. Cleared from the stored file on
#: startup rather than left to sit there, because the one that made this
#: necessary was a credential -- and because `get_settings` merges whatever is
#: stored over the defaults, so a key nothing declares any more is still handed
#: to every reader, including the frontend.
# steam_game_mode_always: a desktop's Steam icon opens Game Mode, which is not
# a choice -- DeckyEmu needs it (game_mode.sync). Lived for one dev build.
REMOVED_SETTINGS = ("github_token", "steam_game_mode_always", "allow_unsupported_device")


def forget_removed():
    """Drop settings that no longer exist. Returns the names actually cleared."""
    with _lock:
        stored = _read_json(SETTINGS_PATH, {})
        if not isinstance(stored, dict):
            return []
        gone = [key for key in REMOVED_SETTINGS if key in stored]
        if not gone:
            return []
        for key in gone:
            del stored[key]
        _write_json(SETTINGS_PATH, stored)
        return gone


def known_only(patch):
    """`patch` reduced to the settings that exist. Returns (kept, dropped).

    Every method on the Plugin class is callable by anything running in Steam's
    JS context, so `set_settings` is reachable with any dict at all and merges
    whatever it is given. Nothing here is privileged, but a settings file that
    accumulates keys nobody reads is one nobody can reason about later.

    It catches the ordinary case as well: a misspelt key is not an error today,
    it is written and silently never read, which looks exactly like the setting
    not working.
    """
    kept, dropped = {}, []
    for key, value in (patch or {}).items():
        if key in DEFAULT_SETTINGS:
            kept[key] = value
        else:
            dropped.append(key)
    return kept, dropped


def set_settings(patch):
    with _lock:
        stored = _read_json(SETTINGS_PATH, {})
        if not isinstance(stored, dict):
            stored = {}
        stored.update(patch or {})
        _write_json(SETTINGS_PATH, stored)
        merged = dict(DEFAULT_SETTINGS)
        merged.update(stored)
        return merged


# --------------------------------------------------------------- collections
#
# Which Steam collections this plugin made.
#
# It used to be worked out from the collection *name*: a pattern was built from
# the naming template and anything matching it was taken as ours. That reads the
# current settings to answer a question about the past, so it is wrong exactly
# when it matters. Change the template, turn per-system naming off, or rename
# the base, and every shelf made under the old naming stops matching -- becoming
# invisible to the one thing that would have cleared it away, permanently, and
# with no way for the user to say otherwise.
#
# Names rather than Steam's collection ids, and that is a real limit worth
# knowing: a collection renamed in Steam itself is no longer recognised. Ids
# would survive that, but they are only obtainable while a collection exists,
# and the case this has to answer -- an empty shelf nothing else remembers -- is
# reached long afterwards. Recording the name at least never *loses* a shelf
# that was ours, which is the failure that was actually happening.


def known_collections():
    """Every collection name this plugin has filed a game into."""
    names = _read_json(COLLECTIONS_PATH, [])
    return [name for name in names if isinstance(name, str)] if isinstance(names, list) else []


def remember_collections(names):
    """Record collections as ours. Returns the names that were new."""
    wanted = [name for name in (names or []) if isinstance(name, str) and name.strip()]
    if not wanted:
        return []
    with _collections_lock:
        known = known_collections()
        seen = set(known)
        added = [name for name in wanted if name not in seen and not seen.add(name)]
        if added:
            _write_json(COLLECTIONS_PATH, known + added)
        return added


def forget_collections(names):
    """Drop collections that no longer exist. Returns the names actually dropped.

    Called when one is deleted, so the record does not grow forever and cannot
    come to claim a shelf somebody later makes by hand under a name this plugin
    once used.
    """
    unwanted = {name for name in (names or []) if isinstance(name, str)}
    if not unwanted:
        return []
    with _collections_lock:
        known = known_collections()
        kept = [name for name in known if name not in unwanted]
        if len(kept) == len(known):
            return []
        _write_json(COLLECTIONS_PATH, kept)
        return [name for name in known if name in unwanted]


def _collections_in(entries):
    """The collection names recorded across `entries`, in order, without repeats."""
    found = []
    for entry in entries:
        name = (entry or {}).get("collection") or ""
        if name and name not in found:
            found.append(name)
    return found


def get_library():
    """Returns {str(app_id): entry} for everything this plugin has added."""
    data = _read_json(LIBRARY_PATH, {})
    return data if isinstance(data, dict) else {}


def _entry_name(entry):
    """What to call a game in a sentence about it.

    A record carries `title`; `name` is what the panel's field is called and
    what an old record might have. Reading only `name` meant every one of
    those sentences said "A game".
    """
    entry = entry or {}
    return entry.get("title") or entry.get("name") or ""


def already_added(library, rom_path):
    """The game already added for this file, or None. Never raises.

    Two kinds of match, and they are not the same claim:

    `same_file` -- the registered game runs *this path*. Certain.

    Otherwise -- a registered game runs a file with the same name somewhere
    else. Which is what sending the same ROM twice looks like: the add flow
    files a ROM into the library folder after adding it, so the copy sitting in
    the transfer folder afterwards has a different path and the same name.
    Likely, not certain -- two systems' `Frogger.zip` are different games -- so
    the panel says which of the two it found rather than merging them.

    An exact path match wins over a name match however far down the list it is,
    so the whole library is read before answering.
    """
    if not rom_path:
        return None
    try:
        target = os.path.realpath(rom_path)
    except (OSError, ValueError):
        target = rom_path
    name = os.path.basename(rom_path).lower()

    by_name = None
    for app_id, entry in (library or {}).items():
        known = (entry or {}).get("rom_path") or ""
        if not known:
            continue
        try:
            same = os.path.realpath(known) == target
        except (OSError, ValueError):
            same = known == target
        if same:
            return {
                "app_id": str(app_id),
                "name": _entry_name(entry),
                "same_file": True,
            }
        if by_name is None and os.path.basename(known).lower() == name:
            by_name = {
                "app_id": str(app_id),
                "name": _entry_name(entry),
                "same_file": False,
            }
    return by_name


def remember_game(app_id, entry):
    with _lock:
        library = _read_json(LIBRARY_PATH, {})
        if not isinstance(library, dict):
            library = {}
        library[str(app_id)] = entry
        _write_json(LIBRARY_PATH, library)
    # Outside the lock, which is not reentrant. Done here rather than at the
    # call sites because a game being recorded as filed *is* the moment the
    # collection became ours -- there is no other -- and four call sites that
    # each have to remember to say so is four chances to forget.
    remember_collections(_collections_in([entry]))


def rekey_game(old, new):
    """Move a game's record to a new app id, in one write. False if absent."""
    with _lock:
        library = _read_json(LIBRARY_PATH, {})
        if not isinstance(library, dict) or str(old) not in library:
            return False
        entry = library.pop(str(old))
        library[str(new)] = dict(entry, app_id=int(new))
        _write_json(LIBRARY_PATH, library)
        return True


def forget_game(app_id):
    with _lock:
        library = _read_json(LIBRARY_PATH, {})
        if not isinstance(library, dict):
            library = {}
        entry = library.pop(str(app_id), None)
        _write_json(LIBRARY_PATH, library)
        return entry


# Bulk forms of the three above. Each write rewrites the whole registry, so a
# caller looping over the single-game versions pays one full serialise per game
# -- and the startup backfill, adopting a previous install and recording
# collections all loop over the entire library. These do one read and one write
# however many games are involved, which also removes the window where a crash
# part-way through a loop leaves the file half updated.


def remember_games(entries):
    """Record several games at once. `entries` is {app_id: entry}."""
    if not entries:
        return 0
    with _lock:
        library = _read_json(LIBRARY_PATH, {})
        if not isinstance(library, dict):
            library = {}
        for app_id, entry in entries.items():
            library[str(app_id)] = entry
        _write_json(LIBRARY_PATH, library)
    remember_collections(_collections_in(entries.values()))
    return len(entries)


def forget_games(app_ids):
    """Drop several games at once. Returns {app_id: entry} for what was there."""
    with _lock:
        library = _read_json(LIBRARY_PATH, {})
        if not isinstance(library, dict):
            library = {}
        removed = {}
        for app_id in app_ids or []:
            entry = library.pop(str(app_id), None)
            if entry is not None:
                removed[str(app_id)] = entry
        if removed:
            _write_json(LIBRARY_PATH, library)
        return removed


def clear_library():
    """Forget every game. Returns what was there, since the caller still has to
    undo the Steam side and afterwards nothing remembers which apps those were."""
    with _lock:
        library = _read_json(LIBRARY_PATH, {})
        if not isinstance(library, dict):
            library = {}
        _write_json(LIBRARY_PATH, {})
        return library


def get_game_infos():
    """{str(app_id): details} for every game looked up on IGDB."""
    data = _read_json(GAME_INFO_PATH, {})
    return data if isinstance(data, dict) else {}


def remember_game_info(app_id, info):
    with _game_info_lock:
        data = _read_json(GAME_INFO_PATH, {})
        if not isinstance(data, dict):
            data = {}
        data[str(app_id)] = info
        _write_json(GAME_INFO_PATH, data)


def clear_game_infos():
    """Forget every lookup but the ones the user picked by hand."""
    with _game_info_lock:
        data = _read_json(GAME_INFO_PATH, {})
        kept = {k: v for k, v in (data if isinstance(data, dict) else {}).items()
                if isinstance(v, dict) and v.get("pinned")}
        _write_json(GAME_INFO_PATH, kept)


def get_art_tried():
    data = _read_json(ART_TRIED_PATH, {})
    return data if isinstance(data, dict) else {}


def remember_art_tried(app_id, slots):
    with _game_info_lock:
        data = _read_json(ART_TRIED_PATH, {})
        if not isinstance(data, dict):
            data = {}
        data[str(app_id)] = sorted(set(data.get(str(app_id), [])) | set(slots))
        _write_json(ART_TRIED_PATH, data)


def get_ra_games():
    data = _read_json(RA_GAMES_PATH, {})
    return data if isinstance(data, dict) else {}


def remember_ra_game(app_id, game_id):
    with _game_info_lock:
        data = _read_json(RA_GAMES_PATH, {})
        if not isinstance(data, dict):
            data = {}
        if data.get(str(app_id)) != game_id:
            data[str(app_id)] = game_id
            _write_json(RA_GAMES_PATH, data)


def forget_ra_game(app_id):
    with _game_info_lock:
        data = _read_json(RA_GAMES_PATH, {})
        if isinstance(data, dict) and str(app_id) in data:
            del data[str(app_id)]
            _write_json(RA_GAMES_PATH, data)


def get_ra_progress(key):
    data = _read_json(RA_PROGRESS_PATH, {})
    found = data.get(key) if isinstance(data, dict) else None
    return found if isinstance(found, dict) else None


def save_ra_progress(key, progress):
    with _game_info_lock:
        data = _read_json(RA_PROGRESS_PATH, {})
        if not isinstance(data, dict):
            data = {}
        if data.get(key) != progress:
            data[key] = progress
            _write_json(RA_PROGRESS_PATH, data)
