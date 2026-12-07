"""Short platform names for collection titles.

libretro's database names are precise but unwieldy on a shelf header: "Nintendo -
Super Nintendo Entertainment System" is 46 characters for what everyone calls the
SNES. These are the names people actually use.

Keyed on the libretro database name, which is what cores report and what the
plugin already stores per game, so existing entries benefit without re-adding
anything.
"""

import os
import posixpath
import re
import zipfile

#: What a game filed by what runs it rather than by its system is called.
#:
#: A port is a program that plays one game, so the system the game came out on
#: describes the disc and not the thing on the shelf. A shelf of ports is the
#: answer to "what is this", the way "GameCube" is for everything else.
PORTS = "Ports"

SHORT_NAMES = {
    # Nintendo
    "Nintendo - Nintendo Entertainment System": "NES",
    "Nintendo - Family Computer Disk System": "FDS",
    "Nintendo - Super Nintendo Entertainment System": "SNES",
    "Nintendo - Nintendo 64": "N64",
    "Nintendo - Nintendo 64DD": "N64DD",
    "Nintendo - Game Boy": "Game Boy",
    "Nintendo - Game Boy Color": "GBC",
    "Nintendo - Game Boy Advance": "GBA",
    "Nintendo - Nintendo DS": "NDS",
    "Nintendo - Nintendo DSi": "DSi",
    "Nintendo - Nintendo 3DS": "3DS",
    "Nintendo - GameCube": "GameCube",
    "Nintendo - Wii": "Wii",
    "Nintendo - Virtual Boy": "Virtual Boy",
    "Nintendo - Pokemon Mini": "Pokemon mini",
    "Nintendo - Satellaview": "Satellaview",
    "Nintendo - Sufami Turbo": "Sufami Turbo",
    # Sega
    "Sega - Master System - Mark III": "Master System",
    "Sega - Mega Drive - Genesis": "Genesis",
    "Sega - Mega-CD - Sega CD": "Sega CD",
    "Sega - 32X": "32X",
    "Sega - Game Gear": "Game Gear",
    "Sega - Saturn": "Saturn",
    "Sega - Dreamcast": "Dreamcast",
    "Sega - SG-1000": "SG-1000",
    "Sega - Naomi": "Naomi",
    # Sony
    "Sony - PlayStation": "PS1",
    "Sony - PlayStation 2": "PS2",
    "Sony - PlayStation Portable": "PSP",
    "Sony - PlayStation Vita": "Vita",
    # NEC
    "NEC - PC Engine - TurboGrafx 16": "TurboGrafx-16",
    "NEC - PC Engine CD - TurboGrafx-CD": "TurboGrafx-CD",
    "NEC - PC Engine SuperGrafx": "SuperGrafx",
    "NEC - PC-98": "PC-98",
    # Atari
    "Atari - 2600": "Atari 2600",
    "Atari - 5200": "Atari 5200",
    "Atari - 7800": "Atari 7800",
    "Atari - Jaguar": "Jaguar",
    "Atari - Lynx": "Lynx",
    "Atari - ST": "Atari ST",
    # SNK
    "SNK - Neo Geo": "Neo Geo",
    "SNK - Neo Geo CD": "Neo Geo CD",
    "SNK - Neo Geo Pocket": "NGP",
    "SNK - Neo Geo Pocket Color": "NGPC",
    # Others
    "Bandai - WonderSwan": "WonderSwan",
    "Bandai - WonderSwan Color": "WonderSwan Color",
    "Commodore - Amiga": "Amiga",
    "Commodore - 64": "C64",
    "Commodore - VIC-20": "VIC-20",
    "Microsoft - MSX": "MSX",
    "Microsoft - MSX2": "MSX2",
    "The 3DO Company - 3DO": "3DO",
    "Coleco - ColecoVision": "ColecoVision",
    "Mattel - Intellivision": "Intellivision",
    "GCE - Vectrex": "Vectrex",
    "Magnavox - Odyssey2": "Odyssey 2",
    "Sharp - X68000": "X68000",
    "Sharp - X1": "Sharp X1",
    "Sinclair - ZX Spectrum": "ZX Spectrum",
    "Sinclair - ZX 81": "ZX81",
    "Amstrad - CPC": "Amstrad CPC",
    "Fairchild - Channel F": "Channel F",
    "Watara - Supervision": "Supervision",
    # Arcade and computer targets, which have no manufacturer prefix to strip.
    "MAME": "Arcade",
    "FBNeo - Arcade Games": "Arcade",
    "DOS": "DOS",
    "ScummVM": "ScummVM",
    "Cannonball": "Cannonball",
    "Dinothawr": "Dinothawr",
    "Doom": "Doom",
    "Quake": "Quake",
}


