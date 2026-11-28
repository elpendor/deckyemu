"""A report somebody can paste into a bug report, gathered without a terminal.

DeckyEmu logs plenty. None of it is reachable from Game Mode: the log is a
file under `~/.local/share/deckyemu/logs`, the frontend's own errors go to a CEF
console nobody opens, and the device has no keyboard worth the name. So the best
report a user can give today is "it didn't work", which is also the least useful
one -- and that gets worse the moment this is installed by people who cannot be
asked to SSH in.

What is gathered is what has actually been needed to diagnose something here:
which build is running, what RetroArch is and how it was installed, which
emulators are registered and how, how big the library is, and the tail of the
log. Not the library itself -- a list of somebody's games is theirs, it is
rarely what a bug turns on, and this text is going into a public issue.

**Redaction is the point of this module, not a feature of it.** The settings
file holds a SteamGridDB key, a RetroAchievements token that is
password-equivalent, and the transfer token; the log holds paths and can hold
any of those if something logged one. Two rules, and both are needed:

* settings are read through an allowlist, so a secret added later is absent
  until somebody deliberately lists it, rather than exported until somebody
  notices;
* every known secret value is struck out of the *whole* report by value, so a
  key that reached the log by another route goes too.

The same goes for what is merely personal. The log names games as it works --
the title and the path when one is added, the name inside an artwork URL when a
lookup fails -- so leaving the library listing out of the report did not stop
the report listing somebody's library. Titles and ROM paths are struck by value
too, in their plain and percent-encoded forms.
"""

import json
import time
import os
import re
import urllib.parse

import appenv

import findfiles

import releases
import hardware
import launchers
import store
import sysenv

#: Settings worth reporting, and safe to. An allowlist because the alternative
#: is a blocklist that is correct only until the next setting is added.
REPORTED_SETTINGS = (
    "art_source",
    "hide_osd",
    "menu_combo",
    "fastforward_speed",
    "add_to_collection",
    "collection_per_platform",
    "collection_template",
    "platform_names",
    "emulator_fullscreen",
    "cheevos_enable",
    "cheevos_hardcore",
    "cheevos_unlock_sound",
    "cheevos_steam_toasts",
    "launcher_format",
    "transfer_remember",
)

#: Settings that hold a secret. Reported as whether they are set, never as what
#: they are, and struck out of the rest of the report by value.
SECRET_SETTINGS = ("sgdb_api_key", "cheevos_token", "cheevos_web_key", "transfer_token", "github_token",
                   "igdb_client_secret", "igdb_token")

#: How much of the log to carry. Enough for the run that went wrong and the
#: startup before it; not so much that nobody reads it.
LOG_LINES = 200

#: How much of the file to read to find those lines. Generous for 200 ordinary
#: lines and a hard ceiling on the work regardless of how big the log has grown
#: -- which it does: an emulator's own output is streamed into it a line per
#: file unpacked, so one large game can write thousands.
TAIL_BYTES = 256 * 1024

#: A last defence over the log, for a secret this plugin does not hold and so
#: cannot strike out by value -- a zRIF in a path, a token some other tool
#: logged. Deliberately crude: a false positive costs a line of a log, and a
#: false negative costs somebody their account.
_SECRET_SHAPES = (
    # A zRIF licence key, which is what `find_zrif` looks for.
    re.compile(r"KO5if[A-Za-z0-9+/=]{20,}"),
    # Anything calling itself a token, key or password with a value after it.
    re.compile(r"(?i)\b(?:token|api[_-]?key|password|secret)\b\s*[=:]\s*\S+"),
    # A token sitting in a URL path, which is how both of this plugin's own
    # servers address themselves: the transfer server mints one per session and
    # `stage_update` logs the loopback address it offers a download at, token
    # and all. Neither is in the settings, so no value could strike them -- and
    # the transfer one is live on the network at the moment the report is read.
    # The host is kept, because which host it was is the useful half.
    re.compile(r"(://[^/\s]+/)[A-Za-z0-9_\-]{16,}"),
    # A long run of hex. Vita3K prints two 128-bit values of its own while
    # installing a package, immediately before it copies the licence into place;
    # what they are is not documented anywhere this project can check, and key
    # material beside a licence copy is not something to publish on a guess. The
    # cost of being wrong this way is a line of a log nobody needed.
    re.compile(r"\b[0-9a-fA-F]{32,}\b"),
)

