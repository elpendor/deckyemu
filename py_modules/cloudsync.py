"""Copying save data to and from the storage somebody signed into.

`cloudsave` owns the credentials and answers whether a remote works. This owns
the only thing that is ever *copied*, and the two are apart because a bug here
writes over somebody's saves and a bug there does not.

**Loose files, not an archive.** The backup that goes to another device is one
zip, and that is right for a file somebody carries around. It is wrong here: a
zip cannot be diffed, so every upload would send every save again, and after a
five-minute game that is a hundred megabytes over wifi to record a two-kilobyte
change. Loose files let rclone send what actually differs, which is the whole
reason this is per emulator rather than one bundle.

**Everything this writes is reachable from the panel.** The layout::

    <remote>:DeckyEmu/saves/<emulator id>/<what the emulator calls it>/...

is legible if somebody opens their storage in a browser, and that is a pleasant
side effect rather than the plan. It is not a route anything here depends on: a
Deck in Game Mode has no browser and no second device, so a folder that can only
be used from a laptop is a folder this plugin should not have made. That applies
to the safety copies under `REPLACED` as much as to the saves -- they are listed
on the restore screen, restored from there, and removed from here when they age
out. Nothing is left for a website to deal with.

**Nothing here deletes, and nothing here merges.** `rclone copy`, never `sync`:
a save removed on the Deck stays on the remote, because the alternative is that
one uninstall silently empties somebody's cloud backup. Both comparable cloud-save
plugins made the same call and say so in their own READMEs. What comes back down
is governed by `replace`, which is the same switch the local restore already
has -- off writes only what is missing here, on overwrites -- so the two ways of
restoring cannot mean different things.

**Where the switching question lands.** Saves go to whichever storage is in use;
restoring can read from any storage signed into. Nothing is ever moved between
two remotes, so choosing a different one cannot strand, duplicate or delete what
is on the old one -- it stays exactly as it was, and is still one press away on
the restore screen. Every comparable project holds one remote and answers this
by making you start again.
"""

import fnmatch
import glob
import json
import os
import hardware
import posixpath
import re
import shutil
import time

import appenv

import audit
import cloudsave
import savedata

#: The folder every Deck writes into, under whatever the remote's own root is.
#: Named rather than dumped at the top level: this is somebody's Dropbox, and a
#: plugin that scatters directories across it is a plugin they uninstall.
ROOT = "DeckyEmu/saves"

#: The same folder, spelled the only way a bucket may be spelled.
#:
#: **On S3 the first segment of a path is a bucket, and bucket names are
#: lowercase.** `DeckyEmu` is not a legal one, and what comes back when a copy
#: tries is `Failed to create file system for "s3:DeckyEmu/saves/retroarch/
#: saves": is a file not a directory` -- measured against a MinIO on the device,
#: where the same copy to `deckyemu/...` succeeds. Nothing in that sentence says
#: "bucket" or "lowercase", which is why this is written down here.
#:
#: One folder for every other provider and this one for the bucketed ones,
#: rather than lowercase everywhere: `DeckyEmu` is already the folder holding
#: saves in the storages people have been copying to, and renaming it would
#: strand them.
_BUCKET_ROOT = "deckyemu/saves"

#: Backends whose first path segment is a bucket rather than a folder. Only the
#: one this plugin offers; b2, GCS and Swift are the same shape if they are ever
#: added.
_BUCKETED = ("s3",)

#: Where a file that was about to be overwritten goes instead, in a folder named
#: for the moment it happened.
#:
#: **`copy` overwrites the destination, and that is a way to lose a save.** It
#: skips files that match and never deletes, which is what the module docstring
#: is about -- but a cloud copy that *differs* is replaced by the Deck's, and
#: "differs" includes "is newer than this one". Play on a second Deck, or press
#: this after restoring an older backup, and the better copy is gone with no
#: warning and nothing to go back to.
#:
#: So nothing is overwritten in place. rclone moves the old file here first,
#: keeping its path, and both comparable plugins reach the same rule by a
#: different route: the loser of a conflict is renamed, never destroyed. It has
#: A folder here is named `<emulator>-<when>`, which is the whole reason the
#: restore screen can say "RetroArch - 3 Sep, 22:10" rather than a bare
#: timestamp: one directory listing answers both questions. Reading the emulator
#: out of the folder's *contents* instead would be one network round trip per
#: snapshot -- five seconds each against Dropbox, measured -- to draw a list.
#:
#: It has to sit outside `ROOT` or rclone refuses it, which also keeps it out of
#: what `contents` reads back.
#:
#: **And it is read back from the Deck, not from a website.** A safety copy
#: somebody can only reach by opening Dropbox on a laptop is the escape hatch
#: this whole plugin exists to remove. Each folder under here holds the same
#: tree `ROOT` does, so `contents` and `pull_steps` read one exactly as they
#: read the other, and the restore screen offers them as what they are: the
#: state a copy replaced.
REPLACED = "DeckyEmu/replaced"

#: And its bucketed spelling, for the reason `_BUCKET_ROOT` gives.
_BUCKET_REPLACED = "deckyemu/replaced"


def root_of(remote):
    """Where `remote` keeps the live saves."""
    return (_BUCKET_ROOT if cloudsave.remote_kinds().get(remote) in _BUCKETED
            else ROOT)


def replaced_of(remote):
    """Where `remote` keeps what a copy set aside."""
    return (_BUCKET_REPLACED
            if cloudsave.remote_kinds().get(remote) in _BUCKETED else REPLACED)

#: Long enough to send a large emulator's save directory over a phone's wifi,
#: short enough that a remote that has stopped answering does not hold the
#: executor thread until the service is restarted. Measured against the thing
#: this
#: actually copies: memory cards and save states, tens of megabytes, not the
#: gigabytes an emulator's whole directory can reach.
TRANSFER_SECONDS = 900

#: Reading the index of what is up there talks to the network but moves nothing.
LIST_SECONDS = 90

#: How many replaced states to keep, and therefore how many exist.
#:
#: The two have to be the same number. Keeping more than the restore screen
#: offers would leave the rest reachable only through the storage provider's own
#: website, which is the second device this plugin exists to do without -- so
#: what is not listed is not kept.
#:
#: **Ten, because one of these is now a press rather than an emulator.** It was
#: five per emulator while a folder was named for one; a folder is a press now
#: -- see `snapshots` -- so the same five would have been five presses, and an
#: evening of playing three games would have pushed the first out. Ten presses
#: reaches back further than five did for anybody who plays one or two things,
#: and the rows scroll three at a time like every other list here.
KEEP = 10

#: What a path segment may be once it names a folder on somebody's cloud storage.
#: Emulator ids and root labels both come from the catalog rather than from
#: input, so this is a guard against a bad catalog entry rather than against an
#: attacker -- but it is the last point before a string becomes a path on a
#: remote, and `..` in one of those is worth refusing here rather than trusting
#: four layers of somebody else's software to refuse it.
_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


# Shared with the zip backup, so a folder has one name everywhere.
_slug = savedata.slug
_roots_of = savedata.roots_of
_file_root = savedata.file_root


def _only_for(source, segment):
    """rclone's half of a `saves` pattern: `--include` arguments, or none.

    A declared save may be a pattern, and the root behind it is the directory
    holding it -- so a copy of that root would take the whole directory with
    it. For a port that is its binary, its built archive and its logs, because
    a portable port keeps its saves beside itself.

    Matched back by segment rather than carried, so `_roots_of` stays a pair
    and everything unpacking it keeps working.
    """
    only = (source.get("only") or {})
    if not only:
        return []
    for (label, _path), (candidate, _same) in zip(source["roots"], _roots_of(source)):
        if candidate == segment and label in only:
            return ["--include", only[label]]
    return []


def _safe(*segments):
    """Join path segments for a remote, refusing anything that is not one."""
    for segment in segments:
        if not _SEGMENT.match(segment or ""):
            return ""
    return "/".join(segments)


def _sources(ids=None, empty=False):
    """The emulators this Deck could copy, narrowed to `ids` when given.

    `empty` includes an emulator that is installed but has no saves here yet.
    Copying up has nothing to send for one; bringing down is the whole point of
    it, and without this a port reinstalled after a removal was reported as
    "not installed here" with its saves left in the backup.
    """
    return [
        source for source in savedata._all_sources(empty)
        if ids is None or source["id"] in ids
    ]


def _excludes(source):
    """rclone's half of the rule `savedata` applies when it walks a directory.

    An emulator that declares no save directory contributes everything it keeps,
    minus the flatpak cache -- which on RPCS3 is the largest thing in the tree
    and is rebuilt on its own. Uploading it would be gigabytes of shader cache
    charged to somebody's Dropbox quota.
    """
    args = []
    # **`saves_except` never reached rclone.** It kept names out of the archive
    # and out of the record, and the copy up sent them anyway -- so the config
    # this field exists to hold back, the one that binds a controller by device
    # id, was sitting in the storage ready for another Deck to take.
    # And what describes the machine (`saves_machine`): a Deck's screen and
    # pad bindings arrived on a PC through here, and the PC's went back.
    names, folders = savedata.split_except(_kept_off(source))
    for name in names:
        args += ["--exclude", name, "--exclude", "**/%s" % name]
    for name in folders:
        args += ["--exclude", "%s/**" % name, "--exclude", "**/%s/**" % name]
    if not source.get("whole"):
        return args
    for name in savedata._SKIP_TOP:
        args += ["--exclude", "%s/**" % name]
    return args