# Systems libretro has no database for, and therefore no thumbnails either.
# They still need a platform label for collection naming, and their artwork comes
# from SteamGridDB -- which covers modern titles well, so this is not much of a
# loss.
#
# The first field deliberately follows libretro's "Manufacturer - System"
# convention. These sit in the same picker as the libretro databases, and mixing
# conventions scatters a manufacturer's systems across the alphabet.
#
#   (picker label, display name, short name)
NO_LIBRETRO_PLATFORMS = (
    ("Nintendo - Switch", "Nintendo Switch", "Switch"),
    ("Nintendo - Wii U", "Nintendo Wii U", "Wii U"),
    ("Sony - PlayStation 3", "PlayStation 3", "PS3"),
    ("Sony - PlayStation 4", "PlayStation 4", "PS4"),
    ("Sony - PlayStation Vita", "PlayStation Vita", "Vita"),
    # The one arcade board here, and it is on this list for the same reason as
    # the consoles above it: libretro has no Model 3 database and no core that
    # runs one. MAME carries Model 3 drivers, but they do not play the games.
    ("Sega - Model 3", "Sega Model 3", "Model 3"),
    ("Microsoft - Xbox", "Xbox", "Xbox"),
    ("Microsoft - Xbox 360", "Xbox 360", "Xbox 360"),
    ("Microsoft - Windows", "Windows", "Windows"),
    ("Google - Android", "Android", "Android"),
)


def folder_name(database, fallback=""):
    """A directory name for a system: "Sony - PlayStation 3" -> playstation-3.

    Built from the display short name rather than invented separately, so the
    folder a game is filed into is recognisably the label shown for it
    everywhere else. Lowercase and hyphenated because these are typed by nobody
    and read on a Deck's file picker by everybody.
    """
    text = short_name(database, fallback) or fallback or ""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    # Bounded and non-empty: this becomes a path segment, and a name that
    # cannot be a directory should not get as far as being tried.
    return slug[:32]


def system_for_shelf(rom_path):
    """The system whose `folder_name` holds `rom_path`, or "".

    The reverse of filing, which names folders by `folder_name` -- not always a
    name `system_for_folder` knows ("gbc" is a shelf, not a folder people use).
    """
    shelf = posixpath.basename(posixpath.dirname(rom_path or ""))
    for database in SHORT_NAMES:
        if folder_name(database) == shelf:
            return database
    return system_for_folder(rom_path)


def display_name(database):
    """The name a list shows a system by: "Sony - PlayStation 2" -> PlayStation 2.

    One form for every system, so the libretro ones do not keep their
    "Manufacturer - " prefix beside the ones that have a display name.
    """
    for label, full, _short in NO_LIBRETRO_PLATFORMS:
        if label == database:
            return full
    return (database or "").split(" - ")[-1]


def short_name(database, fallback=""):
    """A short label for a libretro database name.

    Falls back to trimming the manufacturer prefix ("Nintendo - Wii" -> "Wii"),
    which is a reasonable answer for systems not listed above.
    """
    if database:
        if database in SHORT_NAMES:
            return SHORT_NAMES[database]
        return database.split(" - ")[-1]
    return fallback


