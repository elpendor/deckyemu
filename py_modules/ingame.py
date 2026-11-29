"""What the in-game page does to a running RetroArch, and where it looks.

The page sits beside Steam's in-game menu (see src/OverlayPage.tsx) and acts
on RetroArch through a pipe each launcher hands it as stdin: commands written
there reach that one process and nothing on the network can. RetroArch's
network command port, the alternative, listens on every interface with no
password.

Three things RetroArch will not do, which shape everything here:

* It cannot be asked which save slot is current. Slots can only be stepped,
  and steps stop at -1 ("auto") going down, so stepping all the way down and
  then n + 1 up lands on slot n from anywhere.
* It takes one command a frame. Several in one read are dropped, and two
  steps a frame or two apart read as one held press. Steps go 100 ms apart,
  and a save is checked afterwards rather than trusted.
* It reads the fast forward speed only at launch, so a speed chosen in-game
  is for the next launch. The launcher keeps a copy of the config it started
  with, which is how the page knows what the running game got.
"""

import os
import re

import cheevos
import ra_detect
import ra_overrides

#: Slots the page offers, numbered as RetroArch numbers them.
SLOTS = 4
#: Enough steps down to reach -1 from any slot the page could have left.
FLOOR_STEPS = 12
#: Between commands: RetroArch drops what arrives in the same frame.
STEP_SECONDS = 0.1


def runtime_dir():
    return os.environ.get("XDG_RUNTIME_DIR") or "/tmp"


def pipe_path(appid):
    """The pipe the game's launcher made; the launcher names it the same way."""
    return os.path.join(runtime_dir(), "deckyemu-cmd-%d" % int(appid))


def launch_copy_path(appid):
    """The config the running game started with, copied by its launcher."""
    return os.path.join(runtime_dir(), "deckyemu-launch-%d.cfg" % int(appid))