def _counted(source, name):
    """Whether `name`, as a record spells it (`<root>/<path>`), is a file the
    cloud copies at all. Records written before a rule held it back still
    list it, and so does the storage."""
    _root, _, relative = name.partition("/")
    return not _held_back(source, relative or name)


def _kept_off(source):
    """Every rule that keeps a file out of the cloud: `saves_except`, which no
    copy carries, and `saves_machine`, which only the full backup does."""
    return tuple(source.get("except") or ()) + tuple(source.get("machine") or ())


def _held_back(source, relative):
    """Whether `_excludes` keeps `relative` (a path under one root) out."""
    parts = relative.split("/")
    names, folders = savedata.split_except(_kept_off(source))
    if any(fnmatch.fnmatch(parts[-1], rule) for rule in names):
        return True
    if any(fnmatch.fnmatch(part, rule) for part in parts[:-1] for rule in folders):
        return True
    return bool(source.get("whole")) and parts[0] in savedata._SKIP_TOP


#: How rclone decides whether two files are the same, and what it does not
#: bother to keep in step.
#:
#: **Measured on the device, and it was costing every push its whole payload.**
#: rclone's default is size-and-modification-time, and Dropbox cannot set a
#: modification time at all -- so it re-uploaded every file to stamp one, and
#: said so in the log: "Forced to upload files to set modification times on this
#: backend". Forty kilobytes of unchanged saves, on somebody's data plan, every
#: time a game closed.
#:
#: `--checksum` compares content instead, which every provider here can answer
#: without being sent anything, and `--no-update-modtime` says not to reach for
#: the timestamp when the content already matches. Nothing needs those
#: timestamps: what tells this Deck's uploads from another device's is the
#: record beside the saves -- see `compare`.
_BY_CONTENT = ["--checksum", "--no-update-modtime"]

#: What each storage can be compared by, once it has been asked. Hash support is
#: a fact about a backend and does not change under a running plugin.
_COMPARES: dict = {}

#: Backends whose reported hashes are a property of the dialect rather than of
#: the server behind it, so the report cannot be taken at face value.
_CLAIMED_HASHES = ("webdav",)


def _by_content(remote):
    """How a copy to `remote` should decide that a file has changed.

    **`--checksum` on a storage with no checksums is worse than not asking for
    it.** rclone says so and then does it: *"--checksum is in use but the source
    and destination have no hashes in common; falling back to --size-only"*. A
    save file is very often the same size after a session -- a memory card is
    fixed size, an `.srm` is fixed size -- so size-only means a changed save is
    read as unchanged and never copied. Measured against an FTP server on the
    device: the same ten-byte file, contents replaced, came back "Unchanged
    skipping" and the old copy stayed up there. With rclone's own defaults the
    same case reads "Modification times differ" and is copied.

    So the flags are asked for only where they mean something. Where a storage
    hashes, `--checksum` is still what makes Dropbox bearable -- see
    `_BY_CONTENT`. Where it does not, size and modification time is both what
    rclone falls back to anyway and what actually catches the change.

    An unanswered question is treated as "cannot hash", because of which way the
    two mistakes fall: comparing by time on a storage that could have hashed
    costs an upload that was not needed, and comparing by size on one that
    cannot hash costs the save.
    """
    if remote not in _COMPARES:
        learn_compare(remote)
    return _COMPARES.get(remote) or []


def learn_compare(remote):
    """Ask `remote` what it can be compared by, and remember the answer.

    Apart from `_by_content` and called before a copy is planned, because
    planning runs no subprocess -- that is what makes a plan something a test
    can read, and it is worth keeping. Hash support is a fact about a backend,
    so one answer serves every copy for the life of the plugin.
    """
    if remote in _COMPARES:
        return _COMPARES[remote]
    ok, output = cloudsave.rclone(
        ["backend", "features", "%s:" % remote], LIST_SECONDS)
    # **A lookup that could not run is not an answer, so it is not remembered.**
    # One launch made with the network down would otherwise pin the storage to
    # size-and-time comparison for the life of the plugin -- long after the
    # network came back, and with nothing on screen to say why. Size and time
    # is the right thing to fall back to for the copy in hand, since it is the
    # comparison that catches what `--checksum` misses where there are no
    # hashes; it is the wrong thing to conclude about the backend.
    if not ok:
        appenv.logger.info(
            "Could not ask %s what it can be compared by; this copy compares "
            "size and time, and the question is asked again next time", remote)
        return []
    hashes = []
    try:
        hashes = (json.loads(output) or {}).get("Hashes") or []
    except ValueError:
        hashes = []
    # **What WebDAV answers here is what its dialect claims, not what its server
    # does.** Under `owncloud` rclone reports md5 and sha1 because that dialect
    # can carry them; a server that does not send the headers has none, and
    # `--checksum` with no hash on either side falls back to comparing size --
    # which is the failure this whole function exists to avoid. Measured on the
    # device: the same file, contents replaced, "Unchanged skipping". Size and
    # modification time is what actually catches it there, and `owncloud` is
    # chosen precisely because it makes the timestamp available.
    if hashes and cloudsave.remote_kinds().get(remote) in _CLAIMED_HASHES:
        hashes = []
    if not hashes:
        appenv.logger.info(
            "%s offers no checksums; copies there compare size and time", remote)
    _COMPARES[remote] = list(_BY_CONTENT) if hashes else []
    return _COMPARES[remote]

#: How many files are in the air at once. The same trade as `_AT_ONCE` below,
#: which overlaps record reads for the same reason and lands on a similar
#: number: a provider handed fifty simultaneous requests starts refusing them.
#:
#: **Save data is hundreds of small files, and a small file is almost all
#: waiting.** Measured on the Deck against both storages, uploading sixty files
#: of 50 KiB -- the size the logs show real saves to be:
#:
#: ===============  ==========  ==========
#: transfers        Dropbox     pCloud
#: ===============  ==========  ==========
#: 4 (rclone's own)  50s         168s
#: 16                19s         --
#: 32                11s         11s
#: ===============  ==========  ==========
#:
#: The link was never the limit: one 40 MiB file went up in 12 seconds on the
#: same connection, which is 3.5 MiB/s, while sixty small ones managed 60 KiB/s
#: between them at the default. The time was spent on round trips, and round
#: trips overlap. Nothing was rate-limited at 32 on either provider.
#:
#: Not `--dropbox-batch-mode async`, which measured about the same as this and
#: reports a failed commit late or not at all. A copy that says it worked and
#: did not is the one outcome this whole feature exists to prevent, and the flag
#: would only ever help one of the four providers.
_FILES_AT_ONCE = ["--transfers", "32", "--checkers", "32"]

#: Asked of rclone so a copy can be watched rather than waited on. One line a
#: second on stderr, at a level that is logged, reading::
#:
#:     Transferred: 4.750 MiB / 13.061 MiB, 36%, 1.583 MiB/s, ETA 5s
#:
#: A percentage is the only part of it the panel draws, but the whole line is
#: worth logging: "it stopped at 36%" and "it was doing 40 KiB/s" are different
#: problems and the second is not visible from a bar.
_STATS = ["--stats", "1s", "--stats-one-line", "--stats-log-level", "NOTICE"]

#: The percentage out of one of those lines. Anchored to the comma so it cannot
#: match the ETA or a filename that happens to contain a number and a sign.
_PERCENT = re.compile(r",\s*(\d{1,3})%\s*,")

#: rclone stamps every line it logs with a date, a time and a level. None of the
#: three means anything on a Deck, but the level is worth reading on the way
#: past: it is what separates the sentence that explains a failure from the four
#: retry notices around it.
_STAMPED = re.compile(r"(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d)\s+(\w+)\s*:\s*")

#: How much of a reason to show. Long enough for a sentence from rclone, short
#: enough that it cannot push the dialog off the screen.
_REASON_CHARS = 160


def readable(text):
    """One sentence out of rclone's output, for a dialog rather than a log.

    What this replaced was five raw log lines with their timestamps, their
    levels and their retry counts pasted end to end -- six lines of red that
    said "directory not found" three times and buried what it was about.

    rclone's own convention is what makes this possible: it stamps every line
    with a level, so the run can be split back apart and the ERROR lines kept.
    The last of those is the one that names the thing that went wrong; the
    NOTICE lines around it are the retry counter and the stats ticking.
    """
    text = (text or "").strip()
    stamps = list(_STAMPED.finditer(text))
    if not stamps:
        return (text[:_REASON_CHARS] or "no output")

    lines = []
    for index, stamp in enumerate(stamps):
        end = stamps[index + 1].start() if index + 1 < len(stamps) else len(text)
        lines.append((stamp.group(2).upper(), text[stamp.end():end].strip()))

    # An attempt counter says how many times, never what. The reason it repeats
    # is on its own line and is the line worth keeping.
    complaints = [
        body for level, body in lines
        if level in ("ERROR", "CRITICAL", "FATAL") and not body.startswith("Attempt ")
    ]
    reason = (complaints or [body for _, body in lines] or ["no output"])[-1]
    if len(reason) > _REASON_CHARS:
        reason = reason[:_REASON_CHARS].rstrip() + "..."
    return reason


def percent_in(line):
    """The percentage rclone last reported, or None if that line held none."""
    found = _PERCENT.search(line or "")
    if not found:
        return None
    return max(0, min(100, int(found.group(1))))