# Extensions that name a system on their own.
#
# Only useful for a core covering more than one, which is most of them: of the
# seven cores with an info file on the device this was written against, six
# declare between two and six databases. Genesis Plus GX declares Game Gear,
# Master System, Mega-CD, Mega Drive, PICO and SG-1000, and libretro lists them
# alphabetically -- so "the core's system" is Game Gear, and every Mega Drive
# ROM run on it was filed under Game Gear unless something else spoke up.
#
# What speaks up is the file. `.md` is a Mega Drive cartridge and nothing else,
# and that is true of every entry here: a mapping is only listed when the
# extension names one system across every core that reads it.
#
# Deliberately no disc images. `.cue`, `.chd`, `.iso` and `.m3u` name a *medium*
# -- Mega-CD, Saturn, PlayStation, GameCube and PSP all arrive as one -- so an
# entry for them would be a guess wearing a fact's clothes. Those keep the
# behaviour they had, which is the core's first database.
EXTENSION_SYSTEMS = {
    # Sega
    "md": "Sega - Mega Drive - Genesis",
    "smd": "Sega - Mega Drive - Genesis",
    "gen": "Sega - Mega Drive - Genesis",
    "mdx": "Sega - Mega Drive - Genesis",
    "68k": "Sega - Mega Drive - Genesis",
    "sgd": "Sega - Mega Drive - Genesis",
    "bin": "Sega - Mega Drive - Genesis",
    "gg": "Sega - Game Gear",
    "sms": "Sega - Master System - Mark III",
    "bms": "Sega - Master System - Mark III",
    "sg": "Sega - SG-1000",
    "32x": "Sega - 32X",
    # Nintendo
    "gb": "Nintendo - Game Boy",
    "gbc": "Nintendo - Game Boy Color",
    "gba": "Nintendo - Game Boy Advance",
    "nes": "Nintendo - Nintendo Entertainment System",
    "unf": "Nintendo - Nintendo Entertainment System",
    "unif": "Nintendo - Nintendo Entertainment System",
    "fds": "Nintendo - Family Computer Disk System",
    "sfc": "Nintendo - Super Nintendo Entertainment System",
    "smc": "Nintendo - Super Nintendo Entertainment System",
    "swc": "Nintendo - Super Nintendo Entertainment System",
    "fig": "Nintendo - Super Nintendo Entertainment System",
    "bs": "Nintendo - Satellaview",
    "st": "Nintendo - Sufami Turbo",
    "n64": "Nintendo - Nintendo 64",
    "z64": "Nintendo - Nintendo 64",
    "v64": "Nintendo - Nintendo 64",
    "ndd": "Nintendo - Nintendo 64DD",
    "gcm": "Nintendo - GameCube",
    "gcz": "Nintendo - GameCube",
    "wbfs": "Nintendo - Wii",
    "wad": "Nintendo - Wii",
    # Handhelds whose two generations share a core
    "ws": "Bandai - WonderSwan",
    "wsc": "Bandai - WonderSwan Color",
    "ngp": "SNK - Neo Geo Pocket",
    "ngc": "SNK - Neo Geo Pocket Color",
    "pce": "NEC - PC Engine - TurboGrafx 16",
    "sgx": "NEC - PC Engine SuperGrafx",
    "lnx": "Atari - Lynx",
    "a78": "Atari - 7800",
}


def system_for_extension(databases, extension):
    """Which of `databases` a file extension names, or "".

    Answered only when the core itself claims the system. The table above is
    keyed on the extension alone, so `.md` maps to Mega Drive even when asked
    about DuckStation -- and DuckStation does not declare Mega Drive, so the
    answer is "" and nothing downstream changes. That guard is what lets the
    table stay a plain dict instead of a per-core one.
    """
    wanted = EXTENSION_SYSTEMS.get((extension or "").lower().lstrip("."))
    if wanted and wanted in (databases or []):
        return wanted
    return ""