def started(appid):
    """Whether this launch has reached RetroArch: its launcher holds the
    command pipe open from just before it starts it. Before that (a launcher
    still waiting for saves, say) a write to the pipe finds no reader."""
    try:
        fd = os.open(pipe_path(appid), os.O_WRONLY | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        return False
    os.close(fd)
    return True


def game_config_path(data_dir, launcher_path):
    """This game's own RetroArch settings, appended after the global ones so
    what is set here wins. Named after its launcher, which exists before the
    game has a Steam app id."""
    stem = os.path.splitext(os.path.basename(launcher_path or "game"))[0]
    return os.path.join(data_dir, "retroarch-games", stem + ".cfg")


def is_retroarch(entry):
    return (entry.get("core_path") or "").endswith("_libretro.so")


def _config(config_dir):
    return ra_detect.parse_cfg(os.path.join(config_dir, "retroarch.cfg")) if config_dir else {}


def states_folder(config_dir, rom_path, core_name):
    """Where RetroArch keeps this game's states, by its own settings.

    `savestate_directory` may be moved, kept beside the content, or sorted by
    content folder and by core. Getting this wrong shows empty slots and
    reports saves that worked as failed, so every one of those is followed.
    """
    config = _config(config_dir)
    if config.get("savestates_in_content_dir") == "true":
        return os.path.dirname(rom_path)
    base = config.get("savestate_directory", "default")
    if base in ("", "default"):
        base = os.path.join(config_dir, "states")
    base = os.path.expanduser(base)
    if config.get("sort_savestates_by_content_enable") == "true":
        base = os.path.join(base, os.path.basename(os.path.dirname(rom_path)))
    if config.get("sort_savestates_enable", "true") == "true" and core_name:
        base = os.path.join(base, core_name)
    return base


_STATE_PATH = re.compile(r'Redirecting save state to "(.+)\.state"')


def state_from_log(path):
    """(folder, stem) RetroArch said it saves states to, or None.

    Better than states_folder: the core folder is the name the core reports
    when it runs, which its info file does not always match.
    """
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            head = handle.read(65536)
    except OSError:
        return None
    match = _STATE_PATH.search(head)
    return os.path.split(match.group(1)) if match else None


def content_stem(rom_path):
    return os.path.splitext(os.path.basename(rom_path))[0]


def slot_path(folder, stem, slot):
    if slot == -1:
        return os.path.join(folder, stem + ".state.auto")
    return os.path.join(folder, stem + (".state" if slot == 0 else ".state%d" % slot))


def hardcore(settings, config_dir):
    """Whether RetroAchievements hardcore is on, which turns save states off.

    DeckyEmu's own setting decides when it is writing achievements into the
    launch; otherwise RetroArch's config does, whose hardcore default is on.
    """
    if cheevos.config_lines(settings):
        return bool(settings.get("cheevos_hardcore"))
    config = _config(config_dir)
    return config.get("cheevos_enable") == "true" and \
        config.get("cheevos_hardcore_mode_enable", "true") == "true"


def select_steps(slot, current=None):
    """The commands that turn RetroArch's current slot to `slot`: from
    `current` when it is known, else down to its floor first."""
    if current is None:
        return ["STATE_SLOT_MINUS"] * FLOOR_STEPS + ["STATE_SLOT_PLUS"] * (slot + 1)
    step = "STATE_SLOT_PLUS" if slot > current else "STATE_SLOT_MINUS"
    return [step] * abs(slot - current)


def save_steps(slot, current=None):
    """The commands that save into `slot`."""
    return select_steps(slot, current) + ["SAVE_STATE"]


def slot_of(path):
    """The slot a state file is, from its name; None if it is not one."""
    suffix = path.rsplit(".state", 1)[-1] if ".state" in os.path.basename(path) else None
    if suffix is None:
        return None
    if suffix == "":
        return 0
    if suffix == ".auto":
        return -1
    return int(suffix) if suffix.isdigit() else None


# A deleted slot's state and picture wait here, one per slot, so the delete
# can be taken back until something else is saved there.
DELETED = ".deckyemu-deleted"


def deleted_path(folder, stem, slot):
    return os.path.join(folder, DELETED, os.path.basename(slot_path(folder, stem, slot)))


def delete_slot(folder, stem, slot):
    """Move a slot's state and picture aside. False if it was empty."""
    path = slot_path(folder, stem, slot)
    if not os.path.exists(path):
        return False
    aside = deleted_path(folder, stem, slot)
    os.makedirs(os.path.dirname(aside), exist_ok=True)
    for extension in ("", ".png"):
        if os.path.exists(path + extension):
            os.replace(path + extension, aside + extension)
        elif os.path.exists(aside + extension):
            os.remove(aside + extension)  # an older picture would be wrong
    return True


def restore_slot(folder, stem, slot):
    """Put a deleted slot back. False if there is nothing to, or the slot
    has been saved into since."""
    path = slot_path(folder, stem, slot)
    aside = deleted_path(folder, stem, slot)
    if os.path.exists(path) or not os.path.exists(aside):
        return False
    for extension in ("", ".png"):
        if os.path.exists(aside + extension):
            os.replace(aside + extension, path + extension)
    return True


def states_of(folder, stem):
    """{path: mtime} for every state RetroArch keeps for this content."""
    found = {}
    try:
        names = os.listdir(folder)
    except OSError:
        return found
    for name in names:
        if name.startswith(stem + ".state") and not name.endswith(".png"):
            path = os.path.join(folder, name)
            found[path] = os.path.getmtime(path)
    return found


def settle_save(folder, stem, slot, aside, started):
    """After SAVE_STATE: put the new state in `slot`, whatever slot took it.

    `aside` is {path: bytes} for every state and screenshot as it was before
    the save. If RetroArch wrote another slot (a step was lost), the new state
    moves to `slot` and that slot gets its own file back. Returns the path
    written, or "" if nothing new has appeared yet.
    """
    fresh = [p for p, m in states_of(folder, stem).items() if m >= started - 1]
    if not fresh:
        return ""
    written = max(fresh, key=os.path.getmtime)
    target = slot_path(folder, stem, slot)
    if written != target:
        for extension in ("", ".png"):
            if os.path.exists(written + extension):
                os.replace(written + extension, target + extension)
            elif os.path.exists(target + extension):
                # No new screenshot: the old one would describe another moment.
                os.remove(target + extension)
            original = aside.get(written + extension)
            if original is not None:
                with open(written + extension, "wb") as handle:
                    handle.write(original)
    return written


def copy_aside(folder, stem):
    """Every state and screenshot for this content, as bytes, by path."""
    aside = {}
    try:
        names = os.listdir(folder)
    except OSError:
        return aside
    for name in names:
        if name.startswith(stem + ".state"):
            path = os.path.join(folder, name)
            with open(path, "rb") as handle:
                aside[path] = handle.read()
    return aside


def last_ratio(path):
    """The last fast forward ratio a config sets, or ""."""
    found = ""
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("fastforward_ratio"):
                    found = line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return found


def speed_of(ratio):
    """The setting's key for a ratio RetroArch was given, or ""."""
    return next((key for key, value in ra_overrides.FASTFORWARD_SPEEDS.items() if value == ratio), "")


def set_game_speed(path, speed):
    """Write this game's own speed, or remove it for "default"."""
    try:
        with open(path, encoding="utf-8") as handle:
            lines = [line for line in handle.read().splitlines()
                     if line and not line.startswith("fastforward_ratio")]
    except OSError:
        lines = []
    if speed != "default":
        lines.append('fastforward_ratio = "%s"' % ra_overrides.FASTFORWARD_SPEEDS[speed])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + ("\n" if lines else ""))