#: Extensions that mean "a file the user chose the name of", which is to say a
#: file whose name is usually the name of a game.
#:
#: The inbox is searched by value, but that only reaches what is still in it --
#: and a successful install deletes the package it installed, so the one name
#: guaranteed to be in the log is the one guaranteed to be gone from the folder.
#: "Installed gravity rush.pkg as ..." survived every value strike for exactly
#: that reason.
CONTENT_SUFFIXES = (
    "pkg", "vpk", "iso", "chd", "rvz", "wbfs", "gcz", "cso", "zso", "nsp",
    "xci", "nsz", "sfc", "smc", "nes", "gba", "gb", "gbc", "n64", "z64", "v64",
    "md", "gg", "pce", "cue", "m3u", "bin", "img", "zip", "7z", "rar", "zrif",
    "rap", "3ds", "cci", "xex", "wud", "wux",
)

#: Stems that are not somebody's game: the plugin's own release, the file every
#: Vita title boots, the names an emulator gives its own furniture. Struck out
#: of the rule rather than the rule out of the report -- losing "eboot.bin" from
#: a path costs a reader the one word that told them what they were looking at.
KEPT_STEMS = frozenset(
    ("eboot", "deckyemu", "work", "param", "config", "template", "index")
)

_CONTENT_FILE = re.compile(
    r"\b([A-Za-z0-9][^\s'\"\\/]{3,})\.(%s)\b" % "|".join(CONTENT_SUFFIXES),
    re.IGNORECASE,
)


def _strike_filenames(text):
    """Replace the stem of every content filename, keeping the extension.

    The extension is the half worth reading -- it says what kind of thing the
    line was about -- and the stem is the half the user typed, or the shop did.
    """

    def replace(found):
        stem, suffix = found.group(1), found.group(2)
        if stem.lower() in KEPT_STEMS:
            return found.group(0)
        return "%s.%s" % (REDACTED, suffix)

    return _CONTENT_FILE.sub(replace, text)


REDACTED = "[removed]"

#: Where a finished report is meant to end up. Built from `releases.REPO`, which
#: the update check already reads, so the two cannot come to disagree about which
#: repository this is.
NEW_ISSUE_URL = "https://github.com/%s/issues/new?template=bug_report.yml" % releases.REPO


def _redact(text, secrets, words=()):
    """`text` with every known secret and secret-shaped run struck out.

    Each value is struck in the forms it can appear in. A game's name reaches
    the log as itself and, when an artwork lookup fails, inside the URL that
    failed -- where it is percent-encoded and a literal match walks straight
    past it.
    """
    wanted = []
    for secret in secrets:
        wanted.append(secret)
        wanted.append(urllib.parse.quote(secret))
        wanted.append(urllib.parse.quote_plus(secret))

    for secret in dict.fromkeys(wanted):
        # Short values are not secrets worth striking, and striking a one or two
        # character string would redact half the report.
        if secret and len(secret) >= 8:
            text = text.replace(secret, REDACTED)
    # And the words those names are made of, case-insensitively. A filename
    # with a space in it is two words, and the filename rule only ever catches
    # the side carrying the extension -- "gravity rush.pkg" came out as
    # "gravity [removed].pkg". Widening that rule across spaces would eat the
    # sentence in front of it, since "Installed gravity rush.pkg" puts no
    # delimiter between the verb and the name.
    for word in dict.fromkeys(words):
        if len(word) >= 5:
            text = re.sub(re.escape(word), REDACTED, text, flags=re.IGNORECASE)

    text = _strike_filenames(text)
    for shape in _SECRET_SHAPES:
        # A rule that captures a group keeps it. The URL one keeps the host,
        # because which host it was is the useful half and the token after it is
        # the part that must not travel.
        text = shape.sub(lambda found: (found.group(1) if found.groups() else "") + REDACTED, text)
    return text


