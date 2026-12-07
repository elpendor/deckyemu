#!/usr/bin/env python3
"""A definition already on the device can be imported without sending it again.

    python scripts/tests/test_definition_inbox.py

The only route in was the transfer dialog's received list, and that list holds
what *this session* took delivery of. It does not survive a reload and it is
empty on a Deck that was sent a file yesterday -- so a definition sitting in the
transfer folder had no route into the plugin at all, and the refusal said it was
"not in the transfer folder" while it sat there. Reading the folder is what
makes the Import button on the Emulators tab possible.

The name reaching a filesystem path is the part worth checking hardest. A
definition names software to install and directories to write into, so which
file is read must not be a choice the frontend gets to make: it names one of the
files in the inbox, and anything else is refused.
"""

import json
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary, REPO_ROOT  # noqa: E402  -- points appenv at scratch

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "py_modules"))

import emulator_catalog  # noqa: E402
import fileserver  # noqa: E402
from emulator_catalog import imported  # noqa: E402

INBOX = fileserver.default_dir()


def _write(name, text="{}"):
    path = os.path.join(INBOX, name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


section("what is waiting is read off the folder, not off this session")

# The dialog's list and the inbox listing are the same answer now. They were
# not: `received_files` held what this *process* took delivery of, so it was
# empty after a reload while the files sat on disk -- which is why a ROM sent
# yesterday had nothing pointing at it and could be neither added nor deleted.
check("the dialog's list is the folder, not this session's uploads",
      fileserver.received_files(), fileserver.inbox_files())

_write("first%s" % imported.SUFFIX)
_write("second%s" % imported.SUFFIX)
_write("Some Game.iso")
_write("notes.txt")

_names = [item["name"] for item in fileserver.inbox_files(imported.SUFFIX)]
check("both definitions are found", sorted(_names),
      ["first%s" % imported.SUFFIX, "second%s" % imported.SUFFIX])
check("and nothing that is not one", any(n.endswith(".iso") for n in _names), False)

# The suffix is optional, so the same helper answers "what is in the inbox".
check("without a suffix it lists everything",
      len(fileserver.inbox_files()) >= 4, True)

# Newest first: the file somebody just sent is the one they are looking for.
_recent = _write("newest%s" % imported.SUFFIX)
os.utime(_recent, (2 ** 31 - 1, 2 ** 31 - 1))
check("newest first", fileserver.inbox_files(imported.SUFFIX)[0]["name"],
      "newest%s" % imported.SUFFIX)


# But the *sender's* page is not the panel, and must not become it. The upload
# page is served to whoever holds the QR code, and it lists what they sent so
# they do not send it twice. Listing the folder there would show a house guest
# every ROM staged on the Deck, which is a different promise from the one the
# panel makes to its owner.
check("the sender's page still lists only what this session took delivery of",
      fileserver._received, [])
check("even though the folder has files in it",
      len(fileserver.inbox_files()) > 0, True)


section("a name reaches one of those files, and nothing else")

check("a file that is there resolves",
      os.path.basename(fileserver.inbox_path("first%s" % imported.SUFFIX)),
      "first%s" % imported.SUFFIX)
check("and it resolves inside the inbox",
      os.path.dirname(fileserver.inbox_path("first%s" % imported.SUFFIX)),
      os.path.normpath(INBOX))

check("a file that is not there resolves to nothing",
      fileserver.inbox_path("never-sent%s" % imported.SUFFIX), "")

# The name arrives from the frontend and decides which file is read and acted
# on. A name that is not already its own basename is refused rather than reduced
# to one -- `subdir/first.deckyemu.json` would otherwise resolve to a real file
# nobody asked for, which is worse than not finding it.
for _escape in ("../../etc/passwd", "..\\..\\windows\\win.ini",
                "/etc/passwd", "subdir/first%s" % imported.SUFFIX):
    check("%r cannot escape the inbox" % _escape, fileserver.inbox_path(_escape), "")

# An empty or absent name must not resolve to the folder itself, or to the
# fallback `safe_name` gives anything unusable.
for _empty in ("", None, ".", ".."):
    check("%r resolves to nothing" % (_empty,), fileserver.inbox_path(_empty), "")


section("a directory in the inbox is not a definition")

os.makedirs(os.path.join(INBOX, "a-folder%s" % imported.SUFFIX), exist_ok=True)
check("a directory named like one is not listed",
      any(item["name"].startswith("a-folder")
          for item in fileserver.inbox_files(imported.SUFFIX)),
      False)
check("and does not resolve as a file",
      fileserver.inbox_path("a-folder%s" % imported.SUFFIX), "")


section("the partial files an upload leaves are never offered")

# `.uploading` is the real suffix -- see `_partial_path`.
_write("half-sent.iso.abc123.uploading")
_listed = [item["name"] for item in fileserver.inbox_files()]
check("a partial is not in the inbox listing",
      any(name.endswith(".uploading") for name in _listed), False)
# Not vacuous: the file is on disk, so an empty listing would pass this too.
check("though it is there to be excluded",
      os.path.isfile(os.path.join(INBOX, "half-sent.iso.abc123.uploading")), True)
check("and the real files still are listed", "notes.txt" in _listed, True)


section("importing takes the file out of the staging folder")

# The transfer folder is a middle point between sending and importing, not a
# store. A definition that has been imported is a duplicate of the one the
# plugin now keeps under `emulators.d`, so leaving it means the Import list
# grows every time somebody uses it and never shrinks. Firmware settled this the
# same way -- see emu_firmware's module docstring, and note that `install`'s own
# docstring claimed the opposite for a long time while calling `shutil.move`.

import asyncio  # noqa: E402

sys.path.insert(0, REPO_ROOT)
import main  # noqa: E402

_loop = asyncio.new_event_loop()
_plugin = main.Plugin()
# `_main` is what normally sets these, and it does a great deal else besides.
# These endpoints need the loop, and a replaced definition rewrites launchers,
# which asks whether RetroArch was found.
_plugin.loop = _loop
_plugin._install = None


def _run(coro):
    return _loop.run_until_complete(coro)


_GOOD = json.dumps({
    "id": "inboxtest",
    "name": "Inbox Test",
    "summary": "A system.",
    "source": {"kind": "byo"},
    "args": "-g {rom}",
    "root": ".config/inboxtest",
    "platform": "Nintendo - Switch",
})

_write("inboxtest%s" % imported.SUFFIX, _GOOD)
check("the file is waiting before anything happens",
      bool(fileserver.inbox_path("inboxtest%s" % imported.SUFFIX)), True)

_result = _run(_plugin.import_emulator_definition("inboxtest%s" % imported.SUFFIX))
check("it imports", _result.get("ok"), True)
check("and the plugin keeps its own copy",
      os.path.isfile(imported.path_for("inboxtest")), True)
check("and the staging copy is gone",
      fileserver.inbox_path("inboxtest%s" % imported.SUFFIX), "")
check("so the Import list no longer offers it",
      [item["name"] for item in fileserver.inbox_files(imported.SUFFIX)
       if item["name"].startswith("inboxtest")],
      [])

# Replacing a definition reaches the emulator already registered from it, now.
# Registration copies the formats, and only a restart used to carry a change
# over -- so a definition that stopped claiming .nsz went on being offered one.
import emulators  # noqa: E402

emulators.save({"name": "Inbox Test", "id": "inboxtest", "kind": "flatpak",
                "target": "org.example.InboxTest", "args": "-g {rom}",
                "extensions": ["nsp", "nsz", "xci"],
                "catalog_extensions": ["nsp", "nsz", "xci"]})
_write("inboxtest%s" % imported.SUFFIX,
       json.dumps(dict(json.loads(_GOOD), cannot_open=["nsz"])))
_replaced = _run(_plugin.import_emulator_definition("inboxtest%s" % imported.SUFFIX, True))
check("a replacement imports", _replaced.get("ok"), True)
check("and the registered emulator stops claiming what it now cannot open",
      emulators.find("inboxtest").get("extensions"), ["nsp", "xci"])

# The half with the real cost. A refused definition is still the user's only
# copy on the device, and consuming it would leave them holding the reasons it
# was refused and nothing to fix.
_write("brokentest%s" % imported.SUFFIX, "{ not json at all")
_bad = _run(_plugin.import_emulator_definition("brokentest%s" % imported.SUFFIX))
check("a definition that will not parse is refused", _bad.get("ok"), False)
check("and is left where it was",
      bool(fileserver.inbox_path("brokentest%s" % imported.SUFFIX)), True)

# Refused by a rule rather than by the parser: valid JSON, forbidden content.
_write("nastytest%s" % imported.SUFFIX, json.dumps({
    "id": "nastytest",
    "name": "Nasty",
    "summary": "A system.",
    "source": {"kind": "byo"},
    "args": "-g {rom}",
    "root": ".config/nastytest",
    "platform": "Nintendo - Switch",
    "removes": [".config/something"],
}))
_nasty = _run(_plugin.import_emulator_definition("nastytest%s" % imported.SUFFIX))
check("a definition refused by a rule is refused", _nasty.get("ok"), False)
check("and is also left where it was",
      bool(fileserver.inbox_path("nastytest%s" % imported.SUFFIX)), True)

# Previewing must never consume anything: it is what somebody presses to decide.
_preview = _run(_plugin.preview_emulator_definition("brokentest%s" % imported.SUFFIX))
check("previewing does not remove the file",
      bool(fileserver.inbox_path("brokentest%s" % imported.SUFFIX)), True)

section("a file that was simply not wanted can be deleted")

# The only way to, in Game Mode. Everything else that takes something out of the
# transfer folder does it as a side effect of *using* the file, so a refused
# definition or a ROM thought better of stayed forever and the alternative was
# Desktop Mode and a file manager.

_write("zz-unwanted%s" % imported.SUFFIX, "{ not valid")
check("it is there", bool(fileserver.inbox_path("zz-unwanted%s" % imported.SUFFIX)), True)

_gone = _run(_plugin.discard_transferred_file("zz-unwanted%s" % imported.SUFFIX))
check("deleting it works", (_gone.get("ok"), _gone.get("removed")), (True, True))
check("and it is gone", fileserver.inbox_path("zz-unwanted%s" % imported.SUFFIX), "")

# Pressing twice on a stale list is the ordinary case, not a fault: the folder
# is in the state the caller asked for either way.
_again = _run(_plugin.discard_transferred_file("zz-unwanted%s" % imported.SUFFIX))
check("deleting it twice is not an error",
      (_again.get("ok"), _again.get("removed")), (True, False))

# The name decides which file is deleted, so this is the half worth checking
# hardest. `inbox_path` refuses anything that is not already the basename of a
# real file in the folder, and nothing here should reach a file outside it.
_outside = os.path.join(os.path.dirname(INBOX), "not-a-transfer.txt")
with open(_outside, "w", encoding="utf-8") as _handle:
    _handle.write("keep me")
for _escape in ("../not-a-transfer.txt", "..\not-a-transfer.txt",
                _outside, "subdir/notes.txt", "", "..", "."):
    _refused = _run(_plugin.discard_transferred_file(_escape))
    check("%r deletes nothing" % (_escape,), _refused.get("removed"), False)
check("and the file outside the folder is untouched", os.path.isfile(_outside), True)
os.remove(_outside)

# A file in the folder that is not a definition is still deletable -- the point
# is the folder, not the file type. This is the case of a ROM thought better of.
check("a ROM in the inbox can go too",
      _run(_plugin.discard_transferred_file("Some Game.iso")).get("removed"), True)


section("a zip can be taken apart without leaving Game Mode")

# The endpoint, not the extraction -- tests/test_unpack.py covers the rules. What
# is checked here is that the name reaching a path goes through `inbox_path` like
# the delete above it, and that the caller is handed a refreshed list. Removing
# the endpoint's own guards leaves test_unpack.py passing, which is the reason
# this is here rather than only there.
_zip_name = "zz-Banjo-Kazooie (XBLA).zip"
with zipfile.ZipFile(os.path.join(INBOX, _zip_name), "w") as _bundle:
    _bundle.writestr("58410954/000D0000/DA78E477AA5E31A7D01AE8F84109FD4B",
                     b"LIVE" + bytes(64))

_unpacked = _run(_plugin.unpack_transferred_file(_zip_name))
check("it unpacks", _unpacked.get("ok"), True)
# Named after the zip: its own name is a hash, which is no use in this list and
# no use to the artwork search either.
check("flat, and named after the zip so the list has something to show",
      _unpacked.get("written"), ["zz-Banjo-Kazooie (XBLA)"])
check("and the refreshed list the caller is handed already holds it",
      "zz-Banjo-Kazooie (XBLA)"
      in [f["name"] for f in _unpacked.get("received") or []], True)
# Consumed, like every other file this folder hands over: an imported definition
# is deleted, a firmware file is moved where the emulator reads it, a ROM is
# filed under its system. Leaving the zip made 47MB of duplicate and a second
# unpack that refused because the name was taken.
check("and the zip it came out of is gone",
      bool(fileserver.inbox_path(_zip_name)), False)

# Same guard as the delete, and it matters more here: this one *writes*, so a
# name that escaped the folder would extract an archive from anywhere on the
# device into the transfer folder.
#
# A real zip, outside the folder, holding a file with a name nothing else uses.
# The obvious version of this test -- traversal names that point at nothing --
# passes with the guard deleted, because a path that is not a zip is refused for
# being not a zip. Only an archive that *would* have worked can tell the two
# refusals apart.
_outside_zip = os.path.join(os.path.dirname(INBOX), "elsewhere.zip")
with zipfile.ZipFile(_outside_zip, "w") as _bundle:
    _bundle.writestr("zz-should-never-appear.bin", b"no")

for _escape in ("../elsewhere.zip", os.path.join(os.path.dirname(INBOX), "elsewhere.zip"),
                "..\elsewhere.zip", "subdir/inner.zip", "", "..", "."):
    _refused = _run(_plugin.unpack_transferred_file(_escape))
    check("%r unpacks nothing" % (_escape,), _refused.get("ok"), False)
check("and nothing from outside the folder was written into it",
      os.path.exists(os.path.join(INBOX, "zz-should-never-appear.bin")), False)
os.remove(_outside_zip)

# Only .zip, and the refusal is by name before anything is opened -- nothing on
# a stock SteamOS reads .7z or .rar, so the button is never offered for one and
# the backend says the same thing rather than failing later.
_write("zz-not-an-archive.7z", "whatever")
_wrong = _run(_plugin.unpack_transferred_file("zz-not-an-archive.7z"))
check("a .7z is refused with a reason", _wrong.get("ok"), False)
check("that says what can be unpacked",
      "Only .zip" in (_wrong.get("error") or ""), True)
_run(_plugin.discard_transferred_file("zz-not-an-archive.7z"))

_run(_plugin.discard_transferred_file("zz-Banjo-Kazooie (XBLA)"))

# A zipped disc: its sheet is the game, and its tracks go with it. Handing back
# every track made each one a row, each added as a game of its own.
_disc_zip = "zz-Harbor Dash.zip"
with zipfile.ZipFile(os.path.join(INBOX, _disc_zip), "w") as _bundle:
    _bundle.writestr("zz-Harbor Dash.cue",
                     'FILE "zz-Harbor Dash (Track 01).bin" BINARY\n'
                     '  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                     'FILE "zz-Harbor Dash (Track 02).bin" BINARY\n'
                     '  TRACK 02 AUDIO\n    INDEX 01 00:00:00\n')
    for _track in ("01", "02"):
        _bundle.writestr("zz-Harbor Dash (Track %s).bin" % _track, bytes(64))
_disc = _run(_plugin.unpack_transferred_file(_disc_zip))
check("a zipped disc comes back as its sheet alone",
      _disc.get("written"), ["zz-Harbor Dash.cue"])
check("with its tracks unpacked beside it all the same",
      all(fileserver.inbox_path("zz-Harbor Dash (Track %s).bin" % _track)
          for _track in ("01", "02")), True)
for _name in ("zz-Harbor Dash.cue", "zz-Harbor Dash (Track 01).bin",
              "zz-Harbor Dash (Track 02).bin"):
    _run(_plugin.discard_transferred_file(_name))


# Put it back. `emulators.d` and the transfer folder are shared by the whole
# run, and a definition left imported here changes what the catalog holds for
# every file after this one -- which is how three checks in test_imported.py
# started failing about a bundled count they had nothing to do with. The rule
# the suite works to: derive the expectation from what is there, or set the
# state aside and put it back.
_run(_plugin.remove_imported_emulator("inboxtest"))
check("the imported definition is cleaned up",
      os.path.isfile(imported.path_for("inboxtest")), False)
for _leftover in ("brokentest", "nastytest"):
    _path = fileserver.inbox_path("%s%s" % (_leftover, imported.SUFFIX))
    if _path:
        os.remove(_path)
check("and so are the refused ones",
      [item["name"] for item in fileserver.inbox_files(imported.SUFFIX)
       if item["name"].endswith("test%s" % imported.SUFFIX)],
      [])
check("the catalog is back to what it was",
      any(entry.get("id") == "inboxtest" for entry in emulator_catalog.CATALOG),
      False)

_loop.close()


if __name__ == "__main__":
    summary()