# --- achievements, as RetroArch logs them --------------------------------
#
# With achievements on, RetroArch identifies the game itself and logs it, and
# logs each unlock as it happens. Our launchers run it with --verbose into the
# game's launch log, so that is read instead of hashing the ROM again.

_IDENTIFIED = re.compile(r'\[RCHEEVOS\] Identified game: (\d+) "')
_LOADED = re.compile(r"\[RCHEEVOS\] Game \d+ loaded, hardcore (enabled|disabled)")
_COUNT = re.compile(r"\[RCHEEVOS\] You have (\d+) of (\d+) achievements unlocked")
_AWARDED = re.compile(r"\[RCHEEVOS\] Awarding achievement (\d+): (.*)$")
_USER = re.compile(r"\[RCHEEVOS\] (\S+) logged in successfully")


def cheevos_from_log(path):
    """What RetroArch said about achievements in this run's log.

    {"game_id", "loaded", "hardcore", "earned", "total", "user", "session"}, where
    `session` is [(id, title)] unlocked this run. game_id is 0 when the game
    was not identified: achievements off, a core without them, a dump no set
    matches, or RetroArch still loading.
    """
    found = {"game_id": 0, "loaded": False, "hardcore": False, "earned": 0, "total": 0, "user": "",
             "session": []}
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return found
    for line in lines:
        match = _IDENTIFIED.search(line)
        if match:
            found["game_id"] = int(match.group(1))
        match = _LOADED.search(line)
        if match:
            found["loaded"] = True
            found["hardcore"] = match.group(1) == "enabled"
        match = _COUNT.search(line)
        if match:
            found["earned"], found["total"] = int(match.group(1)), int(match.group(2))
        match = _AWARDED.search(line)
        if match:
            found["session"].append((int(match.group(1)), match.group(2).strip()))
        match = _USER.search(line)
        if match:
            found["user"] = match.group(1)
    return found


def new_unlocks(path, cursor=""):
    """Unlocks logged since `cursor`, as (cursor, [(id, title)]).

    The cursor is the log's inode and how far it was read, so a new launch,
    which starts a new log file, is read from its start. No cursor starts
    from the end: what was logged before anyone asked has been seen, or
    belongs to the last launch. Only whole lines are taken: RetroArch may be
    halfway through writing the last one.
    """
    try:
        info = os.stat(path)
    except OSError:
        return cursor, []
    if not cursor:
        return "%d:%d" % (info.st_ino, info.st_size), []
    inode, _, offset = cursor.partition(":")
    start = int(offset) if inode == str(info.st_ino) and offset.isdigit() else 0
    if start > info.st_size:
        start = 0
    with open(path, "rb") as handle:
        handle.seek(start)
        chunk = handle.read()
    whole = chunk[: chunk.rfind(b"\n") + 1]
    found = []
    for line in whole.decode("utf-8", "replace").splitlines():
        match = _AWARDED.search(line)
        if match:
            found.append((int(match.group(1)), match.group(2).strip()))
    return "%d:%d" % (info.st_ino, start + len(whole)), found