def _log_tail(lines=LOG_LINES):
    """The end of the newest log file, or a line saying why there is none."""
    try:
        paths = sorted(
            findfiles.in_directory(appenv.LOG_DIR, ".log"),
            key=os.path.getmtime,
        )
    except OSError as error:
        return "Could not list the log directory: %s" % error
    if not paths:
        return "No log file found."

    try:
        with open(paths[-1], "rb") as handle:
            # Read the end, not the file. An earlier version read all of it on
            # the reasoning that a plugin log is a few hundred kilobytes at
            # worst -- which is wrong, and observably so: `_run_emulator_tool`
            # streams every line an emulator prints, and Vita3K's installer
            # prints one per file in the package, so a single large game writes
            # thousands of lines. Pulling all of that into memory to keep the
            # last two hundred is work that grows with how much somebody has
            # installed, on the device least able to afford it.
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - TAIL_BYTES))
            raw = handle.read()
    except OSError as error:
        return "Could not read %s: %s" % (os.path.basename(paths[-1]), error)

    found = raw.decode("utf-8", "replace").splitlines()
    # The first line is a fragment whenever the seek landed mid-line.
    if size > TAIL_BYTES and found:
        found = found[1:]

    return "\n".join(found[-lines:]) or "The log is empty."


def _os_release():
    """What SteamOS says it is, for the two lines of it that matter."""
    wanted = ("PRETTY_NAME", "VERSION_ID", "BUILD_ID")
    found = {}
    try:
        with open("/etc/os-release", "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                key, _, value = line.strip().partition("=")
                if key in wanted:
                    found[key] = value.strip('"')
    except OSError:
        return ""
    return " ".join("%s=%s" % (key, found[key]) for key in wanted if key in found)


#: How much of the most recent launch to carry, and how many runs to consider.
#:
#: One game, not all of them: the report is already long, and the question it is
#: attached to is "the last thing I tried did not work". A shorter tail than the
#: plugin log's because an emulator repeats itself and the useful line is at the
#: end.
LAUNCH_TAIL = 3000


def _last_launch():
    """What the most recently launched game's emulator said, or a line saying none.

    **The only place this ends up.** It was briefly a toast and then a row in the
    Quick Access panel, and both were the wrong shape: the moment it fires is the
    moment somebody is watching their game vanish, and a notification there is
    one more thing to dismiss. Nothing interrupts now -- the launcher writes what
    the emulator said, and it travels with the report somebody sends when they
    are actually asking about it.

    Struck like everything else here: the ROM path is in that error text, and
    `build` strikes paths and titles by value before any of this is shown.
    """
    try:
        names = os.listdir(launchers.LAUNCH_LOG_DIR)
    except OSError:
        return "No game has been launched since this was installed."

    newest = ""
    newest_at = 0.0
    for name in names:
        path = os.path.join(launchers.LAUNCH_LOG_DIR, name)
        try:
            at = os.path.getmtime(path)
        except OSError:
            continue
        if at > newest_at:
            newest, newest_at = path, at

    if not newest:
        return "No game has been launched since this was installed."

    said = launchers.read_launch_log(os.path.splitext(os.path.basename(newest))[0],
                                     LAUNCH_TAIL)
    when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(newest_at))
    # Whether the game this came from is still installed, said rather than left
    # to be inferred. The commonest reason a log outlives its launcher is that
    # the game did not work and was removed -- which makes this the report's
    # most useful section, not a stale one, and the note is what stops a reader
    # hunting for a library entry that is not there any more.
    stem = os.path.splitext(os.path.basename(newest))[0]
    # A `.prev.log` is the same game, one run earlier. It cannot normally be the
    # newest -- the run that rotated it wrote after it -- but the rotation fails
    # open, so the name is taken apart rather than assumed.
    game = stem[:-len(".prev")] if stem.endswith(".prev") else stem
    if not os.path.isfile(os.path.join(launchers.LAUNCHER_DIR, "%s.sh" % game)):
        when += " -- this game has since been removed"
    if not said:
        # An ordinary answer, and worth saying rather than leaving blank: a
        # launcher written before format 12 captures nothing, and an emulator
        # that started cleanly may simply have had nothing to report.
        report = "%s -- the emulator said nothing." % when
    else:
        report = "%s\n\n%s" % (when, said)

    # **And the run before it, which is usually the one being asked about.** A
    # game that fails is launched again within seconds, so by the time anybody
    # sends a report the failure is one run back and the successful retry is
    # what sits in front of them.
    if stem == game:
        before = launchers.read_launch_log(game, LAUNCH_TAIL, previous=True)
        if before:
            path = launchers.previous_launch_log_path(game)
            try:
                at = time.strftime("%Y-%m-%d %H:%M:%S",
                                   time.localtime(os.path.getmtime(path)))
            except OSError:
                at = "earlier"
            report += "\n\nThe run before it, %s:\n\n%s" % (at, before)
    return report