def push_steps(remote, ids=None):
    """One rclone call per save root, ready to run. Returns (steps, error).

    Planning and running are apart because running is now streamed -- the panel
    draws a bar, so the copy has to be watched rather than waited on, and that
    has to happen on the event loop. What is worth pinning is which command
    lines get built, and a plan is something a test can read without a
    subprocess.

    Never `sync`: what is on the remote and not here stays. See the module
    docstring -- this is the same call both comparable plugins settled on, and
    for the same reason.

    Nothing is overwritten in place either: whatever this would replace is moved
    aside first, into one dated folder for the whole press. See `REPLACED` --
    without it, pressing this after restoring an old save quietly destroys the
    newer copy in the cloud.
    """
    if not cloudsave.valid_name(remote):
        return [], "That storage cannot be used."

    # One folder per emulator, named after it. A copy after a game closes only
    # ever covers one emulator anyway -- it is the emulator that was played --
    # so this costs nothing there, and it is what lets the restore screen say
    # which saves a snapshot holds without opening it.
    when = time.strftime("%Y%m%d-%H%M%S")

    listed = _sources(ids)
    if not listed:
        return [], "There are no saves to copy yet."

    steps = []
    for source in listed:
        for segment, path in _roots_of(source):
            target = _safe(source["id"], segment)
            if not target:
                appenv.logger.warning(
                    "Cloud push skipped %s: not a usable folder name", source["id"])
                continue
            command = cloudsave.argv(
                ["copy", path, "%s:%s/%s" % (remote, root_of(remote), target),
                 "--backup-dir", "%s:%s/%s/%s" % (
                     remote, replaced_of(remote), when, target),
                 # A save up there newer than this Deck's is left alone: an
                 # older one replaced a newer one on a real Deck.
                 "--update"]
                + _only_for(source, segment)
                + _excludes(source) + _by_content(remote) + _FILES_AT_ONCE + _STATS
            )
            if not command:
                return [], "The cloud transfer tool is missing."
            steps.append({"id": source["id"], "name": source["name"], "argv": command})
    if not steps:
        return [], "There are no saves to copy yet."
    return steps, ""


def _split_stamp(name):
    """`retroarch-20260903-145100` as (emulator, "3 Sep, 22:10").

    The date half is read from the last two pieces rather than the first, since
    an emulator id may have a `-` in it -- `xenia-canary` does.
    """
    pieces = name.rsplit("-", 2)
    if len(pieces) == 2:
        # Kept before the folders carried an emulator name: the whole name is
        # the date. Still read, so the row says "3 Sep, 21:24" rather than
        # showing somebody a raw stamp. Which emulator it holds is inside it.
        emulator, day, clock = "", pieces[0], pieces[1]
    elif len(pieces) == 3:
        emulator, day, clock = pieces
    else:
        return "", name
    try:
        when = time.strptime("%s-%s" % (day, clock), "%Y%m%d-%H%M%S")
    except ValueError:
        return "", name
    return emulator, time.strftime("%d %b, %H:%M", when).lstrip("0")


def snapshots(remote, keep=KEEP):
    """The states a copy replaced, newest first. Returns (list, error).

    Capped at `KEEP`, which is also how many are kept -- see that constant. The
    cap hides nothing: `prune` removes what falls past it.
    """
    if not cloudsave.valid_name(remote):
        return [], "That storage cannot be used."
    ok, output = cloudsave.rclone(
        ["lsjson", "%s:%s" % (remote, replaced_of(remote)), "--dirs-only"],
        LIST_SECONDS,
    )
    if not ok:
        # Nothing has ever been replaced. Not an error: it is the ordinary
        # state of a remote nobody has overwritten anything on.
        if "not found" in output.lower():
            return [], ""
        return [], output
    try:
        entries = json.loads(output or "[]")
    except ValueError:
        return [], "The storage answered with something unreadable."

    listed = []
    for entry in entries:
        name = entry.get("Name") or ""
        if not _SEGMENT.match(name):
            continue
        emulator, when = _split_stamp(name)
        listed.append({
            "stamp": name,
            "emulator": emulator,
            # What the row reads: which saves, and when they were set aside.
            "label": "%s - %s" % (name_of(emulator), when) if emulator else when,
            "when": when,
        })
    listed.sort(key=lambda one: one["stamp"].rsplit("-", 2)[-2:], reverse=True)
    if not keep:
        return listed, ""
    # Counted per press, because a press is what a folder is now. It used
    # to be counted per emulator, which the folder names carried and which
    # is why one press left fourteen rows. `KEEP` is larger to pay for it:
    # further back than before for anybody who plays one or two things,
    # less for somebody alternating between many. The alternative was
    # reading every folder to find out what it held, once per copy, which
    # is the sort of cost that turns a copy after a game into a wait.
    return listed[:keep], ""


def prune(remote, keep=KEEP):
    """Remove replaced states past the newest `keep`. Returns how many went.

    The one thing here that deletes from somebody's storage, and it is bounded
    to what this plugin made: folders under `REPLACED`, named as a timestamp,
    older than the ones the restore screen is offering. Saves are never touched
    -- see the module docstring.

    It runs after a copy rather than on a schedule, because that is the moment a
    new one is made and the moment somebody is watching. A failure is logged and
    swallowed: the copy worked, and tidying up afterwards is not a reason to
    tell somebody their saves did not go.
    """
    listed, error = snapshots(remote, keep=0)
    if error:
        return 0
    within, _ = snapshots(remote, keep=keep)
    kept = {one["stamp"] for one in within}
    gone = 0
    for old in [one for one in listed if one["stamp"] not in kept]:
        where = "%s:%s/%s" % (remote, replaced_of(remote), old["stamp"])
        ok, output = cloudsave.rclone(["purge", where], LIST_SECONDS)
        # The only thing in this plugin that deletes anything on a storage.
        audit.record("purge", remote=remote, path=where, ok=bool(ok),
                     why="older than the %d kept" % keep)
        if ok:
            gone += 1
        else:
            appenv.logger.warning(
                "Could not remove replaced copy %s: %s", old["stamp"], output)
    if gone:
        appenv.logger.info("Removed %d replaced cop(ies) from %s", gone, remote)
    return gone


def _root_for(remote, stamp=""):
    """Which tree to read: the live saves, or the state one copy replaced."""
    if not stamp:
        return root_of(remote)
    if not _SEGMENT.match(stamp):
        return ""
    return "%s/%s" % (replaced_of(remote), stamp)


def _index(remote, stamp="", under=""):
    """Every file under one of our folders on `remote`, as rclone reports them.

    `under` narrows it to one emulator, and doing so is worth real time:
    measured on the device against Dropbox, listing the whole saves tree is
    14.5 seconds and one emulator's subtree is 5. `--fast-list` changes neither
    -- the cost is per-directory API latency, not the listing strategy -- so the
    only way to spend less is to ask for less.

    **Every path comes back as `<emulator>/<root>/<file>`, whatever was asked
    for.** A scoped listing leaves the emulator off, and a snapshot under
    `REPLACED` never had it -- it is in the folder name. Putting it back here
    means one shape for every caller instead of three of them remembering which
    kind of listing they asked for.
    """
    root = _root_for(remote, stamp)
    if not root:
        return False, [], "That is not a copy this can read."
    # What the listing will leave off the front of every path.
    missing_level = ""
    if stamp:
        missing_level = _split_stamp(stamp)[0]
    if under:
        if not _SEGMENT.match(under):
            return False, [], "That is not a copy this can read."
        root = "%s/%s" % (root, under)
        missing_level = under
    ok, output = cloudsave.rclone(
        ["lsjson", "%s:%s" % (remote, root), "--recursive", "--files-only"],
        LIST_SECONDS,
    )
    if not ok:
        # An empty folder and a remote that has never been written to are the
        # same answer here, and rclone says "directory not found" for both.
        if "not found" in output.lower():
            return True, [], ""
        return False, [], output
    try:
        entries = json.loads(output or "[]")
    except ValueError:
        return False, [], "The storage answered with something unreadable."
    if not isinstance(entries, list):
        return True, [], ""
    if missing_level:
        for entry in entries:
            entry["Path"] = "%s/%s" % (missing_level, entry.get("Path") or "")
    return True, entries, ""


#: How many records to read at once.
#:
#: They are separate files on a storage that answers each in about two seconds,
#: so this is latency to overlap rather than work to divide. Measured on the
#: device: fourteen emulators one after another is half a minute, and all at
#: once is 3.6 seconds. Bounded anyway -- a provider given fifty simultaneous
#: requests starts refusing them, and fourteen at once has been fine here.
_AT_ONCE = 16


def _emulators_up_there(remote, seconds):
    """Which emulators have a folder on `remote`. One cheap listing.

    Names only, not contents: measured at 1.1 seconds against Dropbox where
    listing every file underneath is 14.2.
    """
    ok, output = cloudsave.rclone(
        ["lsjson", "%s:%s" % (remote, root_of(remote)), "--dirs-only"], seconds)
    if not ok:
        if "not found" in output.lower():
            return [], ""
        return [], output
    try:
        entries = json.loads(output or "[]")
    except ValueError:
        return [], "The storage answered with something unreadable."
    return [e.get("Name") or "" for e in entries
            if _SEGMENT.match(e.get("Name") or "")], ""