#: The magic words a Nintendo disc's header carries: Wii at 0x18, GameCube at
#: 0x1C. An `.iso` is both systems' extension, so only the disc can say.
_DISC_MAGIC = ((0x18, bytes.fromhex("5d1c9ea3"), "Nintendo - Wii"),
               (0x1C, bytes.fromhex("c2339f3d"), "Nintendo - GameCube"))


# Where an Xbox disc's file system starts: 0 in an image of the game alone,
# further in for a whole-disc image of each disc generation.
_XBOX_PARTITIONS = (0, 0x18300000, 0xFD90000, 0x2080000)
_XBOX_MAGIC = b"MICROSOFT*XBOX*MEDIA"


def _xbox_disc(handle):
    """"Microsoft - Xbox" or "Microsoft - Xbox 360" for an Xbox disc, else "".

    Both consoles' discs open with the same header, so the root folder's boot
    file decides: `default.xbe` for an Xbox, `default.xex` for a 360.
    """
    for base in _XBOX_PARTITIONS:
        try:
            handle.seek(base + 0x10000)
            header = handle.read(0x20)
            if header[:20] != _XBOX_MAGIC:
                continue
            sector = int.from_bytes(header[0x14:0x18], "little")
            size = int.from_bytes(header[0x18:0x1C], "little")
            handle.seek(base + sector * 2048)
            root = handle.read(min(size, 0x10000)).lower()
        except (OSError, ValueError):
            return ""
        if b"default.xex" in root:
            return "Microsoft - Xbox 360"
        if b"default.xbe" in root:
            return "Microsoft - Xbox"
        return ""
    return ""


def disc_system(rom_path):
    """The Wii, GameCube or Xbox database a disc image names, or "".

    A plain image carries the console's magic word; an RVZ or WIA says it as
    its disc type at 0x48: 1 GameCube, 2 Wii.
    """
    try:
        with open(rom_path, "rb") as handle:
            head = handle.read(0x4C)
            xbox = "" if head[:4] in (b"RVZ\x01", b"WIA\x01") else _xbox_disc(handle)
    except OSError:
        return ""
    if head[:4] in (b"RVZ\x01", b"WIA\x01"):
        kind = int.from_bytes(head[0x48:0x4C], "big")
        return {1: "Nintendo - GameCube", 2: "Nintendo - Wii"}.get(kind, "")
    for offset, magic, system in _DISC_MAGIC:
        if head[offset:offset + 4] == magic:
            return system
    return xbox


# A Jaguar CD's boot track opens with "ATRI" over and over, ahead of "ATARI
# APPROVED DATA HEADER ATRI". Redump stores the tracks as the drive reads them,
# which for the Jaguar's data is byte-swapped -- so Primal Rage's track 30
# opens "TAIRTAIRTAIR". Either order counts.
_JAGUAR_MARKS = (b"ATRI" * 8, b"TAIR" * 8)
# How far into a track to look. Primal Rage's mark is two bytes into track 30
# and 350 KB into track 31; the first track that has it is the one that counts.
_JAGUAR_READ = 0x10000
# A disc has at most a few tracks before the data: no more are opened.
_JAGUAR_TRACKS = 4

_CUE_FILE_RE = re.compile(r'^\s*FILE\s+"?(.+?)"?\s+\w+\s*$', re.IGNORECASE)


def _cue_tracks(sheet):
    """The track files a cue names, the later session's first.

    A Jaguar CD is two sessions, the first all music and the game in the
    second, so the second is where the mark is. A sheet with no sessions is
    read from the top.
    """
    files, later = [], []
    in_later = False
    for line in sheet.splitlines():
        if line.strip().upper().startswith("REM SESSION") and not line.strip().endswith("01"):
            in_later = True
        found = _CUE_FILE_RE.match(line)
        if found:
            (later if in_later else files).append(found.group(1))
    return later + files