def _section(title, body):
    return "## %s\n%s\n" % (title, body if body else "(nothing)")


def build(version, install, emulators_registered, library, catalog_installed=(),
          live_secrets=(), inbox="", cloud="", links=""):
    """The report, as text.

    Everything it needs is passed in: this module reads settings and the log,
    and asks nothing of the Plugin class, so the whole thing is testable without
    starting one.

    `live_secrets` is anything secret that exists only in memory right now --
    the transfer server's token above all. It is minted per session, so it is in
    no settings file for a value strike to find, and it appears in the log as a
    bare request path (`PUT /<token>/upload/...`) that no URL rule catches. It is
    also live on the network at the moment somebody reads the report.
    """
    settings = store.get_settings()
    secrets = [str(settings.get(key) or "") for key in SECRET_SETTINGS]

    # The log names games, and the report carries the log.
    #
    # `prepare_shortcut` logs the title and the ROM path, `register_game` logs
    # the title, `probe_rom` logs the path, and a failed SteamGridDB lookup logs
    # a URL with the game's name in it. So a report that merely left the library
    # section out still listed somebody's games, several lines at a time --
    # while the dialog offering it promised the opposite.
    #
    # Struck by value, the same way the secrets are, out of what the registry
    # already knows. A title shorter than the length guard survives, and so does
    # a game probed but never added, because neither is a value this can know:
    # the wording says titles are removed rather than that none can appear.
    personal = [str(settings.get("cheevos_username") or "")]
    # The same values, minus the paths: what the word pass below may look at.
    names = [str(settings.get("cheevos_username") or "")]
    # What is sitting in the inbox. A transferred file is logged by name --
    # "Received gravity rush.pkg" -- and its name is the game's name, which the
    # registry cannot supply: what it records for an installed title is the
    # eboot the emulator boots, not the package the user sent.
    #
    # The folder is passed in rather than asked of `fileserver`, which imports
    # this module to serve the report: the cycle happens to work today because
    # neither touches the other at import time, and that is not a thing to leave
    # for somebody to discover by moving one line.
    try:
        for name in os.listdir(inbox or ""):
            stem = os.path.splitext(name)[0]
            personal.append(name)
            # `KEPT_STEMS` applies here too, not only to the word pass. A
            # `template.js` sitting in the inbox put "template" on the
            # strike-by-value list, and the report came back telling the reader
            # to visit `.../issues/new?[removed]=bug_report.yml`.
            if stem.lower() not in KEPT_STEMS:
                personal.append(stem)
                names.append(stem)
    except OSError:
        pass
    for entry in library.values():
        title = str(entry.get("title") or "")
        personal.append(title)
        personal.append(str(entry.get("rom_path") or ""))
        # The launcher is named after the title, slugified -- "Wrote launcher
        # .../gravity-rush-6ac73bd4.sh" names the game as surely as the title
        # does, and striking the title does not touch it.
        launcher = str(entry.get("launcher_path") or "")
        personal.append(launcher)
        personal.append(os.path.basename(launcher))
        personal.append(os.path.splitext(os.path.basename(launcher))[0])
        # And squashed, which is how it appears inside a Vita content id:
        # UP9000-PCSA00011_00-GRAVITYRUSH000000.
        personal.append(re.sub(r"[^A-Za-z0-9]", "", title).upper())

        names.append(title)
        names.append(os.path.splitext(os.path.basename(str(entry.get("rom_path") or "")))[0])
        names.append(os.path.splitext(os.path.basename(launcher))[0])
        # Its own name too: a ROM is filed under one and the folder is not it.
        personal.append(os.path.basename(str(entry.get("rom_path") or "")))

    systems = {}
    for entry in library.values():
        systems[entry.get("platform") or "?"] = systems.get(entry.get("platform") or "?", 0) + 1

    parts = [
        _section(
            "Build",
            "\n".join(
                [
                    "plugin  %s (%s)" % (version.get("version", "?"), version.get("build", "?")),
                    "built   %s" % (version.get("built_at") or "locally"),
                    "os      %s" % (_os_release() or "unknown"),
                    # Above `home` because it changes how every line under it
                    # should be read: nothing below was measured anywhere but a
                    # Deck, so a report from other hardware has to say so before
                    # anyone spends time on what it contains.
                    "device  %s%s" % (
                        hardware.describe(),
                        " -- user chose to continue"
                        if store.get_settings().get("allow_unsupported_device")
                        else "",
                    ),
                    "home    %s" % sysenv.user_home(),
                ]
            ),
        ),
        _section(
            "RetroArch",
            "not found"
            if not install
            else "\n".join(
                [
                    "kind    %s" % install.get("kind", "?"),
                    "exe     %s" % install.get("exe", "?"),
                    "scope   %s" % (install.get("scope") or "n/a"),
                ]
            ),
        ),
        _section(
            "Emulators registered",
            "\n".join(
                "%-12s %-8s %s"
                % (
                    emulator.get("id", "?"),
                    emulator.get("kind", "?"),
                    emulator.get("target", ""),
                )
                for emulator in emulators_registered
            ),
        ),
        _section("Emulators installed from the catalog", "\n".join(catalog_installed)),
        _section(
            "Library",
            "\n".join(
                ["%d game(s)" % len(library)]
                + ["%-24s %d" % (name, count) for name, count in sorted(systems.items())]
                # Names, not contents: which shelves exist is what collection
                # bugs turn on, and the games on them are the user's business.
                + ["%d collection(s) recorded" % len(store.known_collections())]
            ),
        ),
        _section(
            "Settings",
            "\n".join(
                ["%-26s %s" % (key, settings.get(key)) for key in REPORTED_SETTINGS]
                + [
                    "%-26s %s" % (key, "set" if settings.get(key) else "not set")
                    for key in SECRET_SETTINGS
                ]
            ),
        ),
        # **Which rclone, because it is not ours and it is not pinned.** The
        # binary is fetched from the project's own releases, whatever is newest
        # at the time -- deliberately, since provider APIs and sign-in endpoints
        # move and a frozen copy stops working against them. The cost is that
        # two people running this are running two different transfer programs,
        # and a report about saves that did not copy has to be able to say
        # which. Passed in rather than read here: it means running the binary,
        # and this module asks nothing of the outside.
        _section("Cloud saves", cloud or "not set up"),
        # **Only when there are any**, because an empty section here would read
        # as a category of problem rather than the absence of one. A save folder
        # that is a link is walked straight past by the archive and by the copy
        # alike, and this is the only place that says so.
        _section("Save folders that are links, and so not backed up", links)
        if links else "",
        _section("Log (last %d lines)" % LOG_LINES, _log_tail()),
        _section("Last launch", _last_launch()),
    ]

    # Every word of every *name*, for the pass above -- not of every path.
    #
    # Paths were fed in first and the result was a report 1129 redactions deep:
    # every directory on the way to a ROM became a word worth striking, so
    # `local`, `share` and `Vita3K` went, and "built locally" came out as "built
    # [removed]ly". A path is not a name. Its last component is, and so is the
    # title.
    #
    # Five characters and up, and never one of the stems that belong to the
    # plugin or the emulator rather than to a game: shorter or commoner than
    # that and the word is ordinary English, which would take the report with
    # it.
    words = []
    for value in names:
        words.extend(
            word
            for word in re.split(r"[^A-Za-z0-9]+", value)
            if word.lower() not in KEPT_STEMS
        )

    # The heading and the address go on *after* the redaction rather than
    # through it. Everything below is somebody's device and is meant to be
    # edited; this is the report explaining itself, and a rule that strikes a
    # word out of the URL leaves a reader holding a report and no way to send
    # it. That is not hypothetical -- a `template.js` in the inbox did exactly
    # that to `?template=bug_report.yml`.
    header = "\n".join([
        "# DeckyEmu diagnostic report",
        "",
        "Paste this into a bug report at",
        "    " + NEW_ISSUE_URL,
        "",
        "Keys, tokens, and the names of the games in your library are removed --",
        "see py_modules/diagnostics.py for the rules. Read it before you send it.",
        "",
    ])

    body = _redact(
        "\n".join(parts), list(live_secrets) + secrets + personal, words
    )
    return header + body