def listed_on(remote, stamp=""):
    """Which emulators have saves on `remote`, named for a person. One listing.

    **The rows come first and their figures follow.** Describing one emulator
    is a tree walk -- 4.7 seconds against Dropbox, the same whether it is asked
    as `lsjson`, `size`, or with `--fast-list`, and the provider throttles them
    when they run at once, so fourteen of them is eleven and a half seconds. All
    of that used to happen before anything appeared. The names alone are one
    cheap listing, which is 1.1 seconds, and each row can then say what it holds
    when its own answer arrives.
    """
    if not cloudsave.valid_name(remote):
        return [], "That storage cannot be used."
    if stamp:
        emulator = _split_stamp(stamp)[0]
        if emulator:
            return [emulator], ""
        # A copy kept before the folders were named carries the emulator in its
        # paths instead of in its name, and may hold more than one. Reading it
        # costs a request, which is why the named ones do not pay for it -- but
        # a snapshot is one press worth of saves, so it is a cheap one.
        ok, entries, error = _index(remote, stamp)
        if not ok:
            return [], error or "The storage did not answer."
        found = []
        for entry in entries:
            name, _, rest = (entry.get("Path") or "").partition("/")
            if rest and name not in found:
                found.append(name)
        return found, ""
    return _emulators_up_there(remote, LIST_SECONDS)


def describe_one(remote, source_id, stamp=""):
    """One emulator's row: what is up there, and how much of it is here.

    The record beside its saves answers this without a walk. An emulator put up
    before records existed has none, so it is listed -- which is the slow case
    and the reason a caller should ask for these one at a time rather than
    waiting on all of them.
    """
    files = _files_up_there(remote, source_id, stamp)
    rows = _rows_from({source_id: files})
    return rows[0] if rows else {}


def _files_up_there(remote, source_id, stamp=""):
    """`{name: size}` for one emulator, as the storage holds it.

    The record beside its saves answers this without a walk. An emulator put up
    before records existed has none, and a dated copy never had one, so both
    fall back to listing -- which is the slow case and the reason a caller
    should ask for these one at a time rather than waiting on all of them.
    """
    if not cloudsave.valid_name(remote) or not _SEGMENT.match(source_id or ""):
        return {}
    files = {}
    if stamp:
        ok, entries, _ = _index(remote, stamp)
        for entry in (entries if ok else []):
            emulator, _, rest = (entry.get("Path") or "").partition("/")
            if rest and emulator == source_id:
                files[rest] = entry.get("Size") or 0
        return files
    state, problem = _remote_state(remote, source_id, LIST_SECONDS)
    if state and not problem:
        return {name: (said or {}).get("size") or 0
                for name, said in (state.get("files") or {}).items()}
    ok, entries, _ = _index(remote, "", source_id)
    return {
        (entry.get("Path") or "").partition("/")[2]: entry.get("Size") or 0
        for entry in (entries if ok else [])
        if "/" in (entry.get("Path") or "")
    }


#: Left over the free space, so a restore cannot be the thing that fills a Deck
#: up. The same margin the unpacker keeps for the same reason.
_SPACE_MARGIN = 256 * 1024 * 1024


def _room(bytes_count):
    """A size somebody reads on a dialog. Saves are megabytes, not gigabytes."""
    if bytes_count >= 1e9:
        return "%.1f GB" % (bytes_count / 1e9)
    return "%.0f MB" % (bytes_count / 1e6)


def room_for(remote, ids=None, replace=False, stamp=""):
    """Whether what is about to come down fits on this Deck. (ok, error).

    Counted file by file rather than as a total, because the total is almost
    never what a restore writes: restoring what is missing skips every file
    already here, and replacing one only needs the difference between the two
    versions. A whole-set number would refuse a restore that replaces 5 GB of
    saves with 5 GB of saves on a Deck with a gigabyte free.

    Per filesystem, not per Deck: an emulator whose saves live on the SD card is
    the case where one number for everything is wrong in the dangerous
    direction.

    **Not knowing is not a reason to refuse.** A storage that will not answer,
    or a root that cannot be measured, leaves the copy to report a full disk
    itself -- which it does perfectly well. This exists to say so before the
    copy, not to be the only thing that can.
    """
    needed = {}
    for source in _sources(ids, True):
        landing = dict(_roots_of(source))
        for name, size in _files_up_there(remote, source["id"], stamp).items():
            root, _, rest = name.partition("/")
            here = landing.get(root)
            if not here or not rest:
                continue
            target = (here if _file_root(here, source)
                      else os.path.join(here, *rest.split("/")))
            try:
                already = os.path.getsize(target)
            except OSError:
                already = -1
            if already >= 0 and not replace:
                # `--ignore-existing` will not fetch it, so it costs nothing.
                continue
            needed[here] = needed.get(here, 0) + max(
                0, int(size or 0) - max(already, 0))

    for path, wanted in needed.items():
        if not wanted:
            continue
        at = path
        while at and not os.path.isdir(at):
            parent = os.path.dirname(at)
            if parent == at:
                break
            at = parent
        try:
            free = shutil.disk_usage(at).free
        except OSError:
            continue
        if wanted + _SPACE_MARGIN > free:
            return False, (hardware.say("There is not enough room on this Deck: bringing "
                           "these saves down needs %s and %s is free.")
                           % (_room(wanted), _room(free)))
    return True, ""


_rows_from = savedata.rows_from


#: What every copy up leaves beside the saves, and what every launch reads.
#:
#: **Because provider metadata is not something to build on.** Dropbox cannot
#: set a modification time at all -- rclone re-uploads a file to stamp it, and
#: says so in the log -- pCloud has the same limitation, S3 keeps it as metadata
#: that a copy rewrites, and SFTP just works. A comparison resting on those
#: behaves differently on every service somebody might choose, which is not what
#: "cloud saves" can mean.
#:
#: So the only numbers compared are ones written here: what was uploaded, how
#: big each file was, when this Deck's clock said it happened, and which Deck
#: did it. Every provider stores a JSON file identically.
STATE_FILE = ".deckyemu-state.json"

#: Where the same record is kept on this side, so "did somebody else write to
#: the storage since we last did?" is one comparison rather than a guess.
STATE_DIR = os.path.join(appenv.SETTINGS_DIR, "cloudstate")

#: How long the check before a launch may take.
#:
#: **This is the number that decides whether launching a game got slower.** It
#: is not a timeout for a slow network so much as a promise: whatever the
#: storage is doing, the game starts within about this long.
#:
#: **Six was too tight, and the storage it failed on failed every time.**
#: Measured on the device against the record this check actually reads, three
#: runs each: pCloud 8.5s, 8.5s, 8.5s; Dropbox 2.2s, 2.4s, 2.1s. So on pCloud
#: the check never once completed -- every launch logged "rclone did not answer
#: in time" and no save was ever brought down before a game, silently. A number
#: chosen from the fastest storage tested is a feature that only works there.
#:
#: Twelve fits the slowest measured with room over it. It is not a cost anybody
#: pays on a good connection: the answer arrives when it arrives, and Dropbox's
#: two seconds is unaffected. Being offline still costs under a second, because
#: that is decided by `_LAUNCH_FAST` rather than by this.
BEFORE_PLAY_SECONDS = 12

#: What the launch check adds to its one request, so that having no network
#: costs a moment instead of the whole budget above.
#:
#: **Offline, rclone does not fail -- it waits.** Measured on the device with
#: wifi off: the check spent all six seconds and ended on "rclone did not answer
#: in time", because the defaults retry three times over a sixty-second connect
#: timeout, so nothing had given up by the time the deadline arrived. Every
#: launch made away from a network paid that. With these it answers in well
#: under a second and the game starts.
#:
#: Only the launch check, and only because the fallback here is "play with the
#: saves on this Deck" -- an outcome nobody minds. Reading the same record for
#: the restore screen keeps rclone's own retries: there a spurious failure is a
#: dialog saying it could not read the storage, and one retry is cheaper than
#: that.
_LAUNCH_FAST = ["--retries", "1", "--low-level-retries", "1",
                "--contimeout", "3s", "--timeout", "5s"]


def _device():
    """Which Deck this is, as far as a storage needs to know.

    Not a fingerprint and not stable across a reinstall -- it only has to tell
    "this Deck" from "some other device", and it is written into a file in
    somebody's own storage, so it says nothing about the machine.
    """
    path = os.path.join(STATE_DIR, "device")
    try:
        with open(path, encoding="utf-8") as handle:
            found = handle.read().strip()
        if found:
            return found
    except OSError:
        pass
    # Only a label in a record, but a desktop that called itself a Deck there
    # would be the one place it still did.
    made = "%s-%s" % ("deck" if hardware.detect().get("deck") else "pc",
                      os.urandom(4).hex())
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(made)
    except OSError as error:
        appenv.logger.warning("Could not keep a device name: %s", error)
    return made


def _local_files(source):
    """Every save file of one emulator, as `<root>/<relative>`: (size, mtime)."""
    listed = {}
    skip = savedata._SKIP_TOP if source.get("whole") else ()
    # The same names the backup leaves behind. A config that shares a folder
    # with the saves is not a save, and syncing one carries another device's
    # controller bindings onto this one.
    except_names = _kept_off(source)
    # A pattern's root is the directory holding it, so the filter has to come
    # along or the whole directory counts as saves. Built once, not per root.
    only = source.get("only") or {}
    by_segment = {seg: label for (label, _p), (seg, _q)
                  in zip(source["roots"], _roots_of(source))} if only else {}
    for segment, path in _roots_of(source):
        for absolute, relative in savedata._walk(
                path, skip, except_names, only.get(by_segment.get(segment), ())):
            try:
                found = os.stat(absolute)
            except OSError:
                continue
            listed["%s/%s" % (segment, relative.replace(os.sep, "/"))] = (
                found.st_size, int(found.st_mtime))
    return listed


