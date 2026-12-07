"""Backing up everything DeckyEmu keeps, and putting it back.

For resetting a Deck, or moving to another. Every destination gets the same
thing: one uncompressed zip, `DeckyEmu-backup-<date>.zip`, in numbered pieces
(`.zip.001`, ...) on a drive whose format cannot hold a file over 4 GB.

What goes is chosen per part (`PARTS`). Settings carry the game list and the
artwork of those games; the cloud sync records stay, since they describe this
Deck. Cloud sign-ins are their own part, because they are login tokens.
"""

import io
import json
import os
import shutil
import socket
import struct
import subprocess
import threading
import time
import zipfile
import zlib

import appenv

import hardware
import jsonstore
import savedata
import sysenv

PREFIX = "DeckyEmu-backup-"
MANIFEST = "backup.json"
FORMAT = 1
PARTS = ("roms", "saves", "emulators", "firmware", "settings", "signins")

#: Where SteamOS mounts a card or USB drive: `/run/media/<user>/<label>`, or
#: directly under it on older builds.
MEDIA = "/run/media"
#: What is mounted where; a constant so tests can give their own.
PROC_MOUNTS = "/proc/mounts"

#: Left free on the drive, on top of what the backup writes.
_MARGIN = 64 * 1024 * 1024
_PARTIAL = ".deckyemu-tmp"

#: The piece size on a FAT drive, under its 4 GB file limit.
PIECE = 4000 * 1024 ** 2

#: Formats a drive may be mounted as. SteamOS mounts only ext4 in Game Mode, so
#: the rest -- what most USB sticks come as -- are mounted here, through udisks.
MOUNTABLE = ("vfat", "exfat", "ntfs", "ntfs3", "ext4", "btrfs")

#: How much is written before forcing it onto the drive. Without it the system
#: takes a gigabyte into memory at once and the bar runs far ahead of the drive.
_FLUSH = 32 * 1024 * 1024

#: Set by `cancel`; the copy stops at its next block.
_cancel = threading.Event()