def as_page(report):
    """The report in a page a phone browser can show and select in one tap.

    A textarea rather than a copy button: the transfer server speaks http on the
    LAN, which is not a secure context, so `navigator.clipboard` is unavailable
    and a button that silently does nothing is worse than none. Tapping the box
    selects all of it, which is the same number of taps and always works.
    """
    # Concatenated rather than interpolated: the stylesheet is full of per-cent
    # signs and `%` formatting reads the first of them as a placeholder.
    return (
        "<!doctype html><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        "<title>DeckyEmu</title>"
        "<style>body{font:14px system-ui;margin:0;padding:12px;background:#1a1c22;color:#e6e6e6}"
        "h1{font-size:17px;margin:0 0 4px}p{opacity:.7;margin:0 0 10px}"
        "a.go{display:inline-block;margin-top:10px;padding:10px 14px;border-radius:8px;"
        "background:#3d6ecb;color:#fff;text-decoration:none;font-weight:600}"
        "textarea{width:100%;height:68vh;box-sizing:border-box;background:#0f1116;color:#dfe3ea;"
        "border:1px solid #333;border-radius:6px;padding:10px;font:12px ui-monospace,monospace}"
        "</style>"
        "<h1>DeckyEmu diagnostic report</h1>"
        "<p>Tap the box to select it all and copy it, then open the issue form.</p>"
        "<textarea readonly onclick='this.select()'></textarea>"
        # The way out, on the device that has the text on its clipboard. Without
        # it the reader is holding a report and left to find the repository
        # themselves, which is the one step of this that a phone is worst at.
        "<p><a class=go target=_blank rel=noopener href='" + NEW_ISSUE_URL + "'>"
        "Open the issue form &rarr;</a></p>"
        # Through JSON rather than into the markup: the report is a log tail and
        # can hold anything, including the closing tag of the element it would
        # otherwise be written into.
        "<script>document.querySelector('textarea').value="
        + json.dumps(report).replace("</", "<\\/")
        + ";</script>"
    )