def _state_of(source, carry=None):
    """What this Deck would upload, in the shape the record keeps it.

    `carry` is the previous record, and with it this answers a different
    question: not what this Deck has, but what the storage will hold once the
    copy lands. **The two are not the same, and the difference lost a save.**

    A copy up is `copy`, never `sync`, so a file that no longer exists here is
    left alone up there. The record written beside the saves is the restore
    screen's whole index -- a walk of the storage costs 4.7 seconds per
    emulator, which is why it is read instead of measured -- and rewriting it
    from the local side alone made that file invisible. It sat in Dropbox while
    the screen said *all of them already on this Deck*, true of the index and
    not of the storage.

    Only the copy beside the saves carries this. The one kept here stays a
    record of what this Deck sent, because that is what `changed_since_push`
    compares, and there a save that is no longer here has to read as a change.
    """
    files = {name: {"size": size, "mtime": mtime}
             for name, (size, mtime) in _local_files(source).items()}
    for name, said in ((carry or {}).get("files") or {}).items():
        if name not in files and isinstance(said, dict):
            files[name] = said
    return {
        "device": _device(),
        "at": int(time.time()),
        "files": files,
    }


def _mine_path(source_id):
    return os.path.join(STATE_DIR, "%s.json" % source_id)


def read_mine(source_id):
    """The record of what this Deck last put up for one emulator, or {}."""
    try:
        with open(_mine_path(source_id), encoding="utf-8") as handle:
            found = json.load(handle)
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep_mine(source_id, state, remote=""):
    """Keep this Deck's copy of a record, noting which storage it went to.

    **The storage is part of "have we sent this".** Without it, choosing a
    different storage -- or a second account of the same service -- left the
    Deck believing its saves were already up there: the copy after a game found
    nothing changed and skipped, and nothing said the new storage was empty.
    The name is kept only on this side; what goes up is unchanged, because the
    name is this Deck's own rclone label and means nothing on another device.
    """
    if remote:
        state = dict(state, remote=remote)
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(_mine_path(source_id), "w", encoding="utf-8") as handle:
            json.dump(state, handle)
    except OSError as error:
        appenv.logger.warning("Could not keep the cloud record: %s", error)


def changed_since_push(source_id, remote=""):
    """Whether this emulator's saves differ from what was last put up.

    **A game closing is not evidence that anything was written.** Steam counts
    an app as running while its launcher script is still deciding what to do, so
    a launch the two-games gate refused, a launch somebody declined at the save
    conflict, and a game that failed to start all look exactly like a session
    that ended. Every one of them was uploading, and the upload rewrote the
    record beside the saves -- which, in the conflict case, quietly did the
    thing the dialog had just been used to decline.

    So the question asked after a game is not "did something close" but "is any
    of this different". Answered from `os.stat` against the record kept here:
    no network, no provider, and no upload at all when a session wrote nothing.
    """
    source = next(
        (one for one in savedata._all_sources() if one["id"] == source_id), None)
    if source is None:
        return False
    mine = read_mine(source_id)
    # Never uploaded. Everything is new by definition.
    if not mine:
        return True
    # Uploaded, but not to the storage being asked about -- so as far as that
    # one is concerned this is the same as never. Only when the record says
    # which: one written before records carried the name is left alone rather
    # than re-uploading everything on this Deck the first time it updates.
    if remote and mine.get("remote") and mine["remote"] != remote:
        return True
    was = mine.get("files") or {}
    now = _local_files(source)
    # Only what is still copied. A record written before a file was held back
    # (`saves_machine`) still names it, and every emulator whose settings
    # stopped travelling read as changed on every device that updated.
    was = {name: said for name, said in was.items() if _counted(source, name)}
    if set(was) != set(now):
        return True
    for name, (size, mtime) in now.items():
        said = was.get(name) or {}
        if said.get("size") != size or said.get("mtime") != mtime:
            return True
    return False


#: How far apart two records' times for one file may be and still be the same
#: file. **Dropbox keeps whole seconds and rounds; this module truncates.** A
#: Deck's save at 23:46:02.6 is recorded 02 by the Deck, stored as 03 by
#: Dropbox, and lands on another device at 03 when it is downloaded --
#: measured on Ryujinx saves restored onto a PC, every one exactly a second
#: apart, same sizes. Only for comparing another device's record with the
#: files here: this machine's own record comes from the same `stat` and stays
#: exact.
_CLOCK_SLACK = 1


def _same_as(said, size, mtime):
    """Whether another device's record of a file says it is this one."""
    if not isinstance(said, dict) or said.get("size") != size:
        return False
    try:
        return abs(int(said.get("mtime") or 0) - int(mtime)) <= _CLOCK_SLACK
    except (TypeError, ValueError):
        return False


def adopt_matching(remote, ids=None):
    """After a full restore: take the storage's record as this machine's own
    for every emulator whose saves here are exactly what it lists. Returns the
    ids taken.

    **A restore made every save look unsent.** It brings another device's saves
    while this machine's record of what it sent stays (`cloudstate` is never
    restored), so every emulator read as changed -- fourteen of them, measured,
    on a PC restored from a Deck that had sent the same files to the same
    Dropbox an hour before. Where every file here matches the record by size
    and time, there is nothing to send and nothing to ask at launch, so the
    record is adopted: its device and time, so a launch sees no other device,
    and this machine's own list of files, which `changed_since_push` compares.
    Anything that differs is left as it was and still waits, which is true.
    """
    from concurrent.futures import ThreadPoolExecutor

    def one(source):
        here = _local_files(source)
        if not here or not changed_since_push(source["id"], remote):
            return ""
        theirs, error = _remote_state(remote, source["id"], LIST_SECONDS)
        listed = (theirs or {}).get("files") or {}
        if error or not listed:
            return ""
        for name, (size, mtime) in here.items():
            if not _same_as(listed.get(name), size, mtime):
                return ""
        _keep_mine(source["id"], {
            "device": theirs.get("device") or "", "at": int(theirs.get("at") or 0),
            "files": {name: {"size": size, "mtime": mtime}
                      for name, (size, mtime) in here.items()},
        }, remote)
        return source["id"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        return [found for found in pool.map(one, _sources(ids)) if found]


def waiting_to_go(ids=None, remote="", covered=(), last_remote=""):
    """Emulators holding saves newer than the last copy this Deck sent up.

    **The gap this closes.** A copy after a game covers the emulator that was
    played, and nothing else ever retries: a copy that failed while the Deck was
    offline is sent by the next game *of that emulator* to close, so playing
    something else for a fortnight leaves the save nowhere but here. Turning the
    automatic copy off does the same thing deliberately. Neither said so
    anywhere, and the only cure -- pressing the copy button -- is one nobody
    presses without a reason to.

    The same comparison the copy after a game makes, for the same reason: local
    `os.stat` against the record kept here, so this costs no network and can be
    asked whenever a screen wants it.

    An emulator that has never been copied counts only if it has saves. Without
    that, every emulator installed and never played is listed as waiting, which
    is a list of things there is nothing to do about.
    """
    found = []
    for source in _sources(ids):
        if not _local_files(source):
            continue
        if not changed_since_push(source["id"], remote):
            continue
        # **Waiting through a copy is a different fact from waiting.** Between
        # quitting a game and the copy finishing, every save is waiting; that is
        # the feature working and worth nobody's attention. But a copy after a
        # game only covers the emulator that was played, so one still waiting
        # after a copy that did not carry it is one nothing is going to pick up
        # -- a storage that stopped accepting saves, or an emulator nobody has
        # opened since it last failed.
        #
        # **Asked as "was it in the last copy", not by comparing times.** The
        # first version compared this emulator's record with the moment of the
        # last copy, and every emulator failed it: the record goes up first and
        # the stamp is written after the rest of the bookkeeping, four seconds
        # later on the device -- so an emulator was overdue the instant its
        # files changed, including the one whose own copy had just run. It
        # showed up as the panel announcing uncopied saves seconds after a game
        # was opened, which is exactly the ordinary wait this is meant to
        # ignore.
        # **Both facts, or nothing is said.** A copy has to have happened and
        # left a list of what it carried, and that copy has to have gone to
        # this storage. Anything less is a Deck that cannot answer the
        # question, and the answer to a question you cannot answer is silence:
        # an install updating from a version that recorded neither, and a
        # storage set up a minute ago, look identical from here and neither is
        # a fault. Written first with "or we do not know which storage", which
        # is how a storage added ten minutes earlier had every emulator but the
        # one just played called uncopied -- on a list carried over from a copy
        # that went somewhere else entirely.
        told = bool(covered) and bool(last_remote) and last_remote == remote
        found.append({
            "id": source["id"],
            "name": source["name"],
            "overdue": told and source["id"] not in (covered or ()),
        })
    return found


def _write_record(remote, source_id, state):
    """Put `state` beside one emulator's saves. Returns (ok, error)."""
    staged = os.path.join(STATE_DIR, "%s.uploading" % source_id)
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(staged, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(state, sort_keys=True))
    except OSError as error:
        return False, str(error)
    ok, output = cloudsave.rclone(
        ["copyto", staged,
         "%s:%s/%s/%s" % (remote, root_of(remote), source_id, STATE_FILE)],
        LIST_SECONDS,
    )
    try:
        os.remove(staged)
    except OSError:
        pass
    return ok, "" if ok else output


def record_push(remote, source_id):
    """Write the record of what was just uploaded, both sides. (ok, error).

    Both, and the same bytes: the storage's copy says what is up there, and this
    Deck's copy says what *it* put there. A launch compares the two, and a
    difference means another device wrote since -- which is the only question
    worth asking, and it is answered without consulting a provider for anything
    but a file it was handed.
    """
    source = next(
        (one for one in savedata._all_sources() if one["id"] == source_id), None)
    if source is None or not _SEGMENT.match(source_id):
        return False, ""

    # Read before `_keep_mine` replaces it: what went up last time is the best
    # account of what the storage still holds, and it costs no network call.
    state = _state_of(source)
    ok, error = _write_record(
        remote, source_id, _state_of(source, read_mine(source_id)))
    if ok:
        _keep_mine(source_id, state, remote)
    return ok, error


def record_pushes(remote, source_ids):
    """The same, for every emulator one copy covered. One rclone run.

    **Measured, and it was a minute spent with the bar already at 100%.** The
    records go up after the last save does, so whatever they cost is paid at the
    end of a copy that looks finished. One `copyto` each is one process, one
    sign-in and one round trip each: fourteen of them took 70 seconds against
    Box. Staged into a tree and sent as a single `copy`, the same fourteen
    records took 22.

    One emulator is the ordinary case -- a copy after a game covers the
    emulator that was played -- and it stays on `record_push`, which is the same
    thing without the staging directory.

    All or nothing on this Deck's side: a partial write is a record claiming an
    upload happened, and the next launch believes it. If the copy fails, nothing
    is kept and the next one writes them all again.
    """
    wanted = [one for one in dict.fromkeys(source_ids or []) if _SEGMENT.match(one or "")]
    if not wanted:
        return True, ""
    if len(wanted) == 1:
        return record_push(remote, wanted[0])
    if not cloudsave.valid_name(remote):
        return False, "That storage cannot be used."

    known = {one["id"]: one for one in savedata._all_sources()}
    staging = os.path.join(STATE_DIR, "uploading")
    states = {}
    shutil.rmtree(staging, ignore_errors=True)
    try:
        for source_id in wanted:
            source = known.get(source_id)
            if source is None:
                continue
            state = _state_of(source)
            folder = os.path.join(staging, source_id)
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, STATE_FILE), "w", encoding="utf-8") as handle:
                # The storage's copy names what will be up there, this Deck's
                # names what it sent. See `_state_of`.
                handle.write(json.dumps(
                    _state_of(source, read_mine(source_id)), sort_keys=True))
            states[source_id] = state
    except OSError as error:
        shutil.rmtree(staging, ignore_errors=True)
        return False, str(error)
    if not states:
        shutil.rmtree(staging, ignore_errors=True)
        return True, ""

    ok, output = cloudsave.rclone(
        ["copy", staging, "%s:%s" % (remote, root_of(remote))] + _FILES_AT_ONCE,
        TRANSFER_SECONDS,
    )
    shutil.rmtree(staging, ignore_errors=True)
    if ok:
        for source_id, state in states.items():
            # With the storage, as `record_push` keeps it: without, a switch
            # left every record naming the one before.
            _keep_mine(source_id, state, remote)
    return ok, "" if ok else output