def _marked(head):
    return any(mark in head for mark in _JAGUAR_MARKS)


def jaguar_cd(rom_path):
    """"Atari - Jaguar" for a Jaguar CD's cue sheet, loose or zipped, else "".

    The extension says nothing -- a `.cue` with `.bin` tracks is how a
    PlayStation, Saturn, Mega-CD and PC Engine CD disc arrive too -- so
    Primal Rage was ranked behind Beetle GBA and DuckStation was offered to
    install for it. The boot track's own mark settles it.
    """
    lower = rom_path.lower()
    try:
        if lower.endswith(".cue"):
            with open(rom_path, "r", encoding="utf-8", errors="replace") as handle:
                tracks = _cue_tracks(handle.read())
            folder = os.path.dirname(rom_path)
            for name in tracks[:_JAGUAR_TRACKS]:
                track = os.path.join(folder, name)
                if os.path.isfile(track):
                    with open(track, "rb") as handle:
                        if _marked(handle.read(_JAGUAR_READ)):
                            return "Atari - Jaguar"
            return ""
        if zipfile.is_zipfile(rom_path):
            with zipfile.ZipFile(rom_path) as archive:
                members = {posixpath.basename(info.filename): info.filename
                           for info in archive.infolist() if not info.is_dir()}
                sheets = [member for name, member in members.items()
                          if name.lower().endswith(".cue")]
                if len(sheets) != 1:
                    return ""
                sheet = archive.read(sheets[0]).decode("utf-8", "replace")
                for name in _cue_tracks(sheet)[:_JAGUAR_TRACKS]:
                    member = members.get(posixpath.basename(name))
                    if member:
                        # Only the head is decompressed, not the whole track.
                        with archive.open(member) as handle:
                            if _marked(handle.read(_JAGUAR_READ)):
                                return "Atari - Jaguar"
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError):
        return ""
    return ""


# The folder a ROM sits in, when that folder names a system.
#
# This exists for the case EXTENSION_SYSTEMS deliberately refuses: disc images.
# `.chd` is claimed by eighteen cores spanning PS1, PS2, Dreamcast, PSP, Saturn
# and Mega-CD, so the extension cannot narrow it and there is nothing else in
# the file to ask. A directory called `dreamcast` is not proof, but it is the
# only evidence anywhere near the file, and it is evidence somebody typed on
# purpose.
#
# Read off a real report: within one session the same Dreamcast `.chd` was
# suggested flycast, then swanstation, then ppsspp, and a PS2 image was
# suggested flycast -- because the only input was `last_core_by_ext`, which is
# keyed on the extension alone and therefore remembers whichever *system* was
# added last. Accepting one of those wrong suggestions produces a shortcut that
# loads the core, fails on the disc and quits, which reads as "the game will
# not launch".
#
# Two naming conventions, because both are on the device: the one ES-DE and the
# setup tools around it lay down (`psx`, `gc`, `megacd`), and this plugin's own
# `folder_name()` (`ps1`, `gamecube`, `sega-cd`). A test keeps the second half
# honest rather than an import -- every database named here must round-trip
# through folder_name() back to a key in this table.
#
# Disc systems, and one arcade board. The rule is not the medium -- it is
# whether the file can answer for itself, and everything else here is listed
# because a disc image cannot. An arcade ROM set cannot either, for the opposite
# reason: `see ra_cores.is_romset`, it is matched on `zip`, and twenty-two cores
# claim that. Where the file has a better answer, the folder is not consulted.
SYSTEM_FOLDERS = {
    # Sony
    "psx": "Sony - PlayStation",
    "ps1": "Sony - PlayStation",
    "playstation": "Sony - PlayStation",
    "ps2": "Sony - PlayStation 2",
    "psp": "Sony - PlayStation Portable",
    # Sega
    "dreamcast": "Sega - Dreamcast",
    "dc": "Sega - Dreamcast",
    "saturn": "Sega - Saturn",
    "saturnjp": "Sega - Saturn",
    "segacd": "Sega - Mega-CD - Sega CD",
    "megacd": "Sega - Mega-CD - Sega CD",
    "megacdjp": "Sega - Mega-CD - Sega CD",
    "sega-cd": "Sega - Mega-CD - Sega CD",
    "model3": "Sega - Model 3",
    "model-3": "Sega - Model 3",
    "naomi": "Sega - Naomi",
    "naomigd": "Sega - Naomi",
    "naomi2": "Sega - Naomi 2",
    "naomi-2": "Sega - Naomi 2",
    "atomiswave": "Atomiswave",
    # Nintendo
    "gc": "Nintendo - GameCube",
    "gamecube": "Nintendo - GameCube",
    "ngc": "Nintendo - GameCube",
    "wii": "Nintendo - Wii",
    # NEC
    "pcenginecd": "NEC - PC Engine CD - TurboGrafx-CD",
    "tg-cd": "NEC - PC Engine CD - TurboGrafx-CD",
    "turbografx-cd": "NEC - PC Engine CD - TurboGrafx-CD",
    "pcfx": "NEC - PC-FX",
    "pc-fx": "NEC - PC-FX",
    # SNK
    "neogeocd": "SNK - Neo Geo CD",
    "neogeocdjp": "SNK - Neo Geo CD",
    "neo-geo-cd": "SNK - Neo Geo CD",
    # Everyone else
    "3do": "The 3DO Company - 3DO",
    "amigacd32": "Commodore - CD32",
    "cd32": "Commodore - CD32",
    "cdtv": "Commodore - CDTV",
    "cdimono1": "Philips - CD-i",
    "cd-i": "Philips - CD-i",
}


