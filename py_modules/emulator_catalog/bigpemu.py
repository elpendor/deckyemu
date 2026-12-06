# The Jaguar is the one system with no core worth running. RetroArch's only
# option is Virtual Jaguar, whose own libretro documentation says to expect
# games that do not work at all; BigPEmu runs the entire retail library.
#
# **Installed from the author's own update feed**, which is the file BigPEmu's
# own "Check for Updates" reads -- found in the binary's strings, since it is
# documented nowhere:
#
#     BUILD_INFO 1
#     VERSION 1.221
#     Linux64 "http://.../BigPEmu_Linux64_v1221.tar.gz" "" C1B241BBFA5135CB ...
#
# A version, a download and a 64-bit FNV-1a of the file. That is more than a
# GitHub release gives us -- nothing else in this catalog can verify what it
# downloaded against a number the publisher stated -- and it means nothing here
# is a mirror, a repack, or a guess at a URL.
#
# **Going back is possible, and the list comes from the build itself.** The
# feed carries only the current version, the site has no changelog page and the
# Wayback Machine has no snapshot of either -- but `ReadMe.txt` inside every
# build holds its release notes, one heading per version, all the way back to
# 1.00. No network call, no third-party site, and it grows by itself. A
# rollback carries no checksum, since the feed states one only for the current
# build; the dialog says so.
#
# A pkgforge AppImage of this exists and is not used: it is a repack rather
# than the publisher, and its build script deletes the ReadMe that BigPEmu's
# own licence requires be distributed with it.
import json
import os

import emu_config

# **Its settings live in `~/.bigpemu_userdata`, not beside the binary.** Read
# off a Deck after a real run, and worth writing down because every other source
# says otherwise: the ReadMe gives the Windows path, and one setup tool's page
# describes a `UserData` folder next to the build, which is their own symlink
# rather than where this program looks. The EEPROM saves land there too, in
# `game<hash>_eeprom.bigpeep`.
_BIGPEMU_CONFIG = ".bigpemu_userdata/BigPEmuConfig.bigpcfg"

# The one setting that must not be left as it comes. BigPEmu has no fullscreen
# flag -- `-windowx`, `-noborder` and `-cfgpath` are the window options its
# ReadMe documents, and none of them is this -- so the config is the only
# route, which is the same position Dolphin and Azahar are in.
#
# `DisplayMode` is an index into the three modes its own string table lists, in
# this order: Borderless Window, Window, Fullscreen. A fresh run on a Deck
# writes 0; 2 was read off that ordering and then confirmed on screen.
# Steam's virtual pad as SDL names it: vendor 28de and product 11ff, at their
# places in the GUID. The two bytes before them are a checksum of the pad's
# name, which differs between machines, so only these are compared.
def _is_steam_pad(guid):
    guid = (guid or "").lower()
    return guid[8:12] == "de28" and guid[16:20] == "ff11"


def _pad_triggers(device):
    return [trigger for binding in device.get("Bindings") or []
            for trigger in binding.get("Triggers") or [] if not trigger.get("B_KB")]


def steam_pad_on_port_one(path):
    """Bind Jaguar port one to Steam's pad again when it went to another one.

    BigPEmu binds a port to one device by its id. Auto-assign only binds a pad
    it has not seen, to the first free port -- so a machine whose BigPEmu once
    met the physical pad (an 8BitDo, before Steam Input was on for every game)
    kept port one on that pad, and gave Steam's pad port two. Steam hides the
    physical pad from games, so nothing reached port one and Pitfall did
    nothing at all. Removing only the old pad left port one empty and Steam's
    pad on two: auto-assign does not move a pad it has already placed.

    So when port one has no Steam pad, every pad binding goes -- the keyboard's
    stay -- and auto-assign binds the pads again in order at the next start.
    A port one already on Steam's pad is left exactly as it is, custom
    bindings and all.
    """
    if not os.path.isfile(path):
        return False
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    if not text.strip():
        return False
    data = json.loads(text)
    inputs = (data.get("BigPEmuConfig") or {}).get("Input") or {}
    devices = [value for key, value in inputs.items()
               if key.startswith("Device") and isinstance(value, dict)]
    port_one = inputs.get("Device0")
    if not isinstance(port_one, dict):
        return False
    if any(_is_steam_pad(trigger.get("B_DevID")) for trigger in _pad_triggers(port_one)):
        return False
    if not any(_pad_triggers(device) for device in devices):
        return False
    for device in devices:
        for binding in device.get("Bindings") or []:
            binding["Triggers"] = [trigger for trigger in binding.get("Triggers") or []
                                   if trigger.get("B_KB")]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(data, indent=2))
    return True


emu_config.register_repair(_BIGPEMU_CONFIG, steam_pad_on_port_one)