def _identity(state):
    """Which upload a record is, as the pair that names it."""
    return {"device": (state or {}).get("device") or "",
            "at": int((state or {}).get("at") or 0)}


def remember_answer(source_id, theirs):
    """Record that a save conflict against `theirs` has been settled.

    **"Keep this Deck's" has to be remembered or it is not an answer.** Nothing
    about the files changes when somebody chooses their own copy -- so the next
    launch compares the same two records, finds the same disagreement, and asks
    the same question. A decision that has to be made again every time is not a
    decision, it is a nag.

    What is remembered is which upload was declined, not "stop asking": another
    device writing again is a new state and a new question. The record is
    dropped the moment this Deck uploads, because that upload settles it for
    real.
    """
    mine = read_mine(source_id)
    if not mine:
        return
    mine["answered"] = _identity(theirs)
    _keep_mine(source_id, mine)


def everything_local(source_id):
    """Every file this Deck holds for one emulator, as `preserve_local` names them.

    For the copy taken before a restore replaces the lot: what that overwrites
    is not a list somebody handed us, it is whatever is here.
    """
    source = next(
        (one for one in savedata._all_sources() if one["id"] == source_id), None)
    return sorted(_local_files(source)) if source else []


def preserve_steps(remote, source_id, names, when=""):
    """The copy that keeps `names` aside, planned rather than run. (steps, error).

    The same call `preserve_local` makes, in the shape `_stream_cloud` runs --
    so a copy taken before a restore replaces things reports itself file by
    file, like every other copy. Blocking through `preserve_local` was a bar
    that could not move for as long as the upload took, which on a full restore
    is every save on the Deck.

    `when` names the folder, and is passed in so that one press produces one
    dated row however many emulators it covers.
    """
    source = next(
        (one for one in savedata._all_sources() if one["id"] == source_id), None)
    if source is None or not _SEGMENT.match(source_id) or not names:
        return [], ""
    if not cloudsave.valid_name(remote):
        return [], "That storage cannot be used."

    aside = "%s:%s/%s/%s" % (
        remote, replaced_of(remote), when or time.strftime("%Y%m%d-%H%M%S"),
        source_id)
    roots = {segment: path for segment, path in _roots_of(source)}

    wanted = {}
    for name in names:
        segment, _, relative = name.partition("/")
        if relative and segment in roots:
            wanted.setdefault(segment, []).append(relative)

    audit.record("keeping", remote=remote, emulator=source_id,
                 files=len(names), into=aside, how="before a replace")

    steps = []
    for segment, relatives in sorted(wanted.items()):
        listing = os.path.join(STATE_DIR, "%s-%s.keeping" % (source_id, segment))
        try:
            os.makedirs(STATE_DIR, exist_ok=True)
            with open(listing, "w", encoding="utf-8") as handle:
                handle.write("\n".join(relatives))
        except OSError as error:
            return [], str(error)
        command = cloudsave.argv(
            ["copy", roots[segment], "%s/%s" % (aside, segment),
             "--files-from", listing]
            + _by_content(remote) + _FILES_AT_ONCE + _STATS)
        if not command:
            return [], "The cloud transfer tool is missing."
        steps.append({"id": source_id, "name": source["name"], "argv": command,
                      "keeping": True, "listing": listing})
    return steps, ""


def preserve_local(remote, source_id, names):
    """Put this Deck's copies of `names` beside the other replaced ones. (ok, error).

    **The other half of a promise that was only half kept.** A copy *up* moves
    whatever it would overwrite into `REPLACED` first, so nothing this plugin
    does automatically can destroy a save in the cloud. Taking the cloud's copy
    at a conflict overwrites files here instead -- and those are, by definition,
    the versions the cloud does *not* have. Without this they were the one thing
    the feature could destroy, under a dialog saying neither answer loses
    anything.

    They go to the same folder everything else preserved goes to, so the restore
    screen lists them with no new idea and no new screen: they are simply
    another "Replaced <date>" row.

    One call per save root rather than one per file, with the names handed to
    rclone in a file -- a conflict over twenty memory cards should not be twenty
    round trips in front of a game that is waiting.
    """
    source = next(
        (one for one in savedata._all_sources() if one["id"] == source_id), None)
    if source is None or not _SEGMENT.match(source_id) or not names:
        return True, ""

    # `replaced_of`, not the constant: on a storage whose first path segment is
    # a bucket the constant is not a legal name, so this copy fails -- and this
    # copy is the only thing standing between somebody's saves and the overwrite
    # that follows it. It was the constant until an audit went looking.
    aside = "%s:%s/%s/%s" % (
        remote, replaced_of(remote), time.strftime("%Y%m%d-%H%M%S"), source_id)
    roots = {segment: path for segment, path in _roots_of(source)}

    wanted = {}
    for name in names:
        segment, _, relative = name.partition("/")
        if relative and segment in roots:
            wanted.setdefault(segment, []).append(relative)

    for segment, relatives in wanted.items():
        listing = os.path.join(STATE_DIR, "%s.keeping" % source_id)
        try:
            os.makedirs(STATE_DIR, exist_ok=True)
            with open(listing, "w", encoding="utf-8") as handle:
                handle.write("\n".join(relatives))
        except OSError as error:
            return False, str(error)
        ok, output = cloudsave.rclone(
            ["copy", roots[segment], "%s/%s" % (aside, segment),
             "--files-from", listing] + _by_content(remote) + _FILES_AT_ONCE,
            TRANSFER_SECONDS,
        )
        try:
            os.remove(listing)
        except OSError:
            pass
        if not ok:
            return False, output
    appenv.logger.info(
        "Kept this Deck's copy of %d file(s) for %s before replacing them",
        len(names), source_id)
    return True, ""


def adopt_state(remote, source_id):
    """Take the storage's record as this Deck's own. (ok, error).

    For the answer "play with the cloud's": the files here are now the files up
    there, so the record of what this Deck last put there is that one. Copying
    it rather than writing a fresh one keeps the two byte-identical, which is
    what `compare` checks -- a new record would look like a third device.
    """
    theirs, error = _remote_state(remote, source_id, LIST_SECONDS)
    if error or not theirs:
        return False, error
    _keep_mine(source_id, theirs, remote)
    return True, ""