def stay_awake(why):
    """Keep the Deck from sleeping until `release` is given what this returns.

    A logind sleep inhibitor, held by a `systemd-inhibit` that waits forever.
    None where there is none to take; the work goes ahead regardless.
    """
    try:
        return subprocess.Popen(
            ["systemd-inhibit", "--what=sleep:idle", "--mode=block", "--who=DeckyEmu",
             "--why=%s" % why, "sleep", "infinity"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as error:
        appenv.logger.warning("Could not keep the Deck awake: %s", error)
        return None


def release(held):
    if held is not None:
        held.terminate()
        try:
            held.wait(timeout=5)
        except subprocess.TimeoutExpired:
            held.kill()


class _WriteFailed(OSError):
    """Writing the backup failed, as opposed to reading one file for it."""


class Cancelled(Exception):
    """The backup was cancelled."""


def cancel():
    _cancel.set()


#: Drives this module mounted, so it unmounts those and only those.
_mounted_here: dict = {}

#: Settings files that describe this Deck rather than the install.
_SETTINGS_SKIP = ("cloudstate", "rclone.conf", "destructive.log")


def _mount_table():
    """{mount point: (device, format)} from /proc/mounts."""
    table = {}
    try:
        with open(PROC_MOUNTS, encoding="utf-8") as handle:
            for line in handle:
                parts = line.split()
                if len(parts) >= 3:
                    table[parts[1].replace("\\040", " ")] = (parts[0], parts[2])
    except OSError:
        pass
    return table


def mount_removable():
    """Mount removable drives SteamOS left alone. Returns the paths mounted."""
    try:
        listed = json.loads(subprocess.run(
            ["lsblk", "-J", "-o", "PATH,FSTYPE,MOUNTPOINT,RM,TRAN,TYPE"],
            capture_output=True, text=True, timeout=10).stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    done = []
    # lsblk nests partitions under their disk on some systems and lists them
    # flat on others (SteamOS): walk both, judging a partition by its disk.
    found = []

    def walk(entries, removable):
        for entry in entries or []:
            here = removable or bool(entry.get("rm")) or entry.get("tran") == "usb"
            found.append((entry, here))
            walk(entry.get("children"), here)

    walk(listed.get("blockdevices"), False)
    usb_disks = {entry["path"] for entry, here in found
                 if here and entry.get("type") == "disk" and entry.get("path")}
    for part, here in found:
        disk_path = (part.get("path") or "").rstrip("0123456789")
        if not (here or disk_path in usb_disks):
            continue
        if part.get("fstype") not in MOUNTABLE or part.get("mountpoint"):
            continue
        try:
            ran = subprocess.run(
                ["udisksctl", "mount", "-b", part["path"], "--no-user-interaction"],
                capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as error:
            appenv.logger.warning("Could not mount %s: %s", part.get("path"), error)
            continue
        where = ran.stdout.strip().rsplit(" at ", 1)[-1].rstrip(".")
        if ran.returncode == 0 and where:
            _mounted_here[where] = part["path"]
            done.append(where)
            appenv.logger.info("Mounted %s at %s for a backup", part["path"], where)
        else:
            appenv.logger.warning("Could not mount %s: %s", part.get("path"),
                                  (ran.stderr or ran.stdout).strip())
    return done


def _sync_folder(folder):
    """Flush a folder's entries to disk, where the system allows it."""
    try:
        handle = os.open(folder or ".", os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(handle)
    except OSError:
        pass
    finally:
        os.close(handle)


def eject(drive):
    """Unmount a USB drive, or one this module mounted, so it is safe to pull.
    (ejected, error): never claims a drive is safe that is still mounted."""
    if hasattr(os, "sync"):
        os.sync()
    device = _mounted_here.get(drive)
    if not device:
        # A USB drive mounted by someone else; an SD card stays, it may
        # hold Steam games.
        found = _mount_table().get(drive, ("", ""))[0]
        if not found.startswith("/dev/sd"):
            return False, ""
        device = found
    try:
        ran = subprocess.run(["udisksctl", "unmount", "-b", device, "--no-user-interaction"],
                             capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as error:
        return False, str(error)
    if ran.returncode != 0:
        return False, (ran.stderr or ran.stdout).strip()
    _mounted_here.pop(drive, None)
    return True, ""


def drives():
    """Removable drives mounted under /run/media, with their free space."""
    table = _mount_table()
    found = []
    roots = [MEDIA]
    try:
        roots += [os.path.join(MEDIA, name) for name in os.listdir(MEDIA)]
    except OSError:
        return []
    seen = set()
    for root in roots:
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for name in sorted(names):
            path = os.path.join(root, name)
            if path in seen or not _mounted(path):
                continue
            seen.add(path)
            try:
                usage = shutil.disk_usage(path)
            except OSError:
                continue
            found.append({"path": path, "label": name, "free": usage.free,
                          "total": usage.total,
                          "fstype": table.get(path, ("", ""))[1],
                          "backups": backups_on(path),
                          "backup_bytes": _backup_bytes(path)})
    return found


def _backup_files(drive, name):
    """The files of one backup on a drive: the zip, or its pieces."""
    stem = name[:-4] if name.endswith(".zip.001") else name
    try:
        names = os.listdir(drive)
    except OSError:
        return []
    return [os.path.join(drive, other) for other in names
            if other == stem or other.startswith(stem + ".")]


def _backup_bytes(drive):
    """Space the backups already on a drive take."""
    total = 0
    for name in backups_on(drive):
        for path in _backup_files(drive, name):
            try:
                total += os.path.getsize(path)
            except OSError:
                pass
    return total


def _remove_backups(drive, names):
    for name in names:
        for path in _backup_files(drive, name):
            try:
                os.remove(path)
            except OSError:
                pass


#: Where the kernel lists block devices, for the drives nothing has mounted.
SYS_BLOCK = "/sys/block"


def unreadable():
    """Removable drives that are attached but not mounted, by name and size.

    Usually unformatted or encrypted (a card a phone adopted), so SteamOS has
    nothing to mount. Named so the panel can say that instead of "no drive".
    """
    try:
        with open(PROC_MOUNTS, encoding="utf-8") as handle:
            mounted = handle.read()
    except OSError:
        mounted = ""
    found = []
    try:
        names = sorted(os.listdir(SYS_BLOCK))
    except OSError:
        return []
    for name in names:
        base = os.path.join(SYS_BLOCK, name)
        try:
            with open(os.path.join(base, "removable"), encoding="utf-8") as handle:
                removable = handle.read().strip() == "1"
            with open(os.path.join(base, "size"), encoding="utf-8") as handle:
                size = int(handle.read().strip() or 0) * 512
        except (OSError, ValueError):
            continue
        if not (removable or "/usb" in os.path.realpath(base)) or not size:
            continue
        if "/dev/%s" % name in mounted:
            continue
        found.append({"name": name, "size": size})
    return found


def _mounted(path):
    return os.path.ismount(path)


def _tree(root, prefix):
    """(absolute, name in the backup) for every file under `root`."""
    listed = []
    for current, _dirs, files in os.walk(root):
        for name in sorted(files):
            path = os.path.join(current, name)
            if os.path.islink(path) or not os.path.isfile(path):
                continue
            relative = os.path.relpath(path, root).replace(os.sep, "/")
            listed.append((path, "%s/%s" % (prefix, relative)))
    return listed


def _art():
    """Our games' Steam artwork: every grid image named for one of their ids."""
    library = _read_json(os.path.join(appenv.SETTINGS_DIR, "library.json"))
    ids = {str(key) for key in library}
    listed = []
    userdata = os.path.join(sysenv.steam_dir(), "userdata")
    try:
        users = os.listdir(userdata)
    except OSError:
        return []
    for user in users:
        grid = os.path.join(userdata, user, "config", "grid")
        try:
            names = os.listdir(grid)
        except OSError:
            continue
        for name in sorted(names):
            stem = name.split(".")[0]
            for suffix in ("p", "_hero", "_logo"):
                if stem.endswith(suffix):
                    stem = stem[: -len(suffix)]
                    break
            if stem in ids:
                listed.append((os.path.join(grid, name), "art/%s" % name))
    return listed


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            value = json.load(handle)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


#: The folders under `~/deckyemu` that hold games: ROMs, the PS4 games
#: DeckyEmu unpacks, and each game's patches, updates and DLC.
_GAME_TOPS = ("roms", "games", "patches", "updates-dlc")


def _installed_roots():
    """Where emulators keep the games installed into them, home-relative:
    a ROM path under one of these is a folder the emulator owns."""
    import ps3_games
    import vita_games

    return (ps3_games.GAME_ROOT, vita_games.GAMES_DIR)


def _licence_roots():
    """The licences installed games need beside them, home-relative. Small,
    and the only copy once the package they came with is gone."""
    import ps3_games
    import vita_games

    return (ps3_games.EXDATA_DIR, vita_games.LICENSE_DIR)


def _under(path, root):
    """`path` relative to `root`, or "" when it is not inside it."""
    path, root = os.path.normpath(path), os.path.normpath(root)
    return path[len(root) + 1:] if path.startswith(root + os.sep) else ""


def _one_game(key, entry):
    """(absolute, name in the backup) for every file of one game.

    Wherever it lives. Under `~/deckyemu`, by its place there; a game
    installed into an emulator, its whole title folder under `home/`, put
    back in the same place; anywhere else (another tool's library, an SD
    card), under `external/<app id>/`, which a restore files into
    `~/deckyemu/roms/<system>/`. A ROM comes with what it names or shares a
    stem with (`romshelf.companions`), and a folder game with its folder.
    """
    import romshelf

    # Absolute or nothing: normpath("") is ".", which is the whole folder
    # this runs in.
    rom = str((entry or {}).get("rom_path") or "")
    if not os.path.isabs(rom) or not os.path.exists(rom):
        return []
    rom = os.path.normpath(rom)
    home = os.path.normpath(sysenv.user_home())
    ours = os.path.normpath(sysenv.user_dir(create=False))
    found = []
    inside = _under(rom, ours)
    if inside and inside.split(os.sep)[0] in _GAME_TOPS:
        parts = inside.split(os.sep)
        if parts[0] == "games" and len(parts) >= 3:
            folder = os.path.join(ours, *parts[:3])
            found = _tree(folder, "/".join(parts[:3]))
        elif os.path.isdir(rom):
            found = _tree(rom, "/".join(parts))
        else:
            folder = os.path.dirname(rom)
            names = romshelf.companions(rom) or [os.path.basename(rom)]
            prefix = "/".join(os.path.dirname(inside).split(os.sep))
            found = [(os.path.join(folder, name), "%s/%s" % (prefix, name)) for name in names]
    else:
        for root in _installed_roots():
            title = _under(rom, os.path.join(home, *root.split("/")))
            if title:
                folder = os.path.join(home, *root.split("/"), title.split(os.sep)[0])
                found = _tree(folder, "home/%s/%s" % (root, title.split(os.sep)[0]))
                break
        else:
            folder = os.path.dirname(rom)
            names = (romshelf.companions(rom) if os.path.isfile(rom) else None) \
                or [os.path.basename(rom)]
            for name in names:
                path = os.path.join(folder, name)
                if os.path.isdir(path):
                    found += _tree(path, "external/%s/%s" % (key, name))
                else:
                    found.append((path, "external/%s/%s" % (key, name)))
    for top in ("patches", "updates-dlc"):
        found += _tree(sysenv.user_dir(top, str(key), create=False), "%s/%s" % (top, key))
    return [(path, name) for path, name in found if os.path.isfile(path)]


def game_files():
    """{app id: [(absolute, name in the backup)]} for the games on the list."""
    library = _read_json(os.path.join(appenv.SETTINGS_DIR, "library.json"))
    files = {}
    for key, entry in library.items():
        if str(key).isdigit() and isinstance(entry, dict):
            found = _one_game(key, entry)
            if found:
                files[str(key)] = found
    return files


def _rom_part(games=None):
    """(files for the ROMs part, {app id: names}) with only `games`' files,
    or every game's for None. Files in the game folders no game owns come
    unless no game is picked."""
    owned = game_files()
    picked = set(owned) if games is None else {str(game) for game in games} & set(owned)
    claimed = {name for found in owned.values() for _, name in found}
    ids = _library_ids()
    loose = [] if games is not None and not picked else [
        entry for top in _GAME_TOPS
        for entry in _tree(sysenv.user_dir(top, create=False), top)
        if entry[1] not in claimed and not _left_over(entry[1], ids)]
    files = list(loose)
    seen = set(name for _, name in loose)
    for key in sorted(picked):
        for path, name in owned[key]:
            if name not in seen:
                seen.add(name)
                files.append((path, name))
    home = sysenv.user_home()
    if any(name.startswith("home/") for name in seen):
        for root in _licence_roots():
            files += [entry for entry in _tree(os.path.join(home, *root.split("/")),
                                               "home/%s" % root) if entry[1] not in seen]
    members = {key: [name for _, name in owned[key]] for key in sorted(picked)}
    return files, members


#: The folders DeckyEmu keeps per game, each named after its app id.
_PER_GAME = ("patches", "updates-dlc")


def _library_ids():
    """The app ids whose per-game files are in use: every game's, and the
    setup shortcut's, which is ours but deliberately not on the list."""
    library = _read_json(os.path.join(appenv.SETTINGS_DIR, "library.json"))
    # An empty or unreadable list says nothing about what is in use, and
    # read as "no game" it would make every game's files leftovers.
    if not library:
        return None
    ids = {str(key) for key in library}
    setup = _read_json(os.path.join(appenv.SETTINGS_DIR, "settings.json")).get("setup_app_id")
    if setup:
        ids.add(str(setup))
    return ids


def _left_over(name, ids):
    """Whether a member is what a removed game left: its updates, DLC, ROM
    hacks or icon, under an app id no game on the list has. Not carried by a
    backup, which would only hand the next machine the same leftovers."""
    top, _, rest = name.partition("/")
    if top in _PER_GAME:
        key = rest.split("/", 1)[0]
    elif top == "icons":
        key = rest.split(".", 1)[0]
    else:
        return False
    return ids is not None and key.isdigit() and key not in ids


def leftovers():
    """[{path, title, bytes}] of what removed games left behind: a folder
    of updates and DLC or ROM hacks, or an icon, under an app id no game has.
    For the library check, which offers to delete them."""
    ids = _library_ids()
    if ids is None:
        return []
    found = []
    for top in _PER_GAME + ("icons",):
        folder = sysenv.user_dir(top, create=False)
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            if not _left_over("%s/%s" % (top, name), ids):
                continue
            path = os.path.join(folder, name)
            # A folder is named by the first file in it, which names the
            # game ("Harbor Dash v2.0.2.nsp"): the app id says nothing.
            inside = ""
            if os.path.isdir(path):
                for _root, _dirs, files in os.walk(path):
                    if files:
                        inside = sorted(files)[0]
                        break
            found.append({"path": path, "kind": top, "bytes": _size_of(path),
                          "name": inside})
    return found


def _size_of(path):
    if os.path.isfile(path):
        return os.path.getsize(path)
    total = 0
    for root, _dirs, names in os.walk(path):
        for name in names:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def delete_leftovers(paths):
    """Delete those of `paths` that are still leftovers. (deleted, bytes)."""
    still = {item["path"]: item["bytes"] for item in leftovers()}
    deleted, freed = 0, 0
    for path in paths or []:
        if path not in still:
            continue
        try:
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
        except OSError as error:
            appenv.logger.warning("Could not delete leftover %s: %s", path, error)
            continue
        deleted += 1
        freed += still[path]
    appenv.logger.info("Deleted %d leftover(s), %d bytes", deleted, freed)
    return deleted, freed


def local_games():
    """This machine's games and what each would add to a backup, for the
    backup's checklist: {games: [{id, title, platform, bytes}], other_bytes}."""
    library = _read_json(os.path.join(appenv.SETTINGS_DIR, "library.json"))
    owned = game_files()

    def size(path):
        try:
            return os.path.getsize(path)
        except OSError:
            return 0

    games = []
    for key, found in owned.items():
        entry = library.get(key) or {}
        games.append({"id": key, "title": entry.get("title") or "Game",
                      "platform": entry.get("platform") or entry.get("system") or "Other",
                      "bytes": sum(size(path) for path, _ in found)})
    games.sort(key=lambda game: (game["platform"].lower(), game["title"].lower()))
    loose, _ = _rom_part(None)
    claimed = {name for found in owned.values() for _, name in found}
    other = sum(size(path) for path, name in loose if name not in claimed)
    return {"games": games, "other_bytes": other}


def plan(include, games=None):
    """{part: [(absolute, name in the backup)]} for the parts asked for,
    with only `games`' ROMs (None is all of them)."""
    planned = {}
    # Some games picked: only the emulators they start in, and their saves.
    library = _read_json(os.path.join(appenv.SETTINGS_DIR, "library.json"))
    used = _emulators_for(library, games)
    saved = _save_sources_for(library, games)
    if "roms" in include:
        planned["roms"] = _rom_part(games)[0]
    if "firmware" in include:
        planned["firmware"] = _tree(sysenv.user_dir("firmware", create=False), "firmware")
        sent = {name for _, name in planned["firmware"]}
        planned["firmware"] += [entry for entry in _installed_firmware()
                                if entry[1] not in sent]
    if "emulators" in include:
        planned["emulators"] = [entry for entry in _tree(
            sysenv.user_dir("emulators", create=False), "emulators")
            if used is None or entry[1].split("/")[1] in used]
    if "saves" in include:
        files = []
        for source in savedata._all_sources():
            if saved is not None and source["id"] not in saved:
                continue
            skip = savedata._SKIP_TOP if source["whole"] else ()
            only = source.get("only") or {}
            for (label, path), (segment, _) in zip(source["roots"],
                                                   savedata.roots_of(source)):
                for absolute, relative in savedata._walk(
                        path, skip, source.get("except", ()), only.get(label, ())):
                    files.append((absolute, "saves/%s/%s/%s" % (
                        source["id"], segment, relative)))
        planned["saves"] = files
    if "settings" in include:
        files = []
        try:
            names = sorted(os.listdir(appenv.SETTINGS_DIR))
        except OSError:
            names = []
        for name in names:
            path = os.path.join(appenv.SETTINGS_DIR, name)
            if name in _SETTINGS_SKIP or not os.path.isfile(path):
                continue
            files.append((path, "settings/%s" % name))
        # Imported definitions, so the saves of those emulators have a place.
        imported = os.path.join(appenv.SETTINGS_DIR, "emulators.d")
        ids = _library_ids()
        planned["settings"] = (files + _tree(imported, "settings/emulators.d") + _art()
                               + [entry for entry in _tree(sysenv.user_dir("icons", create=False),
                                                           "icons")
                                  if not _left_over(entry[1], ids)])
    if "signins" in include:
        conf = os.path.join(appenv.SETTINGS_DIR, "rclone.conf")
        planned["signins"] = [(conf, "signins/rclone.conf")] if os.path.isfile(conf) else []
    return planned


def sizes():
    """{part: {files, bytes}} for the checklist, measured now."""
    measured = {}
    for part, files in plan(PARTS).items():
        total = 0
        for path, _ in files:
            try:
                total += os.path.getsize(path)
            except OSError:
                pass
        measured[part] = {"files": len(files), "bytes": total}
    return measured


def backups_on(drive):
    """The backups on a drive, newest first, by the name of their first file."""
    try:
        names = os.listdir(drive)
    except OSError:
        return []
    return sorted((name for name in names if name.startswith(PREFIX)
                   and (name.endswith(".zip") or name.endswith(".zip.001"))), reverse=True)


class _Pieces(io.RawIOBase):
    """Where a zip is written: one file, or numbered pieces of `size` bytes.

    Each file is written under a temporary name and renamed once the zip is
    complete, so a backup cut short leaves nothing that looks finished.
    """

    def __init__(self, base, size, moved):
        super().__init__()
        self.base, self.size, self.moved = base, size, moved
        self.names, self.pos, self.unsynced = [], 0, 0
        self.handle = None
        self._next()

    def _next(self):
        if self.handle:
            self._sync()
            self.handle.close()
        name = "%s.%03d" % (self.base, len(self.names) + 1) if self.size else self.base
        self.names.append(name)
        self.handle = open(name + _PARTIAL, "wb")
        self.used = 0

    def _sync(self):
        self.handle.flush()
        getattr(os, "fdatasync", os.fsync)(self.handle.fileno())
        self.unsynced = 0

    def writable(self):
        return True

    def tell(self):
        return self.pos

    def write(self, data):
        if _cancel.is_set():
            raise Cancelled()
        try:
            self._write(memoryview(data))
        except OSError as error:
            raise _WriteFailed(error.errno, str(error)) from error
        self.pos += len(data)
        if self.moved:
            self.moved(len(data))
        return len(data)

    def _write(self, view):
        while view:
            room = (self.size - self.used) if self.size else len(view)
            if room <= 0:
                self._next()
                continue
            chunk = view[:room]
            self.handle.write(chunk)
            self.used += len(chunk)
            self.unsynced += len(chunk)
            view = view[len(chunk):]
            if self.unsynced >= _FLUSH:
                self._sync()

    def finish(self):
        self._sync()
        self.handle.close()
        for name in self.names:
            os.replace(name + _PARTIAL, name)
        # The renames and sizes live in the folder: flush it too, or a drive
        # pulled now keeps the data under empty, zero-length names.
        _sync_folder(os.path.dirname(self.names[0]) if self.names else "")
        if hasattr(os, "sync"):
            os.sync()

    def abandon(self):
        if self.handle and not self.handle.closed:
            self.handle.close()
        for name in self.names:
            try:
                os.remove(name + _PARTIAL)
            except OSError:
                pass


def _stored(bundle, absolute, name):
    """Add one file uncompressed, its time also stored in UTC (see savedata)."""
    info = zipfile.ZipInfo.from_file(absolute, name)
    info.compress_type = zipfile.ZIP_STORED
    info.extra = struct.pack("<HHBl", 0x5455, 5, 1, int(os.stat(absolute).st_mtime))
    with open(absolute, "rb") as reading, \
            bundle.open(info, "w", force_zip64=info.file_size > 2 ** 31) as writing:
        shutil.copyfileobj(reading, writing, _FLUSH)


def _drive_ok(drive):
    return any(one["path"] == drive for one in drives())


def write(destination, include, progress=None, split=False, games=None):
    """Write a backup zip of the parts asked for, at `destination`.

    `split` writes it as pieces of `PIECE` bytes. Returns what happened;
    `progress` is called with (text, percent).
    """
    include = [part for part in include if part in PARTS]
    if not include:
        return {"ok": False, "error": "Nothing was chosen."}
    entries, total = _entries(include, games)
    folder = os.path.dirname(destination)
    free = shutil.disk_usage(folder).free
    if total + _MARGIN > free:
        return {"ok": False, "error": "Not enough room: needs %.1f GB, %.1f GB free."
                % (total / 1e9, free / 1e9)}

    out = _Pieces(destination, PIECE if split else 0, _mover(total, progress))
    result = _fill(out, include, entries, total, progress, games)
    if result.get("ok"):
        appenv.logger.info("Backup written to %s: %d file(s), %d bytes, %d skipped",
                           destination, result["files"], total, result["skipped"])
        result["names"] = [os.path.basename(n) for n in out.names]
    return result


def _entries(include, games=None):
    """(files to carry, their total size) for the parts asked for."""
    entries = [entry for files in plan(include, games).values() for entry in files]
    total = 0
    for path, _ in entries:
        try:
            total += os.path.getsize(path)
        except OSError:
            pass
    return entries, total


def _mover(total, progress):
    """A callback counting bytes written, reporting speed and time left."""
    done = [0]
    started = time.monotonic()
    said = [0.0]

    def moved(count):
        done[0] += count
        now = time.monotonic()
        if not progress or now - said[0] < 1:
            return
        said[0] = now
        rate = done[0] / max(now - started, 0.001)
        left = (total - done[0]) / max(rate, 1)
        progress("%.1f MB/s · %s left" % (
            rate / 1e6, "about %d min" % (left // 60 + 1) if left >= 60 else "under a minute"),
            min(99, done[0] * 100 // max(total, 1)))

    return moved


def _fill(out, include, entries, total, progress, games=None):
    """Write the zip into `out` (_Pieces or _Sink). Returns what happened.

    The manifest names each game's files, so a restore can offer them game by
    game and file one kept outside `~/deckyemu` where it belongs.
    """
    _cancel.clear()
    skipped = 0
    written = {name for _, name in entries}
    members = {key: [name for name in names if name in written]
               for key, names in _rom_part(games)[1].items()} if "roms" in include else {}
    try:
        with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED, allowZip64=True) as bundle:
            bundle.writestr(MANIFEST, json.dumps({
                "format": FORMAT, "created": int(time.time()), "deck": socket.gethostname(),
                "home": sysenv.user_home(),
                "version": appenv.VERSION, "parts": sorted(include),
                "files": len(entries), "bytes": total,
                "games": {key: names for key, names in members.items() if names}}, indent=2))
            for path, name in entries:
                try:
                    _stored(bundle, path, name)
                except _WriteFailed:
                    raise
                except OSError as error:
                    appenv.logger.warning("Backup skipped %s: %s", path, error)
                    skipped += 1
        out.finish()
    except Cancelled:
        out.abandon()
        return {"ok": False, "cancelled": True, "error": "Cancelled."}
    except OSError as error:
        out.abandon()
        return {"ok": False, "error": "The archive could not be written: %s" % error}
    if progress:
        progress("Done", 100)
    return {"ok": True, "files": len(entries) - skipped, "bytes": total, "skipped": skipped}


def backup(drive, include, progress=None, replace_first=False, games=None):
    """Back up to a drive, replacing the backup already there once this one
    is complete, or before it starts with `replace_first` (no room for two)."""
    if not _drive_ok(drive):
        return {"ok": False, "error": "That drive is not connected."}
    older = backups_on(drive)
    stamp = time.strftime(PREFIX + "%Y%m%d-%H%M%S")
    name, nth = stamp + ".zip", 2
    while any(old.startswith(name) for old in older):
        name, nth = "%s-%d.zip" % (stamp, nth), nth + 1
    if replace_first:
        _remove_backups(drive, older)
        older = []
    split = _mount_table().get(drive, ("", ""))[1] == "vfat"
    result = write(os.path.join(drive, name), include, progress, split, games)
    if result.get("ok"):
        _remove_backups(drive, older)
    return result


# ---------------------------------------------------------------- restoring


class _Joined(io.RawIOBase):
    """A backup's pieces read as one file, so zipfile can open them."""

    def __init__(self, paths):
        super().__init__()
        self.paths = paths
        self.sizes = [os.path.getsize(path) for path in paths]
        self.total = sum(self.sizes)
        self.pos = 0
        self.handles: dict = {}

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = {0: offset, 1: self.pos + offset, 2: self.total + offset}[whence]
        return self.pos

    def readinto(self, buffer):
        start, filled = 0, 0
        for index, size in enumerate(self.sizes):
            if self.pos < start + size and filled < len(buffer):
                handle = self.handles.get(index) or open(self.paths[index], "rb")
                self.handles[index] = handle
                handle.seek(self.pos - start)
                chunk = handle.read(min(len(buffer) - filled, start + size - self.pos))
                buffer[filled:filled + len(chunk)] = chunk
                filled += len(chunk)
                self.pos += len(chunk)
            start += size
        return filled

    def close(self):
        for handle in self.handles.values():
            handle.close()
        super().close()


def open_backup(path):
    """A backup as a ZipFile, from a single zip or the first of its pieces,
    or another device's files, read live ("live:<id>", `livetransfer`)."""
    if path.startswith("live:"):
        import livetransfer

        return livetransfer.RemoteBundle(path)
    if path.endswith(".001"):
        stem = os.path.basename(path)[:-4]
        folder = os.path.dirname(path)
        pieces = sorted(name for name in os.listdir(folder)
                        if name.startswith(stem + ".") and name[len(stem) + 1:].isdigit())
        return zipfile.ZipFile(_Joined([os.path.join(folder, name) for name in pieces]))
    return zipfile.ZipFile(path)


def _manifest(bundle):
    try:
        manifest = json.loads(bundle.read(MANIFEST))
    except (KeyError, ValueError):
        return None
    return manifest if isinstance(manifest, dict) and manifest.get("format") == FORMAT else None


def describe(path):
    """What a backup holds: its manifest, or an error."""
    try:
        with open_backup(path) as bundle:
            manifest = _manifest(bundle)
    except (OSError, zipfile.BadZipFile, ValueError) as error:
        return {"ok": False, "error": "This archive can't be read: %s" % error}
    if not manifest:
        return {"ok": False, "error": "This isn't a DeckyEmu archive this version can read."}
    return {"ok": True, **manifest}


def _mtime(info):
    """A member's time: the UTC field when present, else the zip's own."""
    extra = info.extra
    while len(extra) >= 4:
        kind, size = struct.unpack("<HH", extra[:4])
        if kind == 0x5455 and size >= 5 and extra[4] & 1:
            return struct.unpack("<l", extra[5:9])[0]
        extra = extra[4 + size:]
    return time.mktime(info.date_time + (0, 0, -1))


#: Folders under `~/deckyemu` a backup carries, as they are.
_USER_FOLDERS = ("roms", "games", "patches", "updates-dlc", "firmware", "emulators", "icons")

#: Where restored artwork waits for the games to be added back to Steam.
ART_DIR = os.path.join(appenv.DATA_DIR, "restored-art")


def _destinations(bundle, saves, allowed=None, external=None):
    """([(member, local path)], [members with no place here]).

    Everything but saves, or only saves: those are placed once the restored
    settings have brought back the emulators they belong to. With
    A file `saves_machine` names is never placed: it is the screen, pad or
    renderer of the machine that made the backup. It stays in the archive, and
    this machine keeps its own, or has the emulator write one. A Deck's
    Dolphin pads placed on a PC bound a pad that was not there, and two Decks,
    or the same one before a reset, differ in screen, dock and controller too.
    With `allowed`, only those members (`_selection`).
    """
    landing = {}
    under: dict = {}
    members = [info for info in bundle.infolist()
               if not info.is_dir() and info.filename != MANIFEST
               and info.filename.startswith("saves/") == saves
               and (allowed is None or info.filename in allowed)]
    if saves:
        for source in savedata._all_sources(True, anywhere=True):
            for segment, root in savedata.roots_of(source):
                landing[(source["id"], segment)] = (source, root)
        for info in members:
            parts = info.filename.split("/")
            if len(parts) >= 4:
                under.setdefault((parts[1], parts[2]), []).append("/".join(parts[3:]))

    placed = []
    nowhere = []
    for info in members:
        top, _, rest = info.filename.partition("/")
        target = ""
        if top in _USER_FOLDERS:
            target = savedata._safe_member(sysenv.user_dir(top, create=False), rest)
        elif top == "settings" and rest.startswith("emulators.d/"):
            target = savedata._safe_member(appenv.SETTINGS_DIR, rest)
        elif top == "settings" and "/" not in rest and rest not in _SETTINGS_SKIP:
            target = os.path.join(appenv.SETTINGS_DIR, rest)
        elif top == "signins" and rest == "rclone.conf":
            target = os.path.join(appenv.SETTINGS_DIR, "rclone.conf")
        elif top == "art" and rest and "/" not in rest:
            target = os.path.join(ART_DIR, rest)
        elif top == "home" and any(rest.startswith(root + "/")
                                   for root in _installed_roots() + _licence_roots()):
            # An installed game or its licence, where its emulator looks.
            target = savedata._safe_member(os.path.normpath(sysenv.user_home()), rest)
        elif top == "external":
            key, _, inside = rest.partition("/")
            folder = (external or {}).get(key)
            if folder and inside:
                target = savedata._safe_member(folder, inside)
        elif top == "saves":
            emulator, _, more = rest.partition("/")
            segment, _, inside = more.partition("/")
            hit = landing.get((emulator, segment))
            if hit and inside:
                source, root = hit
                one = savedata.file_root(root, source) or under[(emulator, segment)] == [segment]
                target = savedata._safe_member(os.path.dirname(root) if one else root, inside)
                if savedata.kept_here(source, inside):
                    continue
        if target:
            placed.append((info, target))
        else:
            appenv.logger.warning("Restore has no place for %s", info.filename)
            nowhere.append(info.filename)
    return placed, nowhere


def _old_home(manifest, bundle):
    """The home folder the backup was made in, or "" when it cannot be told.

    The manifest says since it carried `home`. An older backup is read from its
    launchers: each sits in the launcher folder, which is the same distance
    below home on every machine.
    """
    said = manifest.get("home")
    if isinstance(said, str) and said.startswith("/"):
        return os.path.normpath(said)
    home = os.path.normpath(sysenv.user_home())
    below = os.path.relpath(os.path.join(appenv.DATA_DIR, "launchers"), home)
    if below.startswith(".."):
        return ""
    try:
        library = json.loads(bundle.read("settings/library.json"))
    except (KeyError, ValueError):
        return ""
    found = set()
    for entry in library.values() if isinstance(library, dict) else ():
        folder = os.path.dirname(str((entry or {}).get("launcher_path") or ""))
        tail = os.sep + below
        if folder.startswith("/") and folder.endswith(tail):
            found.add(folder[:-len(tail)])
    return found.pop() if len(found) == 1 else ""


def _swap_home(value, old, new):
    """`value` with every string under `old` moved under `new`."""
    if isinstance(value, str):
        if value == old:
            return new
        if value.startswith(old + "/"):
            return new + value[len(old):]
        return value
    if isinstance(value, list):
        return [_swap_home(one, old, new) for one in value]
    if isinstance(value, dict):
        return {key: _swap_home(one, old, new) for key, one in value.items()}
    return value


def _rehome(targets, old):
    """Point the restored settings at this machine's home instead of `old`.

    **A backup from a Deck keeps `/home/deck` in every path it recorded**, and a
    desktop's home is the user's own name. The ROMs land under this home, while
    the game list, the launchers and the emulators kept pointing at the other
    one, so every game was missing its ROM. Returns how many files changed.
    """
    new = os.path.normpath(sysenv.user_home())
    if not old or old == new:
        return 0
    settings = os.path.normpath(appenv.SETTINGS_DIR) + os.sep
    changed = 0
    for target in targets:
        if not (target.endswith(".json") and os.path.normpath(target).startswith(settings)):
            continue
        try:
            with open(target, encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError):
            continue
        moved = _swap_home(payload, old, new)
        if moved == payload:
            continue
        try:
            jsonstore.write_json(target, moved, private=True)
            changed += 1
        except OSError as error:
            appenv.logger.warning("Could not move %s to this home: %s", target, error)
    if changed:
        appenv.logger.info("Restore moved paths from %s to %s in %d file(s)", old, new, changed)
    return changed


#: Settings whose answer on this machine wins a merge: preferences, which say
#: how this machine is used, rather than records of what is on it.
_HERE_WINS = ("settings.json",)


#: Settings that describe this machine rather than the user's choices, kept as
#: they are here by every restore, merge or not. `setup_app_id` is the hidden
#: shortcut DeckyEmu opens emulators through: the Deck's id named no app on a
#: desktop, so the desktop's own setup shortcut read as an unknown shortcut.
#: The rest record what this machine's launchers, link and cloud copies are,
#: as `_SETTINGS_SKIP` does for whole files.
_MACHINE_KEYS = ("setup_app_id", "launcher_format", "transfer_port", "transfer_token",
                 "cloud_last_sync", "cloud_last_ids", "cloud_last_remote")


def _keep_machine_keys(before, target):
    """Put this machine's `_MACHINE_KEYS` back into the restored settings."""
    try:
        with open(target, encoding="utf-8") as handle:
            restored = json.load(handle)
    except (OSError, ValueError):
        return
    if not isinstance(restored, dict):
        return
    here = before if isinstance(before, dict) else {}
    kept = {key: value for key, value in restored.items() if key not in _MACHINE_KEYS}
    kept.update({key: here[key] for key in _MACHINE_KEYS if key in here})
    if kept != restored:
        try:
            jsonstore.write_json(target, kept, private=True)
        except OSError as error:
            appenv.logger.warning("Could not keep this machine's settings: %s", error)


def _merged(here, there, here_wins=False):
    """`there` (the backup's) and `here` together, neither losing an entry.

    A dict keeps every key of both, and the backup's value where both have one
    (this machine's, with `here_wins`). A list keeps the backup's items and adds
    this machine's that it lacks, matched by `id` when the items carry one.
    Anything else is the backup's.
    """
    if isinstance(here, dict) and isinstance(there, dict):
        return dict(there, **here) if here_wins else dict(here, **there)
    if isinstance(here, list) and isinstance(there, list):
        def key(item):
            return ("id", item.get("id")) if isinstance(item, dict) and "id" in item \
                else ("item", json.dumps(item, sort_keys=True))
        seen = {key(item) for item in there}
        return there + [item for item in here if key(item) not in seen]
    return there


def _settings_now(targets):
    """{target: what it holds now}, for the settings JSON a restore will write."""
    settings = os.path.normpath(appenv.SETTINGS_DIR) + os.sep
    held = {}
    for target in targets:
        if not (target.endswith(".json") and os.path.normpath(target).startswith(settings)):
            continue
        try:
            with open(target, encoding="utf-8") as handle:
                held[target] = json.load(handle)
        except (OSError, ValueError):
            continue
    return held


def _same_game(entry, others):
    """Whether `entry` is one of `others` by its ROM or its launcher."""
    for field in ("rom_path", "launcher_path"):
        value = str((entry or {}).get(field) or "")
        if value and any(str((one or {}).get(field) or "") == value for one in others):
            return True
    return False


def _merge_settings(before):
    """Put back what this machine held beside what the restore wrote.

    A game here and in the backup under another app id -- the same ROM, added
    on both machines -- is kept once, as the backup's: re-adding it reuses
    this machine's shortcut, which runs the same launcher. Returns how many of
    this machine's games were kept.
    """
    kept = 0
    for target, here in before.items():
        try:
            with open(target, encoding="utf-8") as handle:
                there = json.load(handle)
        except (OSError, ValueError):
            there = None
        if there is None:
            merged = here
        else:
            if os.path.basename(target) == "library.json" and isinstance(here, dict) \
                    and isinstance(there, dict):
                here = {key: entry for key, entry in here.items()
                        if key in there or not _same_game(entry, there.values())}
                kept = sum(1 for key in here if key not in there)
            merged = _merged(here, there, os.path.basename(target) in _HERE_WINS)
        try:
            jsonstore.write_json(target, merged, private=True)
        except OSError as error:
            appenv.logger.warning("Could not merge %s: %s", target, error)
    return kept


def _theirs(path, parts=None, games=None):
    """The backup's game list, its paths moved to this home, or None.

    As a restore of `parts` and `games` would write it: without the games
    not picked, and None when the settings, which carry it, are not restored.
    """
    if parts is not None and "settings" not in parts:
        return None
    try:
        with open_backup(path) as bundle:
            manifest = _manifest(bundle) or {}
            try:
                theirs = json.loads(bundle.read("settings/library.json"))
            except KeyError:
                theirs = {}
            old = _old_home(manifest, bundle)
            dropped = _selection(bundle, manifest, parts, games)[1]
    except (OSError, zipfile.BadZipFile, ValueError):
        return None
    if not isinstance(theirs, dict):
        return None
    theirs = {key: entry for key, entry in theirs.items() if str(key) not in dropped}
    return _swap_home(theirs, old, os.path.normpath(sysenv.user_home())) if old else theirs


def only_here(path, parts=None, games=None):
    """How many games on this machine a backup does not have: what a merge
    would keep and a full replace would drop. 0 when it cannot be read."""
    import store

    library = store.get_library()
    theirs = _theirs(path, parts, games)
    if not library or theirs is None:
        return 0
    return sum(1 for key, entry in library.items()
               if key not in theirs and not _same_game(entry, theirs.values()))


def leaving(path, merge, parts=None, games=None):
    """This machine's games a restore of `path` will no longer list, and whose
    Steam shortcut nothing will reuse: [{app_id, entry, delete_rom}].

    Replacing drops every game the backup does not have. Merging drops only a
    game the backup has under another app id (`_merge_settings`). Either way a
    game whose launcher a listed game also runs is not here: re-adding that one
    reuses its shortcut. `delete_rom` is False when a listed game uses the
    same ROM.
    """
    import store

    library = store.get_library()
    theirs = _theirs(path, parts, games)
    if not library or theirs is None:
        return []
    staying = list(theirs.values())
    if merge:
        staying += [entry for key, entry in library.items()
                    if key not in theirs and not _same_game(entry, theirs.values())]
    out = []
    for key, entry in library.items():
        if key in theirs or not str(key).isdigit():
            continue
        if merge and not _same_game(entry, theirs.values()):
            continue
        launcher = str((entry or {}).get("launcher_path") or "")
        if launcher and any(str((one or {}).get("launcher_path") or "") == launcher
                            for one in staying):
            continue
        rom = str((entry or {}).get("rom_path") or "")
        used = bool(rom) and any(str((one or {}).get("rom_path") or "") == rom
                                 for one in staying)
        # Kept as the backup's game: its updates and DLC go with it.
        becomes = next((other for other, one in theirs.items()
                        if _same_game(entry, [one]) and str(other).isdigit()),
                       None) if merge else None
        out.append({"app_id": int(key), "entry": entry, "delete_rom": not used,
                    "becomes": int(becomes) if becomes else None})
    return out


#: The part each top folder of a backup belongs to, for restoring some parts.
_PART_OF = {"roms": "roms", "games": "roms", "home": "roms", "external": "roms",
            "patches": "roms", "updates-dlc": "roms",
            "firmware": "firmware", "emulators": "emulators", "saves": "saves",
            "settings": "settings", "art": "settings", "icons": "settings",
            "signins": "signins"}

#: Sheets that name a game's other files: an `.m3u` its discs, a `.cue` and a
#: `.gdi` their tracks. Restoring the sheet without them restores nothing
#: that runs.
_SHEETS = ("m3u", "cue", "gdi")


def _part(name):
    return _PART_OF.get(name.partition("/")[0], "")


def _sheet_names(text, extension):
    """The file names a disc sheet lists, as written in it."""
    names = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if extension == "m3u":
            names.append(line)
        elif extension == "cue":
            if line.upper().startswith("FILE "):
                rest = line[5:].strip()
                if rest.startswith('"'):
                    names.append(rest[1:].split('"', 1)[0])
                else:
                    names.append(rest.rsplit(" ", 1)[0])
        elif extension == "gdi":
            fields = line.split('"')
            if len(fields) >= 3:
                names.append(fields[1])
            elif len(line.split()) >= 5:
                names.append(line.split()[4])
    return names


def _in_backup(rom_path, old):
    """Where a game's ROM sits in a backup ("roms/nes/x.zip"), or "".

    Only what was under the other machine's `~/deckyemu` travels; a game whose
    files an emulator keeps (an installed PS3 or Vita game) has none here.
    """
    rom_path = os.path.normpath(str(rom_path or ""))
    marker = os.sep + sysenv.USER_DIR_NAME + os.sep
    if old:
        base = os.path.join(old, sysenv.USER_DIR_NAME) + os.sep
        return rom_path[len(base):] if rom_path.startswith(base) else ""
    if marker in rom_path:
        return rom_path.split(marker, 1)[1]
    return ""


def _games_in(bundle, library, old):
    """{app id: [member names]}: each game's own files in a backup.

    As its manifest names them, from backups that do; read off the game list
    for older ones, which only carried what was under `~/deckyemu`.
    """
    named = (_manifest(bundle) or {}).get("games")
    if isinstance(named, dict):
        present = {info.filename for info in bundle.infolist() if not info.is_dir()}
        return {str(key): [name for name in names if name in present]
                for key, names in named.items()
                if isinstance(names, list) and any(name in present for name in names)}
    return _games_read_off(bundle, library, old)


def _games_read_off(bundle, library, old):
    """`_games_in` for a backup whose manifest does not name them.

    Its ROM, or every file under it when it is a folder; the discs or tracks
    its sheet names; and its patches, updates and DLC, which are kept per app
    id. A game with none of them here is left out: there is nothing of it to
    pick.
    """
    names = {info.filename for info in bundle.infolist() if not info.is_dir()}
    games = {}
    for key, entry in (library or {}).items():
        if not str(key).isdigit() or not isinstance(entry, dict):
            continue
        found = []
        rom = _in_backup(entry.get("rom_path"), old)
        if rom and rom.partition("/")[0] in ("roms",):
            if rom in names:
                found.append(rom)
                extension = rom.rsplit(".", 1)[-1].lower()
                if extension in _SHEETS:
                    try:
                        text = bundle.read(rom).decode("utf-8", "replace")
                    except (KeyError, OSError, zipfile.BadZipFile):
                        text = ""
                    folder = os.path.dirname(rom)
                    for listed in _sheet_names(text, extension):
                        member = os.path.normpath(os.path.join(folder, listed))
                        if member in names and member not in found:
                            found.append(member)
            else:
                found += sorted(name for name in names if name.startswith(rom + "/"))
        for top in ("patches", "updates-dlc"):
            found += sorted(name for name in names if name.startswith("%s/%s/" % (top, key)))
        if found:
            games[str(key)] = found
    return games


def _art_of(name):
    """The app id a member of `art/` belongs to, or ""."""
    if not name.startswith("art/"):
        return ""
    stem = name[4:].partition(".")[0]
    digits = ""
    for char in stem:
        if not char.isdigit():
            break
        digits += char
    return digits


def _emulators_for(library, games):
    """The ids of the emulators `games` start in, or None when `games` is
    None: every game, and with them every emulator."""
    import emulators

    if games is None:
        return None
    picked = {str(game) for game in games}
    return {emulators.emulator_id(entry.get("core_id") or "")
            for key, entry in library.items()
            if key in picked and isinstance(entry, dict)
            and emulators.is_emulator_id(entry.get("core_id") or "")}



def _save_sources_for(library, games):
    """The save sources (`savedata` ids) `games` keep their saves in, or None
    when `games` is None: every game, and every save."""
    import emulators

    if games is None:
        return None
    picked = {str(game) for game in games}
    found = set()
    for key, entry in library.items():
        if key not in picked or not isinstance(entry, dict):
            continue
        core = entry.get("core_id") or ""
        found.add(emulators.emulator_id(core) if emulators.is_emulator_id(core)
                  else "retroarch")
    return found

def _keep_emulators(target, used, before):
    """Leave on the emulator list at `target` only what this machine listed
    before and what the picked games start in: the rest of the other
    machine's list would be installed and set up here for no game."""
    here = {str((one or {}).get("id") or "") for one in before or []
            if isinstance(one, dict)}
    try:
        with open(target, encoding="utf-8") as handle:
            listed = json.load(handle)
    except (OSError, ValueError):
        return
    if not isinstance(listed, list):
        return
    kept = [one for one in listed if isinstance(one, dict)
            and str(one.get("id") or "") in used | here]
    if len(kept) != len(listed):
        jsonstore.write_json(target, kept, private=True)


def _keep_setup_state(target, before):
    """Put back this machine's record of the settings it wrote into its
    emulators. The backup's is a record of the config files on the machine
    that made it, which a restore never places (`_destinations`): here it
    marked every emulator out of date, and each was set up again."""
    here = before if isinstance(before, dict) else {}
    jsonstore.write_json(target, here, sort_keys=True)


def _library_of(bundle):
    try:
        library = json.loads(bundle.read("settings/library.json"))
    except (KeyError, ValueError):
        return {}
    return library if isinstance(library, dict) else {}


def contents(path):
    """What a backup holds, for picking what to restore.

    {ok, parts: [{id, bytes}], games: [{id, title, platform, bytes}],
    other_bytes, free}: the parts present, and the games whose files it carries,
    by system, then title. `other_bytes` is the ROM files no game
    on the list owns; they come back with the ROMs part unless every game is
    picked off.
    """
    try:
        with open_backup(path) as bundle:
            manifest = _manifest(bundle)
            if not manifest:
                return {"ok": False,
                        "error": "This isn't a DeckyEmu archive this version can read."}
            sizes = {info.filename: info.file_size for info in bundle.infolist()
                     if not info.is_dir() and info.filename != MANIFEST}
            library = _library_of(bundle)
            owned = _games_in(bundle, library, _old_home(manifest, bundle))
            present = _present_here(bundle, manifest, library)
    except (OSError, zipfile.BadZipFile, ValueError) as error:
        return {"ok": False, "error": "This archive can't be read: %s" % error}
    parts = {}
    for name, size in sizes.items():
        part = _part(name)
        if part:
            parts[part] = parts.get(part, 0) + size
    lost_ids, lost_names = _lost_here()
    games = []
    claimed = set()
    for key, members in owned.items():
        entry = library.get(key) or {}
        claimed.update(members)
        games.append({"id": key, "title": entry.get("title") or "Game",
                      "platform": entry.get("platform") or entry.get("system") or "Other",
                      "bytes": sum(sizes.get(name, 0) for name in members),
                      "missing_here": key in lost_ids or _game_name(entry) in lost_names,
                      "here": key in present})
    games.sort(key=lambda game: (game["platform"].lower(), game["title"].lower()))
    other = sum(size for name, size in sizes.items()
                if _part(name) == "roms" and name not in claimed)
    try:
        free = shutil.disk_usage(sysenv.user_home()).free
    except OSError:
        free = 0
    return {"ok": True,
            "parts": [{"id": part, "bytes": parts[part]} for part in PARTS if part in parts],
            "games": games, "other_bytes": other, "free": free}


def _selection(bundle, manifest, parts=None, games=None):
    """What a restore of `parts` and `games` writes and lists.

    (member names to restore, app ids to leave off the game list, app ids of
    those that are missing, {app id: folder} for games kept outside
    `~/deckyemu` on the other machine, which are filed there here.)

    `parts` None is every part; `games` None is every game. A game not picked
    keeps none of its files, its artwork or its place on the list, unless its
    ROM is already on this machine: then only its files are skipped, and it
    stays listed, pointing at that copy. A game the backup has no files for
    and this machine has not got either is left off too, and counted as
    missing, rather than listed as a game that cannot start. ROM files no
    game owns come back unless no game is picked.
    """
    import platforms

    parts = set(PARTS if parts is None else [part for part in parts if part in PARTS])
    old = _old_home(manifest, bundle)
    library = _library_of(bundle)
    owned = _games_in(bundle, library, old)
    picked = set(owned) if games is None else {str(game) for game in games} & set(owned)
    if "roms" not in parts:
        picked = set()
    home = os.path.normpath(sysenv.user_home())

    def here(key):
        rom = str((library.get(key) or {}).get("rom_path") or "")
        rom = _swap_home(rom, old, home) if old else rom
        return bool(rom) and os.path.exists(rom)

    dropped, missing, external = set(), set(), {}
    for key, entry in library.items():
        if not str(key).isdigit() or not isinstance(entry, dict):
            continue
        if key in owned:
            if key not in picked and not here(key):
                dropped.add(key)
            elif key in picked and any(name.startswith("external/") for name in owned[key]):
                if here(key):
                    picked.discard(key)
                else:
                    external[key] = os.path.join(
                        sysenv.user_dir("roms", create=False),
                        platforms.folder_name(entry.get("system") or "", "other") or "other")
        elif entry.get("rom_path") and not here(key):
            dropped.add(key)
            missing.add(key)
    skipped = {name for key, members in owned.items() if key not in picked
               for name in members}
    claimed = {name for members in owned.values() for name in members}
    keep_other = games is None or any(key in owned for key in picked)
    # Some games picked: only the emulators they start in come with them,
    # and only those emulators' saves.
    used = _emulators_for(library, games)
    saved = _save_sources_for(library, games)
    allowed = set()
    for info in bundle.infolist():
        name = info.filename
        if info.is_dir() or name == MANIFEST or _part(name) not in parts:
            continue
        if name in skipped or _art_of(name) in dropped:
            continue
        if _part(name) == "roms" and name not in claimed and not keep_other:
            continue
        if used is not None and _part(name) == "emulators" \
                and name.split("/")[1] not in used:
            continue
        if saved is not None and _part(name) == "saves" \
                and name.split("/")[1] not in saved:
            continue
        allowed.add(name)
    return allowed, dropped, missing, external


def _file_external(target, external):
    """Point the restored list at where the outside games were filed.

    Each one's ROM path, and any other path its entry keeps in the same
    folder (its discs), move to its folder under `~/deckyemu/roms`.
    """
    try:
        with open(target, encoding="utf-8") as handle:
            library = json.load(handle)
    except (OSError, ValueError):
        return
    if not isinstance(library, dict):
        return
    changed = False
    for key, folder in external.items():
        entry = library.get(key)
        if not isinstance(entry, dict) or not entry.get("rom_path"):
            continue
        before = os.path.dirname(os.path.normpath(str(entry["rom_path"])))
        # Only the game's own files: a ROM straight in the home folder put
        # its launcher, and anything else under home, "beside" it.
        moved = {name: value if name == "launcher_path" or _hidden_under(value, before)
                 else _swap_home(value, before, folder)
                 for name, value in entry.items()}
        if moved != entry:
            library[key] = moved
            changed = True
    if changed:
        try:
            jsonstore.write_json(target, library, private=True)
        except OSError as error:
            appenv.logger.warning("Could not point the list at the filed games: %s", error)


def _hidden_under(value, folder):
    """Whether `value` is a path in a hidden folder somewhere under `folder`."""
    if not isinstance(value, str) or not value.startswith(folder + "/"):
        return False
    return any(part.startswith(".") for part in value[len(folder) + 1:].split("/")[:-1])


def _drop_games(target, dropped):
    """Take the games not picked off the restored game list."""
    try:
        with open(target, encoding="utf-8") as handle:
            library = json.load(handle)
    except (OSError, ValueError):
        return
    if not isinstance(library, dict):
        return
    kept = {key: entry for key, entry in library.items() if str(key) not in dropped}
    if kept != library:
        try:
            jsonstore.write_json(target, kept, private=True)
        except OSError as error:
            appenv.logger.warning("Could not leave the games not picked off the list: %s",
                                  error)


def _differs(info, target):
    """Whether the file here holds something other than this member."""
    try:
        if os.path.getsize(target) != info.file_size:
            return True
        crc = 0
        with open(target, "rb") as reading:
            for block in iter(lambda: reading.read(_FLUSH), b""):
                crc = zlib.crc32(block, crc)
        return crc != info.CRC
    except OSError:
        return False


def _same_file(info, target):
    """Whether the file here is this member already: the same size, and the
    same time to the two seconds a zip keeps. A copy keeps its time, so a
    file brought over before, or never changed since, matches."""
    try:
        stat = os.stat(target)
    except OSError:
        return False
    return stat.st_size == info.file_size and abs(stat.st_mtime - _mtime(info)) <= 2


def _game_name(entry):
    """A game's title and system, for telling the same game in two files."""
    title = " ".join(str(entry.get("title") or "").lower().split())
    system = str(entry.get("platform") or entry.get("system") or "").lower()
    return (title, system) if title and system else None


def _lost_here():
    """(app ids, names) of this machine's games whose ROM is gone: the ones
    a restore or transfer can bring back, which the picker points out."""
    ids, names = set(), set()
    for key, entry in _read_json(os.path.join(appenv.SETTINGS_DIR, "library.json")).items():
        if not isinstance(entry, dict):
            continue
        rom = str(entry.get("rom_path") or "")
        if rom and not os.path.exists(rom):
            ids.add(str(key))
            name = _game_name(entry)
            if name:
                names.add(name)
    return ids, names


def _already_here(bundle, manifest):
    """The backup's games this machine has in another file: the same title
    on the same system, its own ROM present. The same file is matched by path
    already (`_same_game`)."""
    old = _old_home(manifest, bundle)
    home = os.path.normpath(sysenv.user_home())
    here = {}
    for entry in _read_json(os.path.join(appenv.SETTINGS_DIR, "library.json")).values():
        rom = str((entry or {}).get("rom_path") or "") if isinstance(entry, dict) else ""
        name = _game_name(entry) if isinstance(entry, dict) else None
        if name and rom and os.path.exists(rom):
            here.setdefault(name, set()).add(os.path.normpath(rom))
    found = set()
    for key, entry in _library_of(bundle).items():
        if not str(key).isdigit() or not isinstance(entry, dict):
            continue
        name = _game_name(entry)
        rom = str(entry.get("rom_path") or "")
        rom = os.path.normpath(_swap_home(rom, old, home) if old else rom)
        if name in here and rom not in here[name]:
            found.add(str(key))
    return found



def _present_here(bundle, manifest, library):
    """The backup's games this machine already has: its ROM at the same place
    here, or this machine's own copy of the same title on the same system."""
    old = _old_home(manifest, bundle)
    home = os.path.normpath(sysenv.user_home())
    names = set()
    for entry in _read_json(os.path.join(appenv.SETTINGS_DIR, "library.json")).values():
        rom = str((entry or {}).get("rom_path") or "") if isinstance(entry, dict) else ""
        name = _game_name(entry) if isinstance(entry, dict) else None
        if name and rom and os.path.exists(rom):
            names.add(name)
    found = set()
    for key, entry in library.items():
        if not str(key).isdigit() or not isinstance(entry, dict):
            continue
        rom = str(entry.get("rom_path") or "")
        rom = _swap_home(rom, old, home) if old else rom
        if (rom and os.path.exists(rom)) or _game_name(entry) in names:
            found.add(str(key))
    return found

def _newer_here(info, target):
    """Whether the file here is a different, newer one than this member.

    Two seconds of slack: a zip keeps times to two seconds, so the same file
    can read as a second apart either way."""
    try:
        return (os.path.getmtime(target) > _mtime(info) + 2
                and _differs(info, target))
    except OSError:
        return False


def _counted(count, one, many):
    """`one` for 1, else `many` with the count put in: "1 file was" against
    "3 files were"."""
    return one if count == 1 else many % count


def _failed_note(failed, lost):
    if lost:
        return ("The other device stopped sending, so %s. Send again and bring over "
                "the rest." % _counted(failed, "1 file didn't arrive",
                                       "%d files didn't arrive"))
    return _counted(failed, "1 file could not be restored.",
                    "%d files could not be restored.")


def restore(path, progress=None, keep=True, merge=False, parts=None, games=None):
    """Put everything in a backup back where it belongs. Returns what happened.

    With `keep`, saves here that it would overwrite with something different
    go to the earlier copies first, as a save replace's do. With `merge`, this
    machine's games, lists and settings stay beside the backup's (see
    `_merge_settings`) instead of being replaced by them. `parts` and `games`
    restore only some of it (`_selection`); None is all of it.
    """
    try:
        bundle = open_backup(path)
    except (OSError, zipfile.BadZipFile, ValueError) as error:
        return {"ok": False, "error": "This archive can't be read: %s" % error}
    with bundle:
        manifest = _manifest(bundle)
        if not manifest:
            return {"ok": False, "error": "This isn't a DeckyEmu archive this version can read."}
        allowed, dropped, missing, external = _selection(bundle, manifest, parts, games)
        library_before = _library_of(bundle)
        used = _emulators_for(library_before, games)
        total = sum(info.file_size for info in bundle.infolist() if info.filename in allowed)
        free = shutil.disk_usage(sysenv.user_home()).free
        if total + _MARGIN > free:
            return {"ok": False, "error": "Not enough room: needs %.1f GB, %.1f GB free."
                    % (total / 1e9, free / 1e9)}
        shutil.rmtree(ART_DIR, ignore_errors=True)

        # Added to this machine, a game it already has under the same name, on
        # the same system, but in another file stays as this machine's copy:
        # bringing the other over made the game twice, in Steam and on disk.
        already = _already_here(bundle, manifest) if merge else set()
        owned = _games_in(bundle, library_before, _old_home(manifest, bundle))
        if already:
            going = {name for key in already for name in owned.get(key, [])}
            allowed = {name for name in allowed if name not in going}
            dropped = set(dropped) | already
            total = sum(info.file_size for info in bundle.infolist()
                        if info.filename in allowed)

        # A BIOS or key this machine has installed already, the same size:
        # brought into the firmware folder it would only sit there twice.
        have = {member: os.path.getsize(path) for path, member in _installed_firmware()} \
            if any(name.startswith("firmware/") for name in allowed) else {}

        done = [0]
        said = [0.0]
        _cancel.clear()
        counts = {"written": 0, "failed": 0, "same": 0, "kept_files": 0}
        same = set()

        def put(placed, keep_here=False):
            for info, target in placed:
                if _cancel.is_set():
                    raise Cancelled()
                # Already here as it is: nothing to copy. Over a network a
                # game you have would otherwise be sent again in full.
                if _same_file(info, target) or have.get(info.filename) == info.file_size:
                    counts["same"] += 1
                    same.add(info.filename)
                    done[0] += info.file_size
                    continue
                # Added to this machine, its own copy of a game file or
                # firmware stays: the other is another dump, region or
                # version, and the games here were set up with this one.
                # Settings and emulators come as before; saves have their
                # own rule (`_newer_here`).
                if keep_here and _part(info.filename) in ("roms", "firmware") \
                        and os.path.isfile(target):
                    counts["kept_files"] += 1
                    done[0] += info.file_size
                    continue
                partial = target + _PARTIAL
                try:
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    with bundle.open(info) as reading, open(partial, "wb") as writing:
                        while True:
                            block = reading.read(_FLUSH)
                            if not block:
                                break
                            writing.write(block)
                            done[0] += len(block)
                            if progress and time.monotonic() - said[0] >= 1:
                                said[0] = time.monotonic()
                                progress("Copying", min(99, done[0] * 100 // max(total, 1)))
                    mode = (info.external_attr >> 16) & 0o777
                    if mode:
                        os.chmod(partial, mode)
                    when = _mtime(info)
                    os.utime(partial, (when, when))
                    os.replace(partial, target)
                    counts["written"] += 1
                except OSError as error:
                    appenv.logger.warning("Could not restore %s: %s", target, error)
                    counts["failed"] += 1
                    try:
                        os.remove(partial)
                    except OSError:
                        pass

        kept = ""
        try:
            placed, nowhere = _destinations(bundle, saves=False, allowed=allowed,
                                            external=external)
            before = _settings_now([target for _, target in placed])
            put(placed, keep_here=merge)
            _rehome([target for _, target in placed], _old_home(manifest, bundle))
            library_file = os.path.join(appenv.SETTINGS_DIR, "library.json")
            if dropped and any(target == library_file for _, target in placed):
                _drop_games(library_file, dropped)
            if external and any(target == library_file for _, target in placed):
                _file_external(library_file, external)
            if merge and before:
                counts["kept_here"] = _merge_settings(before)
            emulators_file = os.path.join(appenv.SETTINGS_DIR, "emulators.json")
            if used is not None and any(target == emulators_file for _, target in placed):
                _keep_emulators(emulators_file, used, before.get(emulators_file))
            setup_file = os.path.join(appenv.SETTINGS_DIR, "emulator_setup.json")
            if any(target == setup_file for _, target in placed):
                _keep_setup_state(setup_file, before.get(setup_file))
            settings_file = os.path.join(appenv.SETTINGS_DIR, "settings.json")
            if any(target == settings_file for _, target in placed):
                _keep_machine_keys(before.get(settings_file), settings_file)
            if any(info.filename.startswith("settings/emulators.d/") for info, _ in placed):
                import emulator_catalog

                emulator_catalog.reload_imported()
            placed, more = _destinations(bundle, saves=True, allowed=allowed)
            nowhere += more
            # Added to what is here, a save here that is newer than the one
            # coming stays: played on since, it is the one somebody wants.
            # Made to match, everything comes as it is.
            if merge:
                newer = [(info, target) for info, target in placed
                         if _newer_here(info, target)]
                if newer:
                    counts["newer_here"] = len(newer)
                    placed = [pair for pair in placed if pair not in newer]
            overwritten = [(target, info.filename) for info, target in placed
                           if os.path.isfile(target) and _differs(info, target)]
            if overwritten and keep:
                kept, failed = savedata._keep_aside(overwritten)
                if failed:
                    return {"ok": False, "written": counts["written"],
                            "error": "The saves here could not be kept first, so none "
                                     "were replaced. %s" % failed}
            put(placed)
        except Cancelled:
            return {"ok": False, "cancelled": True, "written": counts["written"],
                    "error": "Cancelled. What was restored so far stays."}
    if progress:
        progress("Done", 100)
    written, failed = counts["written"], counts["failed"]
    if merge:
        appenv.logger.info("Restore merged: kept %d game(s) only on this machine",
                           counts.get("kept_here", 0))
    appenv.logger.info("Restored %d file(s) from %s, %d failed, %d with no place%s",
                       written, path, failed, len(nowhere),
                       ", replaced saves kept in %s" % kept if kept else "")
    notes = []
    # Only when the list was written: it is what they were left off.
    absent = sorted((library_before.get(key) or {}).get("title") or "Game"
                    for key in missing) if "settings/library.json" in allowed else []
    if absent:
        appenv.logger.info("Restore left off %d game(s) the backup has no files for: %s",
                           len(absent), ", ".join(absent))
        notes.append((hardware.say("1 game wasn't in what came over and isn't on this Deck, so "
                                   "it was left off: %s.") if len(absent) == 1 else
                      hardware.say("%d games weren't in what came over and aren't on this Deck, "
                                   "so they were left off: %%s.") % len(absent))
                     % ", ".join(absent))
    if nowhere:
        notes.append(hardware.say(_counted(
            len(nowhere), "1 file had no place on this Deck, so it was left out.",
            "%d files had no place on this Deck, so they were left out.")))
    # A game whose every file was here already, as it is: nothing came for
    # it, and without a word the transfer read as having skipped it.
    unchanged = []
    for key, members in owned.items():
        coming = [name for name in members if name in allowed]
        if coming and all(name in same for name in coming):
            unchanged.append((library_before.get(key) or {}).get("title") or "Game")
    if unchanged:
        unchanged.sort()
        notes.append(
            hardware.say("%s was already on this Deck, so it wasn't copied again.")
            % unchanged[0] if len(unchanged) == 1 else
            hardware.say("%d games were already on this Deck, so they weren't copied "
                         "again: %s.") % (len(unchanged), ", ".join(unchanged)))
    if already:
        names = sorted((library_before.get(key) or {}).get("title") or "Game"
                       for key in already)
        notes.append(
            hardware.say("%s was already on this Deck in another file, so this Deck's "
                         "copy was kept.") % names[0] if len(names) == 1 else
            hardware.say("%d games were already on this Deck in other files, so this "
                         "Deck's copies were kept: %s.") % (len(names), ", ".join(names)))
    if counts.get("kept_files"):
        notes.append(hardware.say(_counted(
            counts["kept_files"],
            "1 file on this Deck differed from the one coming, so this Deck's was kept.",
            "%d files on this Deck differed from the ones coming, so this Deck's were kept.")))
    if counts.get("newer_here"):
        notes.append(hardware.say(_counted(
            counts["newer_here"], "1 save on this Deck was newer, so it was kept.",
            "%d saves on this Deck were newer, so they were kept.")))
    if kept:
        notes.append(hardware.say("The saves it replaced are under Restore saves, in This Deck "
                     "\u2014 earlier copies."))
    return {"ok": failed == 0, "written": written, "failed": failed,
            "nowhere": len(nowhere), "kept": kept, "missing": absent,
            "emulators": None if used is None else sorted(used),
            "error": (_failed_note(failed, getattr(bundle, "lost", False)) if failed
                      else " ".join(notes))}


def emulator_present(entry):
    """Whether a catalog emulator's program is on this machine."""
    import emu_flatpak
    import emu_install

    if entry["source"]["kind"] == "flatpak":
        return bool(emu_flatpak.flatpak_installed(entry["source"]["id"]))
    return bool(emu_install.installed_appimage(entry["id"]))


def still_to_do(only=None, games=None):
    """What a restore leaves: emulators to reinstall, whether RetroArch is
    needed, and the games to add back to Steam. Read from the restored
    settings. After a restore of some `games`, only those, and `only` the
    emulators they start in."""
    import emulator_catalog
    import emulators
    import ra_detect
    import store

    missing = []
    for emulator in emulators.list_emulators():
        entry = emulator_catalog.find(emulator.get("id") or "")
        if not entry or entry["source"]["kind"] == "byo":
            continue
        if only is not None and entry["id"] not in only:
            continue
        if not emulator_present(entry):
            missing.append({"id": entry["id"], "name": entry["name"]})
    library = store.get_library()
    libretro = any(not emulators.is_emulator_id(entry.get("core_id") or "")
                   for entry in library.values() if entry.get("core_id"))
    return {"emulators": missing,
            "retroarch": libretro and not ra_detect.detect(),
            "games": sorted(int(key) for key in library if str(key).isdigit()
                            and (games is None or str(key) in {str(g) for g in games})),
            "firmware": firmware_to_install(library)}


def _firmware_entries():
    """Every catalog emulator with firmware, and RetroArch's, read off its
    cores, when it is installed."""
    import emulator_catalog
    import ra_cores
    import ra_detect
    import ra_firmware

    entries = [entry for entry in emulator_catalog.CATALOG if entry.get("firmware")]
    try:
        install = ra_detect.detect()
        if install:
            retroarch = ra_firmware.entry(install, ra_cores.list_cores(install))
            if retroarch:
                entries.append(retroarch)
    except Exception as error:  # noqa: BLE001 - a backup goes on without it
        appenv.logger.warning("Could not read RetroArch's firmware: %s", error)
    return entries


def _installed_firmware():
    """[(path, "firmware/<name>")]: the BIOS files and keys installed into
    emulators. Installing moves a file out of `~/deckyemu/firmware` into the
    emulator's own folder, so the firmware folder alone left every one of
    them behind. Restored into the firmware folder, they are installed again
    at the end (`firmware_to_install`). What an emulator unpacked itself is
    not here: it is downloaded again instead."""
    import emu_firmware

    files, seen = [], set()
    state = emu_firmware.read_state()
    for entry in _firmware_entries():
        rows = {row["name"]: row for row in emu_firmware.status(entry, [], state)}
        for requirement in entry.get("firmware") or []:
            # Optional ones are a game's licences, carried beside its game.
            if requirement.get("import") or requirement.get("detect") \
                    or requirement.get("optional"):
                continue
            row = rows.get(requirement.get("name", "")) or {}
            folder = row.get("dest") or ""
            for name in row.get("installed") or []:
                path = os.path.join(folder, name)
                member = "firmware/%s" % os.path.basename(name)
                if member not in seen and os.path.isfile(path):
                    seen.add(member)
                    files.append((path, member))
    return files


def firmware_to_install(library=None):
    """[{id, emulator, requirement, fetch, waiting}]: what the games' emulators
    still need. A transfer carries the files DeckyEmu copied into an
    emulator, but not what an emulator unpacked itself (the Vita and PS3
    firmware), so a game moved over finds its emulator without it. `fetch`
    is whether DeckyEmu can download it; `waiting` whether the file is
    already in the firmware folder. Optional ones are left out."""
    import emu_firmware
    import emulator_catalog
    import emulators
    import store

    library = store.get_library() if library is None else library
    used = {emulators.emulator_id(entry.get("core_id") or "")
            for entry in library.values()
            if isinstance(entry, dict) and emulators.is_emulator_id(entry.get("core_id") or "")}
    registered = {emulator.get("id") for emulator in emulators.list_emulators()}
    files = emu_firmware.available()
    state = emu_firmware.read_state()
    out = []
    for entry in _firmware_entries():
        retroarch = entry.get("id") == "retroarch"
        if not retroarch and entry["id"] not in registered:
            continue
        rows = {row["name"]: row for row in emu_firmware.status(entry, files, state)}
        for requirement in entry["firmware"]:
            row = rows.get(requirement.get("name", "")) or {}
            if row.get("installed"):
                continue
            waiting = bool(row.get("waiting"))
            # A file that came with the restore is installed wherever it
            # belongs. Otherwise only what a game of this machine needs is
            # asked for: RetroArch lists a BIOS for every core it has.
            if not waiting and (retroarch or requirement.get("optional")
                                or entry["id"] not in used):
                continue
            out.append({"id": entry["id"], "emulator": entry["name"],
                        "requirement": requirement.get("name", ""),
                        "fetch": bool(requirement.get("fetch")),
                        "waiting": waiting,
                        # Installed through the emulator's own window, which
                        # the end of a restore cannot open.
                        "manual": bool(requirement.get("manual"))})
    return out


#: Steam's grid file suffixes, by the artwork slot each fills.
_ART_SLOTS = {"p": "capsule", "": "header", "_hero": "hero", "_logo": "logo"}


def restored_art(app_id):
    """{slot: {data, kind}} for one game's artwork kept by a restore."""
    import base64

    found = {}
    try:
        names = os.listdir(ART_DIR)
    except OSError:
        return found
    for name in names:
        stem, _, ext = name.partition(".")
        for suffix, slot in _ART_SLOTS.items():
            if stem == "%s%s" % (app_id, suffix) and ext in ("png", "jpg", "jpeg"):
                kind = "jpg" if ext != "png" else "png"
                with open(os.path.join(ART_DIR, name), "rb") as handle:
                    data = base64.b64encode(handle.read()).decode()
                found[slot] = {"data": "data:image/%s;base64,%s" % (
                    "jpeg" if kind == "jpg" else "png", data), "kind": kind}
    return found


def games_to_readd():
    """Each restored game as Steam needs it to be added back."""
    import emulators
    import store

    games = []
    for key, entry in store.get_library().items():
        launcher = entry.get("launcher_path") or ""
        if not str(key).isdigit() or not launcher:
            continue
        found = emulators.find(emulators.emulator_id(entry.get("core_id") or "")) \
            if emulators.is_emulator_id(entry.get("core_id") or "") else None
        games.append({
            "app_id": int(key), "title": entry.get("title") or "Game",
            "exe": launcher, "start_dir": os.path.dirname(launcher),
            "layout": (found or {}).get("layout", ""),
            "collection": entry.get("collection") or "",
        })
    return games


def cores_to_install():
    """libretro cores the restored games use that are not on this Deck."""
    import emulators
    import store

    wanted = []
    for entry in store.get_library().values():
        core_id = entry.get("core_id") or ""
        if (core_id and not emulators.is_emulator_id(core_id) and core_id not in wanted
                and not os.path.isfile(entry.get("core_path") or "")):
            wanted.append(core_id)
    return wanted


def rekey_game(old, new):
    """Move a game's record and per-game files from one app id to another,
    after it was added back to Steam under a new one. (ok, error)."""
    import store

    old, new = str(int(old)), str(int(new))
    if not store.rekey_game(old, new):
        return False, "No game with that id."
    move_game_folders(old, new)
    icons = sysenv.user_dir("icons", create=False)
    try:
        for name in os.listdir(icons):
            if name.split(".")[0] == old:
                os.replace(os.path.join(icons, name),
                           os.path.join(icons, new + name[len(old):]))
    except OSError:
        pass
    try:
        for name in list(os.listdir(ART_DIR)) if os.path.isdir(ART_DIR) else []:
            for suffix in _ART_SLOTS:
                if name.startswith(old + suffix + "."):
                    os.replace(os.path.join(ART_DIR, name),
                               os.path.join(ART_DIR, new + name[len(old):]))
    except OSError as error:
        appenv.logger.warning("Could not move %s's artwork to %s: %s", old, new, error)
    return True, ""


def move_game_folders(old, new):
    """Move a game's updates, DLC and ROM hacks from app id `old` to `new`.

    Where `new` already has a folder, what `old` holds goes into it, file by
    file, never over one there. Returns how many could not be moved.
    """
    failed = 0
    for top in ("patches", "updates-dlc"):
        here = os.path.join(sysenv.user_dir(top, create=False), str(old))
        there = os.path.join(os.path.dirname(here), str(new))
        if not os.path.isdir(here):
            continue
        try:
            if not os.path.exists(there):
                os.replace(here, there)
                continue
            left = 0
            for root, _dirs, names in os.walk(here):
                into = os.path.join(there, os.path.relpath(root, here))
                os.makedirs(into, exist_ok=True)
                for name in names:
                    if not os.path.exists(os.path.join(into, name)):
                        os.replace(os.path.join(root, name), os.path.join(into, name))
                    else:
                        left += 1
            if not left:
                shutil.rmtree(here, ignore_errors=True)
            failed += left
        except OSError as error:
            appenv.logger.warning("Could not move %s/%s to %s: %s", top, old, new, error)
            failed += 1
    return failed


def forget_restored_art():
    """Drop the artwork a restore kept, once the games are back in Steam."""
    shutil.rmtree(ART_DIR, ignore_errors=True)


# ------------------------------------------------------- over the network


class _Sink(io.RawIOBase):
    """A zip written straight into `send` (a download), counting as it goes."""

    def __init__(self, send, moved):
        super().__init__()
        self.send, self.moved, self.pos = send, moved, 0

    def writable(self):
        return True

    def tell(self):
        return self.pos

    def write(self, data):
        if _cancel.is_set():
            raise Cancelled()
        try:
            self.send(bytes(data))
        except OSError as error:
            raise _WriteFailed(error.errno, str(error)) from error
        self.pos += len(data)
        self.moved(len(data))
        return len(data)

    def finish(self):
        pass

    def abandon(self):
        pass


def default_name():
    return time.strftime(PREFIX + "%Y%m%d-%H%M%S.zip")


def measure(include, games=None):
    """(files, bytes) a backup of these parts would carry."""
    entries, total = _entries([part for part in include if part in PARTS], games)
    return len(entries), total


def stream(send, include, progress=None, games=None):
    """Write a backup as one zip into `send`, nothing staged on the Deck.
    A download cut off raises OSError from `send`; reported as an error."""
    include = [part for part in include if part in PARTS]
    if not include:
        return {"ok": False, "error": "Nothing was chosen."}
    entries, total = _entries(include, games)
    result = _fill(_Sink(send, _mover(total, progress)), include, entries, total, progress,
                   games)
    if result.get("ok"):
        appenv.logger.info("Backup sent over the network: %d file(s), %d bytes, %d skipped",
                           result["files"], total, result["skipped"])
    elif not result.get("cancelled"):
        result["error"] = "The download stopped before the end. Try again."
    return result


def arrivals():
    """Where a backup sent to this Deck lands: `~/deckyemu/backups`."""
    import savedata

    return savedata.arrivals_dir()


def on_deck():
    """Full backups sent to this Deck, newest first: [{path, name, bytes}]."""
    folder = arrivals()
    found = []
    try:
        names = sorted(os.listdir(folder), reverse=True)
    except OSError:
        return found
    for name in names:
        path = os.path.join(folder, name)
        if not name.lower().endswith(".zip") or not os.path.isfile(path):
            continue
        try:
            with zipfile.ZipFile(path) as bundle:
                if not _manifest(bundle):
                    continue
            found.append({"path": path, "name": name, "bytes": os.path.getsize(path)})
        except (OSError, zipfile.BadZipFile, ValueError):
            continue
    return found