_BIGPEMU_SETUP = {
    "format": emu_config.JSON_KEYS,
    "label": "fullscreen and the controller",
    # 2: Steam's pad back on port one, for a BigPEmu that bound another pad.
    "version": 2,
    # Dotted, not nested: `json-keys` addresses a nested key as "a.b.c" and
    # refuses a dict, because a section handed over as if it were a value is
    # silently skipped and then recorded as applied -- which is how shadPS4's
    # settings once wrote nothing and never ran again.
    "files": {
        _BIGPEMU_CONFIG: {
            # `default` is what makes this a change rather than a refusal: the
            # value is only replaced while it is still what BigPEmu itself
            # wrote, which a fresh run on a Deck showed is 0. Set it to
            # anything else and that is the user's choice, kept.
            "BigPEmuConfig.Video.DisplayMode": {"value": 2, "default": 0},
            # **Without this the pad does nothing at all.** BigPEmu binds
            # inputs to one device by id, and the id it stores is whichever
            # controller it met first -- which on a Deck is not the one a game
            # launched from the library is handed. Auto-assign binds whatever
            # turns up instead, and its own text says so: "Jaguar inputs will
            # be auto-assigned for any new input device with recognized
            # controller mappings". Measured: off, the pad is dead; on, port
            # one is bound at first launch and the game plays.
            "BigPEmuConfig.Input.AutoAssign": {"value": 1, "default": 0},
        },
    },
}

ENTRY = {
    "id": "bigpemu",
    "name": "BigPEmu",
    "summary": "Atari Jaguar and Jaguar CD, the whole retail library.",
    "source": {
        "kind": "url",
        "feed": "https://www.richwhitehouse.com/jaguar/build_info.txt",
        # The feed lists Win64, WinARM64, DEV-Win64, Linux64 and LinuxARM64.
        "select": "Linux64",
        # A tarball holding the program and its data folders, so everything
        # comes out and `extract` names the one to run.
        "unpack": True,
        "extract": r"^bigpemu$",
        # **Where its past builds are listed, and how to address one.** The
        # release notes inside the build name every version back to 1.00 -- the
        # author's own list, already on disk, growing with each release -- and
        # an old build's address is the version with its dots removed. The AUR's
        # PKGBUILD and other installers rely on that spelling too. Guessing it
        # is only safe because the notes say which versions exist: invented from
        # the pattern alone it produces 1.20, which was never released.
        "notes": "ReadMe.txt",
        "build_name": "https://www.richwhitehouse.com/jaguar/builds"
                      "/BigPEmu_Linux64_v{version}.tar.gz",
    },
    # Extensions come from this, and Virtual Jaguar's info file is where the
    # list is written down: j64, jag, rom, abs, cof, bin, prg, cue, cdi. The
    # core is not worth running and its metadata still is.
    "databases": ["Atari - Jaguar"],
    # The ROM path and nothing else. The flags its ReadMe documents are for
    # window placement and split-screen -- `-windowx`, `-noborder`, `-cfgpath`
    # -- and none of them is a fullscreen switch: fullscreen is a property it
    # remembers for itself, and under gamescope the window is fullscreen
    # regardless.
    "args": "{rom}",
    # No BIOS, no keys, no firmware of any kind. Unusual enough among the
    # entries here to be worth saying rather than leaving as an empty list.
    "firmware": [],
    # **Steam's on-screen keyboard, otherwise, on every launch.** The SDL
    # plugin calls `SDL_StartTextInput` at startup -- for its own menu, which
    # draws its own text entry -- and the SDL on a Deck is sdl2-compat over
    # SDL3, so that request goes out over the Wayland text-input protocol and
    # Steam raises the keyboard over the game. Saying the application
    # implements its own IME is both accurate and what stops it.
    #
    # `SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD=0` is deliberately *not*
    # here, though `vita3k` sets it. Steam Input holds the physical pad, so
    # hiding the virtual one leaves the emulator with no controller at all:
    # measured inside a launch, `SDL_NumJoysticks` returned 0, and the symptom
    # was a dead pad with every binding looking correct.
    "env": {
        "SDL_ENABLE_SCREEN_KEYBOARD": "0",
        "SDL_IME_IMPLEMENTED_UI": "1",
    },
    "setup": _BIGPEMU_SETUP,
    # Confirmed on a Deck: the ROM path alone boots the game, and Pitfall came
    # up fullscreen at the right aspect with the pad working -- which is the
    # display index above measured rather than read off a string table.
    "verified": True,
    # Both directories this install owns: the build, and the settings folder it
    # makes in the home directory.
    "data": ["deckyemu/emulators/bigpemu", ".bigpemu_userdata"],
    # The EEPROM saves and the save states, which is the whole of that folder
    # apart from the config. Jaguar games save little and save rarely, and a
    # cartridge EEPROM is the only copy there is.
    "saves": [".bigpemu_userdata"],
    # The config lives in with them, and it is not a save: its bindings name
    # one controller by device id, so a restore onto another Deck leaves the
    # pad bound to hardware that is not there. Its display settings are for
    # that Deck's screen too.
    "saves_except": ["BigPEmuConfig.bigpcfg"],
}