def _remote_state(remote, source_id, seconds, quick=False):
    """The record sitting beside one emulator's saves. (state, error).

    One request, and a small one: the record lists every file, so this answers
    what is up there as well as who put it there. Listing the folder as well
    would be a second round trip on the front of a launch.

    `quick` is for the check in front of a game -- see `_LAUNCH_FAST`.
    """
    ok, output = cloudsave.rclone(
        ["cat", "%s:%s/%s/%s" % (remote, root_of(remote), source_id, STATE_FILE)]
        + (_LAUNCH_FAST if quick else []),
        seconds)
    if not ok:
        # Never copied up, or copied up by a version that did not keep records.
        # Both mean there is nothing here to compare against.
        #
        # "no such file", not "no such": rclone reports a name that will not
        # resolve as "no such host", so the shorter test read a Deck with no
        # network as a storage with nothing on it -- which is the one answer
        # this function must never invent. Nothing was overwritten by it (every
        # caller treats an empty record as "do not touch"), but the launch that
        # could not reach the storage said so nowhere.
        missing = output.lower()
        if "not found" in missing or "no such file" in missing:
            return {}, ""
        return {}, output
    try:
        found = json.loads(output or "{}")
    except ValueError:
        return {}, ""
    return (found if isinstance(found, dict) else {}), ""


def name_of(source_id):
    """What to call one save source on screen, or its id if it is not here.

    Needed because a conflict is about an *emulator*, not a game: the question
    names what the answer covers, and "RetroArch" is that. See the module
    docstring for why the scope is what it is.
    """
    source = next(
        (one for one in savedata._all_sources() if one["id"] == source_id), None)
    return (source or {}).get("name") or source_id


def _nothing(error):
    """The shape `compare` answers with when there is nothing to say."""
    return {"missing": 0, "differing": [], "newer": [], "roots": [], "here": 0, "there": 0,
            "theirs": {"device": "", "at": 0}, "error": error}


def compare(remote, source_id, seconds=BEFORE_PLAY_SECONDS):
    """What one emulator has up there that this Deck does not. One request.

    Returns a dict: `missing` (files up there and not here), `differing` (names
    that this Deck and another device have both changed), `newer` (names only
    another device has changed since this Deck's upload), `roots` (which save
    roots exist up there, so the fetch that follows does not ask again), `here`
    and `there` (when each side was last written, as unix seconds) and `error`.

    **Nothing here reads a provider's metadata, and that is the point.** Dropbox
    cannot set a modification time -- rclone re-uploads a file to stamp one, and
    says so -- pCloud has the same limitation, S3 keeps it as metadata a copy
    rewrites, and SFTP just works. Comparing those would mean a feature that
    behaves differently on every service somebody might pick. The only numbers
    compared are ones this plugin wrote: the record beside the saves says what
    was uploaded and which Deck uploaded it, and the copy kept here says what
    *this* Deck last put there. Every provider stores a JSON file the same way.

    **The question is only ever "did something else write since we did?"** If
    the record up there is the one this Deck wrote, nothing has, whatever the
    files look like -- so a save played here and not yet uploaded is not a
    conflict, it is the ordinary state of a save after playing. If the record is
    somebody else's, then the files this Deck has also changed since its own
    last upload are the ones worth asking about, and only those.
    """
    if not cloudsave.valid_name(remote):
        return _nothing("That storage cannot be used.")
    source = next(
        (one for one in savedata._all_sources() if one["id"] == source_id), None)
    if source is None or not _SEGMENT.match(source_id):
        return _nothing("")

    theirs, error = _remote_state(remote, source_id, seconds, quick=True)
    if error:
        return _nothing(error)
    if not theirs:
        # Nothing up there, or up there from before records were kept. Either
        # way there is nothing to compare and nothing to ask.
        return _nothing("")

    up_there = theirs.get("files") or {}
    here_now = _local_files(source)
    mine = read_mine(source_id)

    # Whether the record up there is this Deck's own last upload. Compared on
    # the whole record rather than a timestamp: two Decks writing in the same
    # second is unlikely and a clock going backwards is not.
    # A record of what went to another storage is no baseline for this one:
    # every file differing would read as "only they changed it" and be taken
    # unasked, though theirs may be the older save.
    elsewhere = bool(mine.get("remote")) and mine["remote"] != remote
    ours = bool(mine) and not elsewhere and _identity(mine) == _identity(theirs)
    # **No record here means no basis for a disagreement.** "Both sides changed
    # it since this Deck last uploaded" cannot be asked when this Deck has never
    # uploaded: every shared file read as changed, so an emulator whose saves
    # were put up before records existed would raise a conflict over every file
    # it has. Missing files still come down; there is simply nothing to argue
    # about.
    if not mine:
        ours = True
    # Or somebody has already looked at this exact upload and kept their own.
    # Not "stop asking": another device writing again is a new state, and a new
    # question. See `remember_answer`.
    settled = ours or (bool(mine)
                       and mine.get("answered") == _identity(theirs))

    missing = 0
    differing = []
    # Changed only up there since this Deck's own upload: the other device's
    # save is simply newer, and this Deck's version is what it last sent.
    newer = []
    roots = set()
    for name, said in up_there.items():
        root = name.split("/", 1)[0]
        if not isinstance(said, dict):
            continue
        # Up there from before it was held back: never brought down, so not
        # missing -- counted, it sent every launch to fetch nothing.
        if not _counted(source, name):
            continue
        roots.add(root)
        if name not in here_now:
            missing += 1
            continue
        if settled:
            # Our own upload, or one somebody has already decided about.
            # Whatever differs is what this Deck has done since, which is not a
            # question for anybody.
            continue
        was = None if elsewhere else (mine.get("files") or {}).get(name)
        size, mtime = here_now[name]
        changed_here = was is None or (
            was.get("size") != size or was.get("mtime") != mtime)
        changed_there = not _same_as(said, size, mtime)
        if changed_here and changed_there:
            # The whole name, not the basename: this list is what decides
            # which files get preserved before they are overwritten, and a
            # basename does not say which save root it came from.
            differing.append(name)
        elif changed_there:
            newer.append(name)

    return {
        "missing": missing,
        "differing": differing,
        "newer": sorted(newer),
        "roots": sorted(roots),
        # What each side last wrote, by its own clock. Shown in the dialog and
        # never compared with each other -- see the module docstring.
        "here": int(mine.get("at") or 0),
        "there": int(theirs.get("at") or 0),
        # Which upload is up there, so an answer about it can be remembered.
        "theirs": _identity(theirs),
        "error": "",
    }


def _forget_gone(remote, entries, only):
    """Drop names the record claims that the storage does not have.

    **The record is carried forward, and nothing ever removed from it.** It has
    to name what the storage holds rather than what this Deck sent, or a save
    left behind by an uninstall is invisible to the very screen meant to bring
    it back -- see `_state_of`. The cost is that a file deleted from the
    storage by other means is claimed for good, and the restore screen counts a
    file that is not there.

    Repaired here because this is the one moment the truth is already in hand:
    a restore lists the storage to plan itself, so the comparison is free and
    the only cost is a small write, and only when the record is actually wrong.

    Quiet by design. This runs inside a read, and a storage that will not take
    the correction must not stop the restore that was asked for. `only` is the
    emulator a narrowed listing covered, and nothing outside it can be judged
    from what came back.
    """
    seen = {}
    for entry in entries:
        path = (entry.get("Path") or "")
        emulator, _, rest = path.partition("/")
        if rest:
            seen.setdefault(emulator, set()).add(rest)
    for emulator, names in seen.items():
        if only and emulator != only:
            continue
        mine = read_mine(emulator)
        # A record of what went to another storage says nothing about this
        # one; "repairing" it here rewrote every emulator's record on a switch.
        if (mine or {}).get("remote") and mine["remote"] != remote:
            continue
        held = (mine or {}).get("files") or {}
        gone = [name for name in held if name not in names]
        if not gone:
            continue
        kept = {name: said for name, said in held.items() if name in names}
        appenv.logger.info(
            "Cloud record for %s named %d file(s) the storage no longer has",
            emulator, len(gone))
        _keep_mine(emulator, dict(mine, files=kept), remote)
        _write_record(remote, emulator, dict(mine, files=kept))


def sync_differences(remote, source_id):
    """For a storage just put in use: saves here and up there that disagree.

    Only against another device's upload. This Deck's own record, or one it has
    already answered about, means any difference is this Deck's own play since.
    Returns {"names", "here", "there", "theirs"}, names empty when nothing asks.
    """
    nothing = {"names": [], "here": 0, "there": 0, "theirs": {"device": "", "at": 0}}
    source = next(
        (one for one in savedata._all_sources() if one["id"] == source_id), None)
    if source is None or not _SEGMENT.match(source_id):
        return nothing
    here_now = _local_files(source)
    if not here_now:
        return nothing
    theirs, error = _remote_state(remote, source_id, LIST_SECONDS)
    if error or not theirs:
        return nothing
    mine = read_mine(source_id)
    same_storage = not mine.get("remote") or mine.get("remote") == remote
    if same_storage and (_identity(mine) == _identity(theirs)
                         or mine.get("answered") == _identity(theirs)):
        return nothing
    names = []
    for name, said in (theirs.get("files") or {}).items():
        now = here_now.get(name)
        if isinstance(said, dict) and now and not _same_as(said, *now):
            names.append(name)
    newest = max((mtime for _size, mtime in here_now.values()), default=0)
    return {"names": sorted(names), "here": int(newest),
            "there": int(theirs.get("at") or 0), "theirs": _identity(theirs)}