#: The systems whose games arrive as a ROM set rather than as a file.
#:
#: `.zip` is claimed by twenty-two libretro cores, because most of them merely
#: unpack an archive to get at the one game inside. Only these read the archive
#: *as* the cartridge, and for a ROM set they are the only honest answers -- so
#: they sort to the front, and the wrong ones stop being suggested. Amstrad CPC
#: was preselected for Daytona USA 2 before this existed.
#:
#: Not a list of emulators: a core declares its systems and this is matched
#: against those, so a new arcade core is covered without being named here.
ARCADE_SYSTEMS = frozenset((
    "MAME",
    "MAME 2000",
    "MAME 2003",
    "MAME 2003 (Midway)",
    "MAME 2003-Plus",
    "MAME 2010",
    "HBMAME",
    "FBNeo - Arcade Games",
    "Sega - Model 3",
    "Sega - Naomi",
    "Sega - Naomi 2",
    "Sega - ST-V",
    "Atomiswave",
    "SNK - Neo Geo",
))


#: Display name back to picker label, e.g. "Sega Model 3" -> "Sega - Model 3".
#:
#: A registered emulator stores the display name, because that is the one that
#: does not move when the user changes the short/long naming setting -- so the
#: label an entry was written with is not what comes back out, and matching on
#: it without this quietly matches nothing.
_FULL_TO_LABEL = {full: label for label, full, _short in NO_LIBRETRO_PLATFORMS}


def reads_rom_sets(core):
    """Whether a core or emulator takes an arcade ROM set as it stands."""
    systems = list(core.get("databases") or ())
    platform = core.get("platform_full") or core.get("platform") or ""
    if platform:
        systems.append(_FULL_TO_LABEL.get(platform, platform))
    return any(system in ARCADE_SYSTEMS for system in systems)


def system_for_folder(rom_path):
    """Which system the directory holding `rom_path` names, or "".

    posixpath rather than os.path: this is a path on the target system, and on
    Windows os.path would take a backslash as a separator and find a different
    parent -- which the test suite, which runs on both, would not notice.
    """
    parent = posixpath.basename(posixpath.dirname(rom_path or ""))
    return SYSTEM_FOLDERS.get(parent.strip().lower(), "")
