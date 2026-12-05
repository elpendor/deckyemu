"""BIOS files and keys DeckyEmu installed that are no longer where it put them.

A game whose PS2 BIOS was deleted, or never came across in a copy of the
emulator's folder, starts its emulator and fails inside it with a message
about a BIOS somebody installed months ago and has forgotten. Only files
DeckyEmu has a record of installing are checked (`firmware_installed.json`):
those are the ones known to have been there, and known to be needed. What an
emulator unpacked itself has no record and is not checked here.

Two readers. The panel counts the games this stops (`missing`). The
launchers read one small file per emulator or core, `firmware-<key>` in the
launch folder, written by `write_needs`: a line per requirement,
`label|path|path...`, any one of whose paths being there is enough. It is
rewritten whenever the record changes and each time the panel asks, so a
file installed by hand, under another name, is in it by the next panel open.
"""

import os
import re

import appenv

#: Same folder as the launchers' other notes, `launch_gate.LAUNCH_GATE_DIR`.
#: Written out rather than imported, as `launch_gate` imports the catalog and
#: `emu_firmware` calls in here on every record write.
NEEDS_DIR = os.path.join(appenv.DATA_DIR, "launch")
NEEDS_PREFIX = "firmware-"


def needs_key(key):
    """A file-name-safe form of an emulator id or core id."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(key or ""))


def needs_path(key):
    return os.path.join(NEEDS_DIR, NEEDS_PREFIX + needs_key(key))


def _entries(with_retroarch):
    import emulator_catalog

    entries = [entry for entry in emulator_catalog.CATALOG if entry.get("firmware")]
    if with_retroarch:
        try:
            import ra_cores
            import ra_detect
            import ra_firmware

            install = ra_detect.detect()
            retroarch = ra_firmware.entry(install, ra_cores.list_cores(install)) \
                if install else None
            if retroarch:
                entries.append(retroarch)
        except Exception as error:  # noqa: BLE001 - the emulators still count
            appenv.logger.warning("Could not read RetroArch's firmware: %s", error)
    return entries


def recorded(state=None, with_retroarch=True):
    """[{entry_id, emulator, requirement, label, keys, paths, present}].

    One row per requirement DeckyEmu has a record of installing and that a
    game cannot start without. `paths` are every file that would do: those
    recorded and any other matching file in the folder now. `keys` are what a
    launcher looks it up by: the emulator's id, or for RetroArch each core
    that reads it.
    """
    import emu_firmware

    state = emu_firmware.read_state() if state is None else state
    rows = []
    for entry in _entries(with_retroarch and "retroarch" in state):
        names = state.get(entry.get("id", ""), {})
        if not names:
            continue
        retroarch = entry.get("id") == "retroarch"
        for requirement in entry.get("firmware") or []:
            if requirement.get("optional") or not emu_firmware._plain(requirement):
                continue
            ours = names.get(requirement.get("name", "")) or []
            if not ours:
                continue
            folder = emu_firmware._destination(requirement)
            if not folder:
                continue
            # Only files of the kinds recorded: PCSX2 writes a `.nvm` and a
            # `.mec` beside its BIOS, which the requirement's pattern accepts
            # as part of a set, and which stay behind when the BIOS is
            # deleted.
            kinds = {os.path.splitext(name)[1].lower() for name in ours}
            here = [name for name in emu_firmware._installed_at(requirement, folder, ours)
                    if os.path.splitext(name)[1].lower() in kinds]
            paths = [os.path.join(folder, name)
                     for name in sorted(set(ours) | set(here))]
            rows.append({
                "entry_id": entry["id"],
                "emulator": entry.get("name") or entry["id"],
                "requirement": requirement.get("name", ""),
                "label": requirement.get("label") or requirement.get("name", ""),
                "keys": list(requirement.get("core_ids") or []) if retroarch
                else [entry["id"]],
                "paths": paths,
                "present": bool(here),
            })
    return rows


def write_needs(state=None, rows=None):
    """Rewrite every launcher's list of files to look for.

    Every `firmware-*` file not rewritten is removed, so an uninstalled
    requirement stops being looked for.
    """
    rows = recorded(state) if rows is None else rows
    by_key = {}
    for row in rows:
        # The separator cannot appear in a line, or the launcher would read a
        # piece of a path as a path.
        if any("|" in part or "\n" in part for part in row["paths"] + [row["label"]]):
            continue
        for key in row["keys"]:
            by_key.setdefault(needs_key(key), []).append(
                "|".join([row["label"]] + row["paths"]))
    try:
        os.makedirs(NEEDS_DIR, exist_ok=True)
        for key, lines in by_key.items():
            path = needs_path(key)
            temporary = path + ".tmp"
            with open(temporary, "w", encoding="utf-8") as handle:
                handle.write("\n".join(lines) + "\n")
            os.replace(temporary, path)
        for name in os.listdir(NEEDS_DIR):
            if name.startswith(NEEDS_PREFIX) and not name.endswith(".tmp") \
                    and name[len(NEEDS_PREFIX):] not in by_key:
                os.remove(os.path.join(NEEDS_DIR, name))
    except OSError as error:
        # Launchers then check nothing, which is how they behaved before.
        appenv.logger.warning("Could not write the firmware lists: %s", error)


def missing(library=None, state=None):
    """[{id, emulator, requirement, label, games}]: recorded files gone, for
    emulators or cores a game uses. Also rewrites the launchers' lists, as the
    panel asks on every open and this is the moment they are known right."""
    import emulators
    import store

    library = store.get_library() if library is None else library
    games = {}
    for entry in (library or {}).values():
        if not isinstance(entry, dict) or not entry.get("core_id"):
            continue
        core = str(entry["core_id"])
        key = emulators.emulator_id(core) if emulators.is_emulator_id(core) else core
        games[key] = games.get(key, 0) + 1

    rows = recorded(state)
    write_needs(rows=rows)
    out = []
    for row in rows:
        count = sum(games.get(key, 0) for key in row["keys"])
        if row["present"] or not count:
            continue
        out.append({"id": row["entry_id"], "emulator": row["emulator"],
                    "requirement": row["requirement"], "label": row["label"],
                    "games": count})
    return out