def local_copies(source_id, names):
    """[(path here, name in a save backup)] for `names` that exist on this Deck.

    The shape `savedata._keep_aside` takes, so a launch can keep this Deck's
    copies locally -- no upload in front of a waiting game.
    """
    source = next(
        (one for one in savedata._all_sources() if one["id"] == source_id), None)
    if source is None:
        return []
    roots = {segment: path for segment, path in _roots_of(source)}
    found = []
    for name in names:
        segment, _, relative = name.partition("/")
        root = roots.get(segment)
        if not relative or not root:
            continue
        # A file root is held as `<root>/<file>`; its file sits beside it here.
        base = root if os.path.isdir(root) else os.path.dirname(root)
        path = savedata._safe_member(base, relative)
        if path and os.path.isfile(path):
            found.append((path, "saves/%s/%s" % (source_id, name)))
    return found


def pull_steps(remote, ids=None, replace=False, stamp="", known=None, names=None):
    """One rclone call per save root, coming the other way. Returns (steps, error).

    `replace` is the same switch as the local restore and means the same thing:
    off writes only what is not already here, which cannot lose a save played
    since the copy went up; on overwrites, which is what somebody wants when the
    saves on this Deck are the ones they are trying to be rid of.

    Off is `--ignore-existing`, which is rclone's own version of that rule and
    is stricter than comparing timestamps -- a file here is left alone whatever
    its age, because "newer" across two devices and a cloud is a claim about
    clocks nobody should be betting a save on.

    No `--backup-dir` on this side, unlike `push_steps`, and the difference is
    the question that was asked. Off overwrites nothing at all. On is reached
    through a confirmation that counts the files it will overwrite and says
    there is no undo -- so what it destroys was named before it happened.
    Pressing copy asks nothing, which is exactly why that side needs a net.

    `known` is the set of `(emulator, root)` pairs a caller has already looked
    up -- `compare` returns them, and passing them through is what keeps a
    launch to one network round trip instead of two.

    `names` (`<root>/<file>`, as `compare` gives them) fetches those files only,
    overwriting: the ones another device changed and this one did not.

    Otherwise the remote is listed first, and what comes back is matched **per
    save root**, not per emulator. Matching per emulator was a real failure: RPCS3
    keeps `savedata` and `savestates`, only one of them had ever been copied up,
    and a restore planned a call for both -- so rclone was asked to read a
    folder that was never created and the dialog filled with "error reading
    source root directory: directory not found". Every emulator with anything at
    all up there produced it for the roots that had nothing.
    """
    if not cloudsave.valid_name(remote):
        return [], "That storage cannot be used."

    root = _root_for(remote, stamp)
    if not root:
        return [], "That is not a copy this can read."

    doubled = set()
    if known is not None:
        # A caller that already listed passes the pairs alone, so the shape is
        # read from the disk below -- right for a launch, where the save is
        # there to look at.
        up_there = set(known)
    else:
        # One emulator asked for is one emulator listed. The whole tree costs
        # three times as long against Dropbox, and a restore of one emulator
        # has no use for the rest of it.
        # A snapshot is already one emulator's, so narrowing it again would
        # ask for a folder that is not there.
        only = "" if stamp else (ids[0] if (ids and len(ids) == 1) else "")
        ok, entries, error = _index(remote, stamp, only)
        if not ok:
            return [], error or "The storage did not answer."
        # The pairs that actually exist up there. `<emulator>/<root>/<file>` is
        # the shallowest path that means anything; anything shorter is not ours.
        up_there = set()
        under = {}
        for entry in entries:
            parts = (entry.get("Path") or "").split("/")
            if len(parts) >= 3:
                up_there.add((parts[0], parts[1]))
                under.setdefault((parts[0], parts[1]), []).append("/".join(parts[2:]))
        # Which roots up there are one file wrapped in a folder of its own
        # name -- see `_file_root`. Asked of the storage rather than the disk
        # because the disk is the thing that has none of it: restoring a
        # declared file save onto a Deck that lost it cannot tell a file from a
        # directory by looking, and guessing "directory" recreates the very
        # shape that could not be read back.
        doubled = {key for key, names in under.items() if names == [key[1]]}
        # The listing is ground truth, and this is the only place that has it
        # without paying for it. See `_forget_gone`.
        _forget_gone(remote, entries, only)

    listed = [source for source in _sources(ids, True)
              if any(source["id"] == emulator for emulator, _ in up_there)]
    if not listed:
        return [], "That storage has nothing for the emulators installed here."

    wanted = {}
    for name in names or ():
        segment, _, relative = name.partition("/")
        if relative:
            wanted.setdefault(segment, []).append(relative)

    # The file lists a named fetch hands rclone are deleted once it has run
    # (see `forget_listing`). Any still here are from a fetch that never got
    # that far, and only one copy runs at a time, so none is in use.
    for stale in glob.glob(os.path.join(STATE_DIR, "*.fetching")):
        forget_listing(stale)
    steps = []
    for source in listed:
        for segment, path in _roots_of(source):
            if (source["id"], segment) not in up_there:
                continue
            if names is not None and segment not in wanted:
                continue
            target = _safe(source["id"], segment)
            if not target:
                continue
            # A snapshot's folder holds `<root>/<file>`: the emulator is in
            # its name, so it is not in the path as well. Snapshots made before
            # the folders carried a name are the other shape and still readable
            # -- the name is what says which, and `_split_stamp` answers "" for
            # the old ones, exactly as `_index` uses it to decide the same
            # thing.
            named = bool(stamp) and bool(_split_stamp(stamp)[0])
            where = target.split("/", 1)[1] if named else target
            # A file root is held up there inside a folder of its own name, so
            # what comes down is that folder's contents -- and they belong
            # beside the file, not inside it. See `_file_root`.
            one_file = (_file_root(path, source)
                        or (source["id"], segment) in doubled)
            into = os.path.dirname(path) if one_file else path
            # The same rule coming down as going up. Excluding a config from
            # the copy up and then restoring one is worse than never having
            # excluded it: what arrives is some other Deck's, which is the
            # controller bound by device id that `saves_except` exists to keep
            # out, and it arrives looking like a save.
            args = ["copy", "%s:%s/%s" % (remote, root, where), into]
            if names is None:
                args += _only_for(source, segment) + _excludes(source)
            else:
                # rclone takes `--files-from` alone, with no other filter, so
                # the same exclusions are applied to the list here instead.
                fetch = [one for one in wanted[segment] if not _held_back(source, one)]
                if not fetch:
                    continue
                listing = os.path.join(STATE_DIR, "%s-%s.fetching" % (source["id"], segment))
                try:
                    os.makedirs(STATE_DIR, exist_ok=True)
                    with open(listing, "w", encoding="utf-8") as handle:
                        handle.write("\n".join(fetch))
                except OSError as error:
                    return [], str(error)
                args += ["--files-from", listing]
            if names is None and not replace:
                args.append("--ignore-existing")
            command = cloudsave.argv(
                args + _by_content(remote) + _FILES_AT_ONCE + _STATS)
            if not command:
                return [], "The cloud transfer tool is missing."
            step = {"id": source["id"], "name": source["name"], "argv": command}
            if names is not None:
                step["listing"] = listing
            steps.append(step)
    return steps, ""


def forget_listing(path):
    """Delete a `--files-from` list once the copy that read it has run. They
    were left behind, one per fetch, in the folder of cloud records."""
    if not path or not path.endswith(".fetching"):
        return
    try:
        os.remove(path)
    except OSError:
        pass


# ------------------------------------------------------------- speed test

#: What a speed test sends: the shape real saves have (see `_FILES_AT_ONCE`).
SPEED_FILES = 60
SPEED_FILE_BYTES = 50 * 1024

#: Where on the storage the test writes, removed again after: beside `ROOT`,
#: and bucketed the same way (`speed_folder`).
SPEED_FOLDER = ".speed-test"


def speed_folder(remote):
    return "%s/%s" % (posixpath.dirname(root_of(remote)), SPEED_FOLDER)


def speed_test(remote, scratch):
    """Time a copy of `SPEED_FILES` small files to `remote`, then the same copy
    again with nothing changed, the way every later copy of saves goes.

    Same flags as a real copy, so the numbers are what a copy of saves costs
    there. Returns {ok, upload, check} in seconds, or {ok: False, error}.
    """
    shutil.rmtree(scratch, ignore_errors=True)
    os.makedirs(scratch)
    for index in range(SPEED_FILES):
        with open(os.path.join(scratch, "file%02d.bin" % index), "wb") as handle:
            handle.write(os.urandom(SPEED_FILE_BYTES))
    target = "%s:%s" % (remote, speed_folder(remote))
    args = ["copy", scratch, target] + _FILES_AT_ONCE + _by_content(remote)
    timed = []
    try:
        for _ in range(2):
            started = time.monotonic()
            ok, output = cloudsave.rclone(args, TRANSFER_SECONDS)
            if not ok:
                return {"ok": False, "error": output}
            timed.append(time.monotonic() - started)
    finally:
        cloudsave.rclone(["purge", target], LIST_SECONDS)
        shutil.rmtree(scratch, ignore_errors=True)
    return {"ok": True, "upload": timed[0], "check": timed[1]}
