"""A short-lived HTTP server for sending files to the Deck from another device.

Typing a path on a Deck is unpleasant and the files are usually somewhere else
already, so this serves a small upload page on the local network. Two ways in,
because the devices differ:

* **A QR code**, for anything with a camera. It carries the full token URL, so
  scanning it goes straight to the upload page.
* **A short address and a six-digit code**, for anything with a keyboard. A
  desktop cannot scan a QR code and will not have a 22-character token typed into
  it, so the root path serves a form; the right code redirects to the token URL.

Uploads are plain streaming PUTs rather than multipart form posts. Multipart
parsing in the standard library means `cgi.FieldStorage`, which is deprecated and
removed in newer Pythons, and it buffers awkwardly for multi-gigabyte ROMs. A PUT
of the raw body is both simpler and streamable.

A PUT can also carry on from where an earlier one stopped, which is what makes a
transfer survive the wifi, a phone locking its screen, or a tab left in the
background. The sender asks `pending/<name>` how many bytes are already here and
re-sends the rest with `X-Upload-Offset`; the half-file is kept for exactly that
reason and only ever deleted by a cancel or by the next server session's sweep.
See `_partial_path` for the part that stops two different files with the same
name being spliced together.

Security posture, since this listens on the network:

* A random token is required in every path. The QR code carries it; without it
  every request is refused, so a port scan finds nothing usable.
* The only exception is the root path, which serves the code form and nothing
  else. Six digits are guessable in principle, so wrong answers are counted and
  no code is accepted after PIN_ATTEMPTS of them.
* Writes are confined to one directory chosen before starting, and filenames are
  reduced to their basename, so `../` cannot escape it.
* The server stops on its own after a period of inactivity, and can be stopped by
  hand at any time.
* It is HTTP on a local network -- fine for moving ROMs around a house, not
  something to expose beyond it.
"""

import json
import os
import re
import secrets
import socket
import threading
import time
import urllib.parse

import appenv

import diagnostics
import fileserver_page
import hardware
import httpshim
import net
import sysenv
import systemhint

# Long enough that guessing is hopeless, short enough to scan reliably.
TOKEN_BYTES = 16

IDLE_TIMEOUT = 30 * 60
_CHUNK = 1024 * 1024

# Anything not obviously a ROM or disc image is still accepted -- the point is
# moving files, not policing them -- but these are hidden from the received list
# so browser junk does not clutter it.
_IGNORED_SUFFIXES = (".crdownload", ".part", ".tmp", ".uploading")

_state_lock = threading.Lock()
_server = None
_thread = None
_token = ""
_target_dir = ""
_last_activity = 0.0
#: What *this process* took delivery of, for the sender's own page.
#:
#: Deliberately not what the panel lists. The panel answers "what is waiting on
#: the Deck" and reads the folder, because a file sent yesterday is still there
#: and still wanted. This answers "what you have sent", which is a different
#: question with a different audience: the upload page is served to whoever
#: holds the QR code, and listing the whole staging folder to them would show a
#: house guest every ROM on it. They see what they sent.
_received: list = []
# A diagnostic report waiting to be read off the device, or "".
#
# Served from the same token-gated server as the uploads because the problem is
# the same one and it is already solved here: getting something between a Deck
# in Game Mode and a device with a keyboard, over the local network, with a QR
# code for a camera and six digits for anything else. A second server for the
# other direction would be a second thing to bind, expire and lock out.
_report = ""
# A file waiting to be read off the device, as {"path", "name"}, or empty.
#
# The report above is held in memory because it is a snapshot of a moment. This
# is not: a save backup is somebody's actual data and can be tens of megabytes,
# so what is held here is the path to an archive the plugin built and is
# responsible for deleting afterwards. Same server, same token, same lockout, and
# `_uploads` is off for it for the same reason it is off for a report.
_download: dict = {}
# The storage kinds a cloud remote can be set up for, or {} when this server is
# not offering that.
#
# The fourth thing this server can be showing, after an upload form, a report
# and a downloadable backup, and it follows their rule exactly: one errand per
# session, decided before the QR code is handed over, so what somebody is given
# access to is what they were told they were being given access to. `_uploads`
# stays off for it -- setting up storage must not also open a writable inbox,
# the same reason a report does not.
_cloud_setup: dict = {}
#: The providers set up by signing in rather than by filling in fields.
_cloud_logins: dict = {}
#: Called with (name, kind, values) from the setup form; returns (ok, error).
#: Set by the plugin, for the same reason as `_on_arrival` below: running rclone
#: is policy and this module is sockets.
_on_cloud_setup = None
#: Called with (step, name, kind, pasted); returns (ok, error, url).
_on_cloud_login = None
#: A sign-in form, as (kind, handler): the handler is called with the fields
#: in _FORM_FIELDS[kind] and returns (ok, error). None when this server is not
#: offering one. Another errand like the cloud form, with uploads off for the
#: same reason.
_account_form = None
_FORM_FIELDS = {
    "cheevos": ("username", "password", "key"),
    "igdb": ("client_id", "client_secret"),
}
#: Called with the path of each completed upload; returns where the file ended
#: up. Set by the plugin, because "which folder does this kind of file belong
#: in" is policy and this module is sockets. None means leave everything alone.
_on_arrival = None
#: Returns the [(database, label)] the upload page offers as platforms. Set by
#: the plugin, which knows what is installed; None offers no choice.
_systems_source = None
#: Downloads being streamed right now.
#:
#: The counterpart of `_in_flight`, and it exists for the same reason: something
#: has to stop the server being shut down out from under a transfer that is still
#: running. It was missing while only the report used this direction, because a
#: report is one page load and is in the reader's browser before anything could
#: interrupt it. A save backup is not -- 75MB over a phone's wifi takes real
#: time, and closing the dialog cut it off.
_downloading = 0
# Whether this server accepts files, as opposed to only handing one out.
#
# It exists because "show somebody a report" must not also mean "let them write
# into the ROM folder". Reading a report needs a server, and starting one for
# that reason used to open the upload endpoint with it -- so handing over a QR
# code handed over a writable inbox nobody asked to offer. A transfer turns it
# back on, since that is the whole point of a transfer.
_uploads = True

# A short code, so the server can be reached from a keyboard as well as a camera.
#
# A QR code answers anything with a camera, but nothing scans one on a desktop,
# and typing a 22-character token by hand is worse than not offering the feature.
# So the root path serves a form asking for six digits, and a correct code
# redirects to the real token URL. The token still guards every upload path -- the
# code only opens the door.
#
# Six digits is a million combinations, which is only safe because guessing is
# capped: after PIN_ATTEMPTS wrong answers no code is accepted until the server is
# restarted. That bounds an attacker already on the local network to a 1-in-125000
# chance during the server's 30-minute life, while staying short enough to read off
# a screen and type.
PIN_DIGITS = 6
PIN_ATTEMPTS = 8

_pin = ""
_pin_attempts = 0
_pin_locked = False

# Whether this session's address and token were reused from a previous one, which
# is what makes a bookmark keep working. Only used to decide whether the page
# offers to be bookmarked: inviting someone to save a link that dies at the end of
# the session would be worse than saying nothing.
_durable = False

# Uploads in flight: {id: {name, received, total, at}}.
#
# Closing the dialog stops the server, and a multi-gigabyte ROM must not be killed
# halfway because someone dismissed a window they were only using to read a code
# off -- so something has to know a transfer is running.
#
# The bytes are here as well as the count because a count cannot tell a 4 GB ROM
# crawling in over wifi from a connection that has stalled: both are "1 file".
# Nothing showed progress at all until the file completed and appeared in the
# received list, so a long upload looked identical to nothing happening.
#
# An entry is removed by the request that added it, after the response is sent, so
# a read taken the instant an upload finishes can still see it. That errs the safe
# way: the worst case is a server left to stop on its own idle timeout rather than
# a transfer cut off.
_in_flight: dict = {}

#: How many settings forms are being acted on right now.
#:
#: **Making a remote takes seconds, and the Deck learns it happened halfway
#: through.** Creating one is a write; checking that it answers is a network
#: call to a provider, and only when that comes back does the page hear
#: anything. Meanwhile the panel's poll sees the new storage, decides the errand
#: is over and takes the form down -- which, measured on the device, stopped the
#: server 0.4 seconds after the S3 remote was created and left the phone saying
#: "Checking..." into a socket that was already gone.
#:
#: So a form being acted on counts as something in flight, exactly as an upload
#: does, and the server outlives it.
_cloud_busy = 0
_upload_seq = 0

#: Partial paths the user cancelled, so the sender cannot simply start again.
#:
#: **Cancelling has to outlive the request it cancelled.** A cancel flags the
#: entry and shuts the socket down, and the sender sees a dropped connection --
#: which is exactly what a flaky network looks like, so it does what it should
#: do about a flaky network and retries about a second later. The partial is
#: still there -- a cancel keeps it, so choosing the file again resumes -- so an
#: unrefused retry would simply carry on, and from the Deck that reads as Cancel
#: not working: the row goes, and comes straight back.
#:
#: Keyed on the partial path rather than the upload id, because the id is one
#: per request and the thing being refused is a *file*: the path carries the
#: name and the sender's fingerprint, which is what stays the same across a
#: retry and differs for a genuinely different file.
#:
#: A dict rather than a set only so the oldest can be dropped; the values are
#: unused. Bounded for the same reason `_received` is -- a long session sending
#: many files should not grow a list nobody reads.
_cancelled: dict = {}
_CANCELLED_REMEMBERED = 50

# An inbox, and named as one. It was `roms` until games began being filed into
# `roms/<system>/` as they are added, which left one folder being both the heap
# things arrive in and the parent of the tidy library -- loose files sitting
# beside sorted folders forever. Two names, two jobs.
DEFAULT_SUBDIR = "transfer"


def default_dir(create=True):
    """`<home>/deckyemu/transfer`, created on demand.

    Its own folder rather than a guess at an existing ROM library. Uploads arriving
    from another device are unsorted and of unknown system, so dropping them into
    another setup's ROM folder would mix them into a library organised by console
    -- and which of those layouts to pick is not knowable. One predictable folder
    is easier to find later and easier to clean out.

    What is in here is what has not been added yet. Adding a game moves its ROM
    out, into `~/deckyemu/roms/<system>/`, so this empties itself as it is used.

    Created here rather than in `start()` so the picker can offer it before the
    server runs; `start()` still refuses a directory that does not exist, which is
    what catches a folder the user deleted underneath us.
    """
    # Not logged: the panel polls status every few seconds while the server runs,
    # and `start()` already records the folder it is saving into.
    return sysenv.user_dir(DEFAULT_SUBDIR, create=create)


def waiting_dir():
    """`default_dir()` when a file is sitting in it, otherwise "".

    The ROM picker opens here when this answers, and that is the only condition
    under which it should: this folder empties itself as games are added --
    adding one moves its ROM into `roms/<system>/` -- so it is empty most of the
    time, and opening a picker in an empty folder is precisely the miss that
    `ra_detect.default_rom_dir` stopped guessing to avoid.

    It exists because the received list is the only route to a transferred file
    and that list does not survive: `start()` clears it, so a file sent before a
    plugin reload, or one the user did not add before closing the dialog, has
    nowhere left to be reached from. It is still on disk, three navigations away
    from wherever the picker last opened.

    `create=False`, because this only asks a question. `default_dir()` creates on
    demand, and answering "is anything waiting?" must not be what brings the
    folder into existence.
    """
    directory = default_dir(create=False)
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                # The same two exclusions the received list uses: a partial
                # upload is not a file anyone can add, and a dotfile is not
                # something the user sent.
                if entry.name.startswith("."):
                    continue
                if entry.name.lower().endswith(_IGNORED_SUFFIXES):
                    continue
                if entry.is_file():
                    return directory
    except OSError:
        # Missing is the normal answer before anything has ever been sent, and
        # unreadable is not worth failing a status call over.
        return ""
    return ""


def _now():
    return time.time()


def local_ip():
    """The address another device on the same network can reach.

    Opening a UDP socket toward a public address reveals which interface would
    be used, without sending anything.
    """
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("8.8.8.8", 80))
        return probe.getsockname()[0]
    except OSError:
        return ""
    finally:
        probe.close()


def safe_name(name):
    """A filename that cannot escape the upload directory."""
    name = os.path.basename((name or "").replace("\\", "/")).strip()
    # Keep it recognisable but harmless: no control characters, no leading dots.
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).lstrip(".")
    return name[:180] or "upload.bin"


_UNSAFE_TAG = re.compile(r"[^0-9A-Za-z-]")


def _partial_path(destination, fingerprint):
    """Where a half-received file waits for the rest of itself.

    The sender's fingerprint -- its size and last-modified date -- is in the
    name, and that is the whole safety of resuming. Without it, "carry on from
    byte 900000000 of Game.iso" would append to whatever partial happened to be
    called that, and two different files spliced together produce a game that
    boots to nothing with no error anywhere to explain it. A different file gets
    a different partial, is offered 0, and uploads from the start.

    Anything without a fingerprint keeps the plain name and simply never
    resumes, which is the old behaviour and a safe one.
    """
    tag = _UNSAFE_TAG.sub("", fingerprint or "")[:40]
    return "%s%s.uploading" % (destination, "." + tag if tag else "")


def _partial_size(path):
    """How much of a partial is on disk, or 0 when there is none."""
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def same_secret(given, expected):
    """Constant-time comparison that tolerates anything off the network.

    Public so that anything else comparing a token off the network uses this
    rather than six lines of its own, which is how two copies would come to
    disagree about a fix neither remembers needing.

    secrets.compare_digest refuses a str holding any non-ASCII character --
    "comparing strings with non-ASCII characters is not supported" -- and both
    callers hand it text taken straight from a request. BaseHTTPRequestHandler
    decodes the request line as latin-1, so a raw high byte in the path becomes a
    non-ASCII character, and `GET /<any accented letter>` raised inside the
    handler and dropped the connection instead of answering 404. Comparing the
    encoded bytes keeps the timing property and cannot raise; the secrets
    themselves are ASCII, so anything that had to be substituted on the way in
    could never have matched.
    """
    if not expected:
        return False
    return secrets.compare_digest(
        (given or "").encode("utf-8", "replace"), expected.encode("utf-8")
    )


def _keep_alive(connection):
    """Notice a peer that has gone away without saying so.

    Superseding covers the sender that comes back. This covers the one that does
    not: after a suspend or a wifi change the connection is half open, and a
    handler blocked in rfile.read waits out the kernel's default keepalive --
    two hours -- holding a transfer in the panel that ended long ago, and with it
    the answer to "would closing this dialog cut something off". Roughly two
    minutes instead.

    Every option is looked up rather than assumed: TCP_KEEPIDLE and friends are
    Linux names, and the suite runs on Windows too.
    """
    settings = (("TCP_KEEPIDLE", 60), ("TCP_KEEPINTVL", 10), ("TCP_KEEPCNT", 6))
    try:
        connection.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        for name, value in settings:
            option = getattr(socket, name, None)
            if option is not None:
                connection.setsockopt(socket.IPPROTO_TCP, option, value)
    except OSError as error:
        # Not fatal: without it a dead connection is noticed late rather than
        # never, which is where this started.
        appenv.logger.info("Could not set keepalive: %s", error)


class _Handler(httpshim.BASE):
    server_version = "DeckyEmu"
    sys_version = ""

    def setup(self):
        super().setup()
        _keep_alive(self.connection)

    # BaseHTTPRequestHandler logs to stderr; route it to the plugin log instead.
    def log_message(self, fmt, *args):
        appenv.logger.info("fileserver: " + fmt, *args)

    def _authorised(self):
        """Path segments after the token, or None when the token is wrong.

        Split before decoding, and decode each segment separately. Decoding the
        whole path first would let an encoded slash (`%2F`) invent extra segments,
        which is exactly how a crafted filename would try to climb out of the
        upload folder.
        """
        with _state_lock:
            expected = _token
        if not expected:
            return None

        raw = self.path.split("?", 1)[0].split("#", 1)[0]
        segments = [segment for segment in raw.split("/") if segment]
        if not segments or not same_secret(segments[0], expected):
            return None

        return [urllib.parse.unquote(segment) for segment in segments[1:]]

    def _deny(self):
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send(self, status, body, content_type="text/plain; charset=utf-8"):
        payload = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        # No caching: the page lists files that change as they arrive.
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _send_file(self, path, name):
        """Stream a staged file as a download, or 404 if it has gone.

        Sent in chunks rather than read whole: this is the same code path that
        accepts multi-gigabyte ROMs, and a save backup holding an emulator's
        whole directory has no small upper bound either.

        A reader who closes the tab mid-download is ordinary, not an error --
        the write raises and there is nothing to recover, so it is logged at
        debug and the connection is dropped.
        """
        try:
            size = os.path.getsize(path)
            handle = open(path, "rb")
        except OSError:
            self._deny()
            return
        global _downloading
        with _state_lock:
            _downloading += 1
        try:
            self._stream(handle, size, name)
        finally:
            with _state_lock:
                _downloading -= 1

    def _write_all(self, data):
        """All of `data`: `wfile` is unbuffered, and one write over wifi can
        send only part of a large block."""
        view = memoryview(data)
        while view:
            sent = self.wfile.write(view)
            if not sent:
                raise OSError("connection closed")
            view = view[sent:]

    def _produce(self, producer, name):
        """Send a file made while it downloads, chunked.

        Chunked rather than read-until-close: the size is not known up front,
        and a download cut short then shows as failed in the browser instead
        of as a finished, broken file. The last chunk goes only on success.
        """
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Connection", "close")
        self.send_header(
            "Content-Disposition",
            'attachment; filename="%s"' % safe_name(name).replace('"', ""),
        )
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

        def send(data):
            if data:
                self._write_all(b"%x\r\n%s\r\n" % (len(data), data))

        global _downloading
        with _state_lock:
            _downloading += 1
        try:
            if producer(send):
                self._write_all(b"0\r\n\r\n")
        except OSError as error:
            appenv.logger.debug("Download stopped early: %s", error)
        finally:
            with _state_lock:
                _downloading -= 1

    def _stream(self, handle, size, name):
        with handle:
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(size))
            # `filename` so the browser saves it under the name the plugin
            # chose, which carries the date -- a second backup must not
            # silently replace the first in somebody's downloads folder.
            self.send_header(
                "Content-Disposition",
                'attachment; filename="%s"' % safe_name(name).replace('"', ""),
            )
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                while True:
                    chunk = handle.read(_CHUNK)
                    if not chunk:
                        break
                    self._write_all(chunk)
            except OSError as error:
                appenv.logger.debug("Download stopped early: %s", error)

    def _check_pin(self, given):
        """Whether `given` is the current code, counting failures.

        Locks out after PIN_ATTEMPTS so six digits cannot simply be enumerated.
        Compared with compare_digest even though a code is not a secret at rest --
        it is checked over the network, and there is no reason to leak its prefix
        through timing.
        """
        global _pin_attempts, _pin_locked
        with _state_lock:
            expected = _pin
            if _pin_locked or not expected:
                return False
            if same_secret((given or "").strip(), expected):
                return True
            _pin_attempts += 1
            if _pin_attempts >= PIN_ATTEMPTS:
                _pin_locked = True
        appenv.logger.warning(
            "fileserver: wrong code (%d/%d)%s",
            _pin_attempts,
            PIN_ATTEMPTS,
            " -- no further codes accepted" if _pin_locked else "",
        )
        return False

    def _redirect(self, location):
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        raw = self.path.split("#", 1)[0]
        path, _, query = raw.partition("?")

        # The code form is the only thing served without a token, and only at the
        # root, so nothing else about the server is reachable without one.
        if path in ("", "/"):
            _touch()
            code = urllib.parse.parse_qs(query).get("code", [""])[0]
            if code:
                if self._check_pin(code):
                    with _state_lock:
                        token = _token
                    self._redirect("/%s/" % token)
                    return
                self._send(200, _code_page(bad=True), "text/html; charset=utf-8")
                return
            self._send(200, _code_page(), "text/html; charset=utf-8")
            return

        rest = self._authorised()
        if rest is None:
            self._deny()
            return

        _touch()
        if not rest or rest == ["index.html"]:
            with _state_lock:
                report_only = not _uploads and bool(_report)
                offered = dict(_download) if not _uploads else {}
                setup = dict(_cloud_setup) if not _uploads else {}
                form = _account_form if not _uploads else None
            # Same rule as the report and the backup below: on a server started
            # for one errand, that errand is the page.
            if form:
                self._send(200, fileserver_page.account_page(form[0], _token), "text/html; charset=utf-8")
                return
            if setup:
                with _state_lock:
                    logins = dict(_cloud_logins)
                self._send(
                    200,
                    fileserver_page.cloud_page(setup, logins, _token),
                    "text/html; charset=utf-8",
                )
                return
            # Whoever came in by the six-digit code lands here, and on a server
            # that exists only to hand a backup over, the backup is the page --
            # the same rule the report follows below, for the same reason.
            if offered:
                self._send(
                    200,
                    fileserver_page.download_page(
                        offered["name"], offered.get("bytes", 0), _token,
                        offered.get("emulators") or [], offered.get("heading") or "",
                    ),
                    "text/html; charset=utf-8",
                )
                return
            # Whoever came in by the six-digit code lands here. On a server that
            # exists only to hand out a report, an upload form is both wrong and
            # a lie -- the PUT behind it refuses -- so the report is the page.
            if report_only:
                self._send(200, diagnostics.as_page(_report), "text/html; charset=utf-8")
                return
            self._send(200, _page(), "text/html; charset=utf-8")
        elif rest == ["files"]:
            with _state_lock:
                names = [entry["name"] for entry in _received]
            self._send(200, json.dumps(names), "application/json")
        elif len(rest) == 2 and rest[0] == "pending":
            # How much of this file the Deck already has. Asked before every
            # attempt, not only after a failure: re-picking the same file after
            # the page itself was reloaded then carries on rather than starting
            # again, and the answer is 0 whenever there is nothing to carry on
            # from, so one code path covers both.
            with _state_lock:
                uploads = _uploads
                directory = _target_dir
            if not uploads or not directory:
                self._deny()
                return
            asked = urllib.parse.parse_qs(query)
            fingerprint = asked.get("fp", [""])[0]
            partial = _partial_path(
                os.path.join(directory, safe_name(rest[1])), fingerprint
            )
            # A cancellation is reported *here*, before the sender starts a body
            # it is not allowed to send.
            #
            # Refusing the PUT is what stops the bytes, but it cannot be what
            # tells the sender why. The body of a PUT is the whole file, and a
            # reply sent without reading it closes a socket the sender is still
            # writing gigabytes into -- so the sender sees a reset connection
            # rather than a status, which is indistinguishable from the wifi
            # dropping. That is exactly what it did: "reconnecting", then
            # "connection lost" once the retries ran out, on a transfer that had
            # been deliberately cancelled.
            #
            # The probe is a GET with no body, so its answer always arrives.
            # `restart` is the sender saying this is a fresh pick rather than a
            # retry, and clearing the record here means the PUT that follows is
            # an ordinary one.
            restart = asked.get("restart", [""])[0] == "1"
            with _state_lock:
                if restart:
                    _cancelled.pop(partial, None)
                cancelled = not restart and partial in _cancelled
            self._send(
                200,
                json.dumps({"received": _partial_size(partial), "cancelled": cancelled}),
                "application/json",
            )
        elif rest == ["download"]:
            with _state_lock:
                offered = dict(_download)
            # Same rule as the report: 404 rather than an empty reply when
            # nothing is waiting. The address is guessable to anyone holding the
            # token, and "there is nothing here" is the honest answer.
            if not offered:
                self._deny()
                return
            if offered.get("producer"):
                self._produce(offered["producer"], offered["name"])
            else:
                self._send_file(offered["path"], offered["name"])
        elif rest == ["report"]:
            with _state_lock:
                report = _report
            # 404 rather than an empty page when nothing is waiting: the address
            # is guessable to anyone holding the token, and "there is no report"
            # is the honest answer rather than a blank one that looks broken.
            if not report:
                self._deny()
                return
            self._send(200, diagnostics.as_page(report), "text/html; charset=utf-8")
        else:
            self._deny()

    def do_POST(self):
        """The setup form's answer. Exists only while a setup is being offered.

        Its own verb rather than a branch of `do_PUT`, and that is the point:
        PUT is gated on `_uploads`, which is off for this errand, so writing the
        form into that path would have meant either loosening the gate that
        keeps a report from handing over a writable inbox, or carving an
        exception through it. A verb that answers nothing unless
        `offer_cloud_setup` was called is the narrower thing.
        """
        rest = self._authorised()
        if rest is None:
            self._deny()
            return

        # A link typed on the device that has a keyboard. Gated on `_uploads`
        # for the reason PUT is: a server started to hand out a report must not
        # also write into the ROM folder, and the token is the same one.
        if rest == ["fetch"]:
            with _state_lock:
                uploads = _uploads
            if not uploads:
                self._deny()
                return
            self._fetch()
            return

        if len(rest) == 1 and rest[0] in _FORM_FIELDS:
            self._account(rest[0])
            return

        with _state_lock:
            setup = dict(_cloud_setup)
            handler = _on_cloud_setup
        if not setup or handler is None:
            self._deny()
            return

        if rest != ["cloud"]:
            self._deny()
            return

        _touch()
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send(400, "A Content-Length is required.")
            return
        # A form is a few hundred bytes. The cap is here because this reads a
        # body into memory, and "how big" is decided by whoever is sending.
        if length <= 0 or length > 64 * 1024:
            self._send(400, "That is not a settings form.")
            return
        try:
            asked = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send(400, "That is not a settings form.")
            return
        if not isinstance(asked, dict):
            self._send(400, "That is not a settings form.")
            return

        values = asked.get("values")
        step = str(asked.get("step") or "")
        url = ""
        renewed = False
        global _cloud_busy
        with _state_lock:
            _cloud_busy += 1
        try:
            if step:
                with _state_lock:
                    login = _on_cloud_login
                if login is None:
                    self._deny()
                    return
                answer = login(
                    step,
                    str(asked.get("kind") or ""),
                    str(asked.get("pasted") or ""),
                )
                # A fourth value says a sign-in renewed a storage already there.
                ok, error, url = answer[:3]
                renewed = bool(answer[3]) if len(answer) > 3 else False
            else:
                ok, error = handler(
                    str(asked.get("kind") or ""),
                    values if isinstance(values, dict) else {},
                )
        except Exception as problem:
            # Inside a request thread. A throw here would answer nothing and the
            # page would sit on "Checking..." forever.
            appenv.logger.exception("Cloud setup failed: %s", problem)
            ok, error, url = False, hardware.say("The Deck could not finish that."), ""
        finally:
            # Released whichever way it went, and before the answer is written:
            # what this holds the server up for is the work, and the write is
            # what the holding was for.
            with _state_lock:
                _cloud_busy = max(0, _cloud_busy - 1)

        self._send(
            200,
            # No name goes either way. rclone needs one and nobody else does,
            # so the Deck picks it; the page says the service, which it already
            # knows because it is the option somebody chose.
            json.dumps({"ok": bool(ok), "error": error or "", "url": url or "",
                        "renewed": renewed}),
            "application/json",
        )

    def _account(self, kind):
        """A sign-in form's answer, handed to whatever offered the form."""
        with _state_lock:
            form = _account_form
        handler = form[1] if form and form[0] == kind else None
        if handler is None:
            self._deny()
            return
        _touch()
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        # A few short fields. Capped because the body is read into memory.
        if length <= 0 or length > 4096:
            self._send(400, "That is not a sign-in form.")
            return
        try:
            asked = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            asked = None
        if not isinstance(asked, dict):
            self._send(400, "That is not a sign-in form.")
            return
        try:
            ok, error = handler(*(str(asked.get(field) or "") for field in _FORM_FIELDS[kind]))
        except Exception as problem:
            # Inside a request thread: a throw would leave the page waiting.
            appenv.logger.exception("%s sign-in failed: %s", kind, problem)
            ok, error = False, hardware.say("The Deck could not finish that.")
        self._send(200, json.dumps({"ok": bool(ok), "error": error or ""}), "application/json")

    def _fetch(self):
        """Answer `POST /<token>/fetch` with what the link turned into."""
        _touch()
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send(400, "A Content-Length is required.")
            return
        # A URL is a line of text. The cap is here because this reads a body
        # into memory and how big it is belongs to whoever is sending.
        if length <= 0 or length > 8 * 1024:
            self._send(400, "That is not a link.")
            return
        try:
            asked = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send(400, "That is not a link.")
            return
        if not isinstance(asked, dict):
            self._send(400, "That is not a link.")
            return

        name, error = fetch_definition(str(asked.get("url") or "").strip())
        self._send(
            200,
            json.dumps({"ok": not error, "error": error, "name": name}),
            "application/json; charset=utf-8",
        )

    def do_PUT(self):
        # A server started to hand out a report does not take files. The token
        # is the same one, so anyone shown the report could otherwise write into
        # the ROM folder -- which is not what showing somebody a report is meant
        # to offer, and not something they could tell they had been given.
        with _state_lock:
            if not _uploads:
                self._deny()
                return

        rest = self._authorised()
        # Exactly /<token>/upload/<name>: no deeper paths to reason about.
        if rest is None or len(rest) != 2 or rest[0] != "upload":
            self._deny()
            return

        with _state_lock:
            directory = _target_dir
        if not directory or not os.path.isdir(directory):
            self._send(500, "The upload folder is no longer there.")
            return

        name = safe_name(rest[1])
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send(400, "A Content-Length is required.")
            return
        destination = os.path.join(directory, name)
        # Written alongside then renamed, so a partial transfer is never mistaken
        # for a complete ROM.
        partial = _partial_path(destination, self.headers.get("X-Upload-Id"))

        # A file the user cancelled is refused rather than restarted.
        #
        # `X-Upload-Restart` is how the sender says this is a fresh pick rather
        # than a retry, which is a distinction only that end can make: a retry
        # after a dropped connection and a person choosing the same file again
        # are the same request otherwise. The page sends it on a job's first
        # attempt and never on a retry, so cancelling stops the transfer and
        # sending the file again still works.
        #
        # 410 rather than 409, which already means "we disagree about the
        # offset" and is the sender's cue to retry with a corrected one. This
        # one is terminal, and the page treats it as such.
        restart = (self.headers.get("X-Upload-Restart") or "") == "1"
        with _state_lock:
            if restart:
                _cancelled.pop(partial, None)
            refused = not restart and partial in _cancelled
        if refused:
            appenv.logger.info("Refusing to restart %s; it was cancelled", name)
            self._send(410, hardware.say("Cancelled on the Deck."))
            return

        # Where in the file this body starts. Content-Length is the rest from
        # here, not the whole game, so everything the panel shows has to be told
        # about both numbers or a resumed 4 GB ROM reports itself as the 1.5 GB
        # that is left.
        try:
            offset = int(self.headers.get("X-Upload-Offset") or 0)
        except ValueError:
            offset = -1

        # **Stop the request this replaces, and wait for it to be gone, before
        # measuring the file.** It used to be measured first and superseded
        # after, and the old handler -- still blocked in a read on a connection
        # the sender had given up on -- wrote one last piece in between. The new
        # request then appended after bytes it had not counted, and the game
        # came out 506,113 bytes too long, duplicated in the middle, with the log
        # saying it had arrived whole. Measured on a Deck on a 6.4GB NSP.
        if supersede(partial) and not _wait_until_released(partial):
            # Still writing after the wait. Measuring now would be the same
            # race, so the sender is told to ask again instead.
            self._send(409, str(_partial_size(partial)))
            return
        already = _partial_size(partial)
        if offset < 0 or offset != already:
            # The sender and the Deck disagree about what is here. The answer
            # carries the truth rather than a bare refusal, so a retry needs one
            # round trip instead of two.
            self._send(409, str(already))
            return
        if length < 0 or (length <= 0 and offset <= 0):
            self._send(400, "Empty upload.")
            return
        # A body of nothing on top of an offset is a sender saying "you have all
        # of it, finish the file" -- which is what a connection that died on the
        # last chunk leaves behind, and it is a rename rather than a transfer.
        total = offset + length

        # Before this request is registered, so the panel never shows the two of
        # them at once. Whatever was still holding these bytes is finished --
        # this request is the sender saying so.
        supersede(partial)

        global _upload_seq
        with _state_lock:
            _upload_seq += 1
            upload_id = _upload_seq
            _in_flight[upload_id] = {
                "name": name,
                "received": offset,
                "total": total,
                "at": _now(),
                # Both are for cancel(): the socket is how a read blocked waiting
                # for the next chunk gets unstuck, and the path is what a sweep
                # must not delete while this handler still owns it.
                "connection": self.connection,
                "partial": partial,
                "cancelled": False,
                # Set by supersede() rather than by a user: same stop, opposite
                # answer about the file.
                "superseded": False,
            }
        try:
            self._receive(upload_id, partial, destination, name, length, directory, offset,
                          self.headers.get("X-Upload-System") or "")
        finally:
            with _state_lock:
                _in_flight.pop(upload_id, None)

    def _reply(self, status, body):
        """Reply, tolerating a connection that has already gone.

        A cancelled upload has had its socket shut down deliberately, and a client
        that walked away has closed its own. In both cases there is nobody left to
        tell, and letting the write raise here would escape the handler and be
        logged as a crash rather than the ordinary end of a transfer.
        """
        try:
            self._send(status, body)
        except OSError as error:
            appenv.logger.info("No one left to reply to: %s", error)

    def _receive(self, upload_id, partial, destination, name, length, directory, offset=0,
                 system=""):
        received = 0
        cancelled = False
        total = offset + length
        try:
            # Appended to when this is the rest of a file, truncating only when
            # it is the start of one. The offset was checked against the size on
            # disk before the entry was made, so append lands exactly there.
            with open(partial, "ab" if offset else "wb") as handle:
                while received < length:
                    chunk = self.rfile.read(min(_CHUNK, length - received))
                    if not chunk:
                        break
                    handle.write(chunk)
                    received += len(chunk)
                    # Published per chunk, which is what makes a slow transfer
                    # visibly a slow transfer rather than a stalled one, and is
                    # also where a cancel is noticed between reads.
                    with _state_lock:
                        entry = _in_flight.get(upload_id)
                        if entry is not None:
                            entry["received"] = offset + received
                            cancelled = bool(entry["cancelled"])
                    if cancelled:
                        break
                    _touch()
        except OSError as error:
            # A cancel shuts the socket down deliberately, so the read failing is
            # the expected way this ends rather than a fault worth warning about.
            cancelled = cancelled or _was_cancelled(upload_id)
            if not cancelled:
                appenv.logger.warning("Upload of %s failed: %s", name, error)
                # The partial stays. This is what a dropped connection looks
                # like from here, and throwing away an hour of a 4 GB ROM
                # because the wifi blinked is the failure resuming exists to
                # end. Litter is bounded: the next server session sweeps it.
                self._reply(500, "Could not write the file: %s" % error)
                return

        cancelled = cancelled or _was_cancelled(upload_id)
        if cancelled and _was_superseded(upload_id):
            # A newer request is appending to this very file, so this one only
            # steps aside: it is not a cancel, and must not be logged or answered
            # as one -- nothing the user did stopped it.
            appenv.logger.info(
                "Gave %s up at %d of %d bytes; a newer request has it",
                name, offset + received, total,
            )
            self._reply(409, "Superseded by a newer request.")
            return

        if cancelled:
            # Kept, like any other stop. It used to be deleted, and that turned a
            # transfer which only *looked* stuck -- resumed at 3GB over a link
            # running at 1MB/s -- into one that started again from zero when
            # somebody pressed Cancel to get out of it. Cancel stops the sender;
            # `_cancelled` is what keeps it stopped. Sending the file again
            # carries on from here, and the next server session sweeps what
            # nobody came back for.
            appenv.logger.info(
                "Cancelled %s at %d of %d bytes; kept in case it is sent again",
                name, offset + received, total,
            )
            self._reply(499, "Cancelled.")
            return

        if received != length:
            # Kept, so the sender can carry on from here. Nothing is renamed
            # into place, so a half-file is still never mistaken for a game.
            appenv.logger.info(
                "Upload of %s stopped at %d of %d bytes; keeping it to resume",
                name, offset + received, total,
            )
            self._reply(400, "Upload ended early.")
            return

        # The file on disk, not this request's arithmetic. `offset + received`
        # is what the log used to report as arrived, and it said a game had come
        # in whole while the file held half a megabyte twice. A size that does
        # not match is a file whose bytes cannot be trusted anywhere, so it goes
        # rather than being renamed into something that looks like a game; the
        # sender's retry asks again and starts over.
        on_disk = _partial_size(partial)
        if on_disk != total:
            appenv.logger.warning(
                "Discarded %s: %d bytes on disk where %d were sent",
                name, on_disk, total,
            )
            _quiet_remove(partial)
            self._reply(500, "The file did not come out the right size. Sending it again.")
            return

        try:
            os.replace(partial, destination)
        except OSError as error:
            _quiet_remove(partial)
            self._reply(500, "Could not finish the file: %s" % error)
            return

        # What the *plugin* wants done with a completed arrival, before anything
        # is told the file is here. This module owns sockets, tokens and the
        # lockout; where a particular kind of file belongs is policy and lives in
        # `plugin_transfers` -- a save backup is moved out of the ROM inbox here,
        # and everything else is left where it landed.
        #
        # Nothing it raises may cost the upload: the bytes are on disk and the
        # sender is waiting for a 200, so a failed filing is a tidiness problem
        # and the original path is still a real file.
        name, note = _file_arrived(destination, total)
        _remember_system(os.path.join(directory, name), system)

        appenv.logger.info("Received %s (%d bytes) into %s", name, total, directory)
        self._reply(200, note or "ok")


def _file_arrived(destination, total):
    """File a completed arrival and list it. Returns the name it ended up under.

    What the *plugin* wants done with it runs first, before anything is told the
    file is here. This module owns sockets, tokens and the lockout; where a
    particular kind of file belongs is policy and lives in `plugin_transfers` --
    a save backup is moved out of the ROM inbox there, and everything else is
    left where it landed.

    Nothing the handler raises may cost the file: the bytes are on disk and the
    sender is waiting for an answer, so a failed filing is a tidiness problem
    and the original path is still a real file.
    """
    name = os.path.basename(destination)
    note = ""
    with _state_lock:
        arrived = _on_arrival
    if arrived:
        try:
            # A path, or (path, note): what became of it, for the sender.
            filed = arrived(destination) or destination
            if isinstance(filed, tuple):
                filed, note = filed
            destination = filed or destination
            name = os.path.basename(destination)
        except Exception as error:  # noqa: BLE001 - see above
            appenv.logger.warning("Arrival handler failed for %s: %s", name, error)

    with _state_lock:
        # The whole file, not one request's share of it: a resumed upload sends
        # only the rest, and the list is about what the Deck now has.
        _received.append({"name": name, "path": destination, "size": total, "at": _now()})
        del _received[:-50]
    return name, note


def fetch_definition(url):
    """Download a definition named by a URL into the inbox. (name, error).

    **The keyboard is on the other device, so the address is typed there.** The
    page this answers is already open on a phone or a laptop -- that is how the
    files get here -- and typing `https://...` on a trackpad in Game Mode is the
    thing this plugin exists to avoid.

    **It downloads, it does not import.** The file lands in the transfer folder
    and stops, so the preview and the confirmation stay the only way in and this
    adds no way to install anything that did not already exist.

    **Definitions only.** A box that fetches any URL into the inbox is a
    downloader for games, and this plugin ships no games and fetches none. What
    is fetched is capped at a definition's size and then has to *be* one -- a
    JSON object carrying an `id` or a `definitions` list -- or it is deleted
    without ever having been under a name the inbox would show.
    """
    from emulator_catalog import imported  # deferred: it pulls in the catalog

    if not net.is_web_url(url):
        return "", "That is not an http:// or https:// address."

    with _state_lock:
        directory = _target_dir
        uploads = _uploads
    if not uploads:
        return "", "This link does not accept files."
    if not directory or not os.path.isdir(directory):
        return "", "The upload folder is no longer there."

    # **What arrived decides, not what the link was called.** The suffix was the
    # test at first, read off the address before anything was fetched -- which
    # refused every shortened link, because `bit.ly/abc123` says nothing about
    # what it redirects to. Reading the file instead is both the fix and the
    # stronger check: a name proves nothing, and one that ends in the suffix
    # while holding something else used to pass.
    raw = urllib.parse.unquote(
        urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1]).strip()
    stem = safe_name(raw) if raw else ""
    if stem.endswith(imported.SUFFIX):
        stem = stem[:-len(imported.SUFFIX)]
    name = (stem.rsplit(".", 1)[0] or "definitions") + imported.SUFFIX

    destination = os.path.join(directory, name)
    # Under a name nothing will pick up until it has been read: the inbox is
    # browsed and listed, and a file that turns out not to be a definition must
    # never have sat there looking like one.
    partial = destination + ".part"
    ok, error = net.download(url, partial, max_bytes=imported.MAX_BYTES)
    if not ok:
        _quiet_remove(partial)
        # Not `error`: that is `str()` of a urllib exception, and
        # `<urlopen error [Errno 111] Connection refused>` on a phone screen is
        # the plugin thinking aloud. The detail belongs in the log, where
        # somebody diagnosing it will look.
        appenv.logger.warning("Could not fetch %s: %s", url, error)
        return "", hardware.say("The Deck could not reach that address.")
    try:
        with open(partial, "r", encoding="utf-8") as handle:
            body = json.loads(handle.read(imported.MAX_BYTES))
    except (OSError, ValueError, UnicodeDecodeError):
        _quiet_remove(partial)
        return "", "That link is not a definition. Send a file for anything else."
    # An empty list is the right kind of file holding nothing, which the import
    # is the place to say. This is asking what the file *is*.
    if not isinstance(body, dict) or not (
            body.get("id") or isinstance(body.get("definitions"), list)):
        _quiet_remove(partial)
        return "", "That link is not a definition. Send a file for anything else."

    try:
        total = os.path.getsize(partial)
        os.replace(partial, destination)
    except OSError as problem:
        _quiet_remove(partial)
        return "", "Could not finish the file: %s" % problem

    name, _note = _file_arrived(destination, total)
    appenv.logger.info("Fetched %s (%d bytes) from %s", name, total, url)
    return name, ""


def _quiet_remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _was_cancelled(upload_id):
    with _state_lock:
        entry = _in_flight.get(upload_id)
        return bool(entry and entry["cancelled"])


def cancel(upload_id=None):
    """Abandon one upload, or every one. Returns how many were signalled.

    Two steps, because either alone is not enough. The flag is what tells the
    handler this was deliberate, so it says "cancelled" rather than reporting a
    fault, and `_cancelled` refuses the sender's automatic retry. The partial is
    kept either way, so choosing the file again resumes. Shutting the socket down is what
    makes that happen *now*: the handler spends nearly all of its time blocked in
    rfile.read waiting for the next chunk, and on a connection that has stalled --
    which is the one you most want to abandon -- that read might never return on
    its own.

    The handler still owns the cleanup. Deleting the file from here would race
    the thread that is writing it.
    """
    with _state_lock:
        targets = [
            (key, entry)
            for key, entry in _in_flight.items()
            if upload_id in (None, 0, key)
        ]
        for _key, entry in targets:
            entry["cancelled"] = True
            # Remembered past the end of this request. Without it the sender's
            # ordinary retry is indistinguishable from a resume and the file
            # starts over -- see `_cancelled`.
            partial = entry.get("partial")
            if partial:
                _cancelled[partial] = _now()
                for stale in list(_cancelled)[:-_CANCELLED_REMEMBERED]:
                    del _cancelled[stale]
        connections = [entry.get("connection") for _key, entry in targets]

    # Outside the lock: shutdown can block, and the handler needs the lock to
    # notice the flag we just set.
    for connection in connections:
        if connection is None:
            continue
        try:
            connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            # Already gone, which is the outcome we were asking for.
            pass

    if targets:
        appenv.logger.info("Cancelling %d upload(s)", len(targets))
    return len(targets)


def _was_superseded(upload_id):
    with _state_lock:
        entry = _in_flight.get(upload_id)
        return bool(entry and entry.get("superseded"))


def supersede(partial):
    """Retire any earlier request still holding `partial`. Returns how many.

    A resume is proof that the request it replaces has been abandoned: nobody
    asks to carry on from byte N while still believing in the connection that
    stopped at N. The Deck cannot work that out on its own. A suspend leaves the
    old connection half open -- the sender's side is gone, but nothing ever
    reached here to say so -- and the handler sits in rfile.read waiting for
    bytes that will never come, holding its entry in the panel as a transfer
    that is arriving forever at the byte it stopped on. Measured on a Deck: a
    54-second suspend, the file completed on the new request, and the old one
    was still listed above it frozen at 586 MB.

    Deliberately not `cancel`, which records the file as cancelled and so
    refuses every later attempt at it -- including the new request, which is
    the sender carrying on. This says stop this one request and nothing else.
    """
    with _state_lock:
        targets = [
            (key, entry)
            for key, entry in _in_flight.items()
            if entry.get("partial") == partial
        ]
        for _key, entry in targets:
            entry["cancelled"] = True
            entry["superseded"] = True
        connections = [entry.get("connection") for _key, entry in targets]

    # Outside the lock, for the reason cancel() does it outside the lock: the
    # shutdown is what wakes a handler that is blocked reading, and that handler
    # needs the lock to see the flag we just set.
    for connection in connections:
        if connection is None:
            continue
        try:
            connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    if targets:
        appenv.logger.info(
            "Superseded %d earlier request(s) for %s",
            len(targets), os.path.basename(partial),
        )
    return len(targets)


#: How long a resume waits for the request it replaces to let go. The shutdown
#: in `supersede` releases a handler blocked in a read at once on Linux; this
#: only bounds the case where it does not, which then answers "ask again".
_RELEASE_WAIT = 10.0


def _wait_until_released(partial, timeout=_RELEASE_WAIT):
    """Whether no request holds `partial` any more, waiting up to `timeout`.

    Asked by a resume after `supersede`, and before anything measures the file:
    until the old handler has left `_in_flight` it may still write, and a size
    read before that write is the offset that duplicated bytes into a game.
    """
    deadline = time.monotonic() + timeout
    while True:
        with _state_lock:
            held = any(entry.get("partial") == partial for entry in _in_flight.values())
        if not held:
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)


def sweep_partials(directory):
    """Delete .uploading leftovers in `directory` that no live transfer owns.

    A partial outlives the request that wrote it on purpose -- that is what the
    sender resumes from -- so this is where they are finally cleared, and it is
    called from `start()`. One server session is the life of a resumable file:
    long enough to cover a dropped connection, a locked phone or a page reload,
    and short enough that a folder the user browses for ROMs is not accumulating
    half-files from last week. A partial abandoned by an unload or a power cut
    has nothing that remembers it at all and goes the same way.

    Files a running upload is writing are excluded by path, so this is safe to
    call while transfers are in progress.
    """
    if not directory or not os.path.isdir(directory):
        return []

    with _state_lock:
        live = {entry["partial"] for entry in _in_flight.values() if entry.get("partial")}

    removed = []
    try:
        names = os.listdir(directory)
    except OSError as error:
        appenv.logger.warning("Could not scan %s for leftovers: %s", directory, error)
        return []

    for name in names:
        if not name.endswith(".uploading"):
            continue
        path = os.path.join(directory, name)
        if path in live or not os.path.isfile(path):
            continue
        _quiet_remove(path)
        if not os.path.exists(path):
            removed.append(path)

    if removed:
        appenv.logger.info("Removed %d unfinished upload(s) from %s", len(removed), directory)
    return removed


def _touch():
    global _last_activity
    with _state_lock:
        _last_activity = _now()


def _code_page(bad=False):
    """The code form, rendered from the server's own attempt counters."""
    with _state_lock:
        locked = _pin_locked
        remaining = max(0, PIN_ATTEMPTS - _pin_attempts)
    return fileserver_page.code_page(locked, remaining, bad=bad, digits=PIN_DIGITS)


def _page():
    """The upload page, rendered from one consistent read of the state.

    Everything the page shows is taken under the lock in one go and handed over
    together, rather than read field by field while the markup is assembled: an
    upload finishing between two of those reads would put a file in the Received
    list and the pre-change heading above it.
    """
    with _state_lock:
        directory = _target_dir
        arrived = [(entry["name"], entry["size"]) for entry in _received]
        token = _token
        durable = _durable
        report = bool(_report)
    systems = offered_systems()
    # Each file's platform, as the row said when it was sent, so a reload says
    # it too. Outside the lock: it reads a file.
    labels = {one[0]: one[1] for one in systems}
    arrived = [
        (name, size, labels.get(systemhint.hint_for(os.path.join(directory or "", name)), ""))
        for name, size in arrived
    ]
    return fileserver_page.upload_page(directory, arrived, token, durable, report, systems)


def offered_systems():
    """The platforms the upload page offers, or [] when none can be listed."""
    with _state_lock:
        source = _systems_source
    if source is None:
        return []
    try:
        return list(source())
    except Exception:  # noqa: BLE001 - a page without the choice still sends files
        appenv.logger.exception("Could not list the platforms for the upload page")
        return []


def _remember_system(path, system):
    """Keep the platform the sender picked, if it is one the page offered."""
    if not system or not os.path.isfile(path):
        return
    if system not in {one[0] for one in offered_systems()}:
        appenv.logger.info("Ignoring platform %r for %s: not offered", system, path)
        return
    try:
        systemhint.remember(path, system)
    except OSError as error:
        appenv.logger.warning("Could not keep the platform for %s: %s", path, error)


def set_systems_source(source):
    """Say how to list the platforms the upload page offers."""
    global _systems_source
    with _state_lock:
        _systems_source = source


def set_arrival_handler(handler):
    """Say what to do with each completed upload. See `_on_arrival`."""
    global _on_arrival
    with _state_lock:
        _on_arrival = handler


def offer_download(path="", name="", size=0, emulators=(), producer=None, heading=""):
    """Make a staged file downloadable at `/<token>/download`. No path withdraws it.

    `producer` instead of a path makes the file as it is downloaded:
    `producer(send)` writes it through `send` and returns whether it finished.
    `heading` names it on the page (a save backup by default).

    The file is not copied or held open -- what is kept is where it is, so
    withdrawing costs nothing and the caller stays free to delete it. Deleting it
    while it is still offered is safe too: the handler opens it per request and
    answers 404 when it has gone, which is the same answer as never having
    offered it.
    """
    global _download
    with _state_lock:
        _download = (
            {"path": path, "name": name or os.path.basename(path),
             "bytes": size, "emulators": list(emulators),
             "producer": producer, "heading": heading}
            if path or producer
            else {}
        )
    return bool(_download)


def offer_cloud_setup(backends=None, handler=None, logins=None, login_handler=None):
    """Serve the storage setup form at `/<token>/`. No backends withdraws it.

    The handlers are taken here rather than set separately, so a server can
    never be showing a form that nothing is listening behind -- which would be a
    page that accepts a password and quietly does nothing with it.

    `logins` are the providers set up by signing in rather than by filling
    fields in. They reach the same page and the same POST, and differ only in
    what the page asks for.
    """
    global _cloud_setup, _on_cloud_setup, _cloud_logins, _on_cloud_login
    with _state_lock:
        _cloud_setup = dict(backends or {})
        _cloud_logins = dict(logins or {}) if backends else {}
        _on_cloud_setup = handler if backends else None
        _on_cloud_login = login_handler if backends else None
    return bool(backends)


def offer_account_form(kind, handler=None):
    """Serve a sign-in form (a key of _FORM_FIELDS) at `/<token>/`. None
    withdraws it. The page only exists while something is listening behind it."""
    global _account_form
    with _state_lock:
        _account_form = (kind, handler) if handler else None
    return handler is not None


def offer_cheevos_setup(handler=None):
    return offer_account_form("cheevos", handler)


def offer_report(report):
    """Make a diagnostic report readable at `/<token>/report`. "" withdraws it.

    Held in memory only. It is a snapshot of a moment worth reporting, not a
    file the plugin owns, and writing it down would leave a copy of the log tail
    on the device for nobody to clean up.
    """
    global _report
    with _state_lock:
        _report = report or ""
    return bool(report)


def _paused_count():
    """Half-received files that nobody is sending at this moment.

    A resumable transfer between attempts has no request and no `_in_flight`
    entry, so every "is anything going on here" test answers no -- and the one
    that matters is the dialog's Done button, which would stop the server out
    from under a sender that is seconds from reconnecting. This is what says
    otherwise. Counted off the disk rather than remembered, because the whole
    point of the partial is that it outlives whatever wrote it.
    """
    with _state_lock:
        directory = _target_dir
        live = {entry["partial"] for entry in _in_flight.values() if entry.get("partial")}
        # A cancelled file keeps its partial now, so it can be resumed if it is
        # sent again -- but nothing is coming back for it on its own, and
        # counting it would hold the server up and call it Paused.
        stopped = set(_cancelled)
    if not directory:
        return 0
    try:
        names = os.listdir(directory)
    except OSError:
        return 0
    return sum(
        1
        for name in names
        if name.endswith(".uploading")
        and os.path.join(directory, name) not in live
        and os.path.join(directory, name) not in stopped
    )


#: `<name>.<size>-<modified>`: what `_partial_path` leaves once `.uploading` is
#: taken off, when the sender sent a fingerprint. The size is the whole file's.
_TAGGED_PARTIAL = re.compile(r"^(?P<name>.+)\.(?P<size>\d+)-\d+$")


def stopped_files():
    """Half-sent files nobody is sending, for the transfer dialog to list.

    A cancel keeps its partial, so choosing the file again carries on -- and
    that made them invisible: the received list skips half-files, and the only
    thing that ever cleared one was the next server session's sweep. Listed so
    each can be deleted from Game Mode.

    What is being written right now is excluded; that row is an arriving
    transfer with a Cancel button, not a stopped one.
    """
    directory = saving_into()
    with _state_lock:
        live = {entry["partial"] for entry in _in_flight.values() if entry.get("partial")}
        cancelled = set(_cancelled)
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return []

    found = []
    for partial in names:
        if not partial.endswith(".uploading"):
            continue
        path = os.path.join(directory, partial)
        if path in live or not os.path.isfile(path):
            continue
        stem = partial[: -len(".uploading")]
        match = _TAGGED_PARTIAL.match(stem)
        found.append({
            "name": match.group("name") if match else stem,
            "partial": partial,
            "received": _partial_size(path),
            "total": int(match.group("size")) if match else 0,
            "cancelled": path in cancelled,
        })
    return found


def discard_partial(partial):
    """Delete a stopped transfer's half-file by its name. Returns `(removed, error)`.

    By bare name out of the folder transfers land in, and only a `.uploading`
    file, so nothing else on the Deck can be named. A partial still being
    written is refused -- deleting it would race the thread writing it, and
    Cancel is the button for that row. The cancelled mark goes too, so sending
    the file again later starts fresh rather than being refused.
    """
    if (not partial or partial != os.path.basename(partial)
            or partial in (".", "..") or not partial.endswith(".uploading")):
        return False, "That is not a stopped transfer."
    path = os.path.join(saving_into(), partial)
    with _state_lock:
        if any(entry.get("partial") == path for entry in _in_flight.values()):
            return False, "That file is still arriving. Cancel it first."
        _cancelled.pop(path, None)
    if not os.path.isfile(path):
        # Already gone is what the caller asked for.
        return False, ""
    try:
        os.remove(path)
    except OSError as error:
        return False, "Could not delete it: %s" % error
    appenv.logger.info("Discarded the stopped transfer %s", partial)
    return True, ""


def status():
    # Before the lock: it reads the directory, and holding the lock across a
    # filesystem call would put every upload's per-chunk progress write behind it.
    paused = _paused_count()
    # Same reason, and it takes the lock itself to read what is live.
    stopped = stopped_files()
    # Outside the lock, for the same reason `paused` is: both read the disk, and
    # holding the state lock across a directory scan would block every upload
    # handler trying to register itself.
    waiting = received_files()
    with _state_lock:
        running = _server is not None
        return {
            "running": running,
            # Where the report is, when there is one. Given as a whole address
            # rather than as a flag so the panel has nothing to assemble.
            "report_url": ("http://%s:%d/%s/report" % (_host_ip, _server.server_port, _token))
            if running and _host_ip and _report
            else "",
            # And where a staged file is, on the same terms. The name comes back
            # with it because the panel says what is being offered, and the
            # backup's name carries the date it was taken.
            "download_url": ("http://%s:%d/%s/download"
                             % (_host_ip, _server.server_port, _token))
            if running and _host_ip and _download
            else "",
            # Non-zero means stopping now would cut a download off, exactly as
            # `uploading` does for the other direction.
            # Non-zero means a settings form is mid-answer: the remote may
            # already exist while the page waits to be told whether it works.
            "settling": _cloud_busy if running else 0,
            "downloading": _downloading if running else 0,
            "download_name": _download.get("name", "") if running else "",
            "download_bytes": _download.get("bytes", 0) if running else 0,
            # Trailing slash so the address also works if typed by hand and any
            # relative link on the page resolves inside the token path.
            "url": ("http://%s:%d/%s/" % (_host_ip, _server.server_port, _token))
            if running and _host_ip
            else "",
            # What to type on a device with a keyboard: short address, then code.
            "short_url": ("http://%s:%d/" % (_host_ip, _server.server_port))
            if running and _host_ip
            else "",
            "pin": _pin if running else "",
            "pin_locked": _pin_locked,
            # Whether this server is an inbox, as opposed to one that only hands
            # something out. Not the same question as `uploading` below, which
            # counts transfers happening right now: an idle transfer session is
            # still an open inbox, and something starting an errand that needs
            # the inbox shut has to be able to tell the difference.
            "accepts_uploads": _uploads if running else False,
            # Non-zero means a transfer would be cut off by stopping now.
            "uploading": len(_in_flight),
            # And so does this one: a transfer between two attempts is not
            # arriving, but stopping the server is still the end of it.
            "paused": paused if running else 0,
            # Oldest first, so a list of them stays in a stable order as they
            # come and go rather than reshuffling under the reader.
            "uploads": [
                {
                    # The handle cancel() is addressed by. A name would not do:
                    # two devices can send the same filename at once.
                    "id": key,
                    "name": entry["name"],
                    "received": entry["received"],
                    "total": entry["total"],
                    "cancelled": entry["cancelled"],
                }
                for key, entry in sorted(
                    _in_flight.items(), key=lambda item: item[1]["at"]
                )
            ],
            "port": _server.server_port if running else 0,
            "target_dir": _target_dir,
            # What is in the folder, not what this process took delivery of.
            # The plugin layer used to overwrite this field with exactly that,
            # in four places, because the two disagreed -- so they agree here
            # instead and there is one answer to the question.
            "received": waiting,
            # Half-files nobody is sending, deletable one at a time. See
            # `stopped_files`.
            "stopped": stopped,
            "idle_seconds": int(_now() - _last_activity) if running else 0,
            "idle_timeout": IDLE_TIMEOUT,
        }


_host_ip = ""


def _bind(port):
    """(server, error). Falls back to any free port when a chosen one is taken."""
    candidates = [port, 0] if port else [0]
    last = None
    for candidate in candidates:
        try:
            # Port 0 lets the OS pick a free one; 8080 in particular is taken by
            # Steam's CEF debugging, which is why nothing here is hardcoded.
            return httpshim.SERVER(("0.0.0.0", candidate), _Handler), ""
        except OSError as error:
            last = error
            if candidate:
                # A remembered port that something else has taken should cost a
                # changed address, not a failed transfer.
                appenv.logger.warning(
                    "Port %d is unavailable (%s); taking any free port instead",
                    candidate,
                    error,
                )
    return None, "Could not start the server: %s" % last


def allow_uploads():
    """Let a server started for a report accept files after all.

    Called when a transfer begins on a server that is already up. Without it,
    reading a report first and sending a ROM second would refuse the ROM.
    """
    global _uploads
    with _state_lock:
        _uploads = True


def start(target_dir, port=0, token="", uploads=True):
    """Start the server, returning the same shape as `status()`.

    `port` and `token` are how a bookmarked link keeps working. Both default to
    "mint a new one", which is the behaviour that leaves nothing usable behind at
    the end of a session. Passing the pair recorded from a previous session
    reproduces the same URL, so a device that saved it needs neither the address
    nor the code again -- and the caller is expected to persist whatever comes
    back, since a requested port may have been taken and fallen back from.
    """
    global _server, _thread, _token, _target_dir, _last_activity, _host_ip
    global _pin, _pin_attempts, _pin_locked, _durable, _uploads

    if not httpshim.available():
        return {"error": httpshim.UNAVAILABLE}
    if not target_dir or not os.path.isdir(target_dir):
        return {"error": "Choose a folder that exists to receive files into."}
    if not os.access(target_dir, os.W_OK):
        return {"error": "Cannot write into %s" % target_dir}

    with _state_lock:
        already = _server is not None
    if already:
        stop()

    ip = local_ip()
    if not ip:
        return {"error": hardware.say("This Deck does not appear to be on a network.")}

    server, bind_error = _bind(port)
    if server is None:
        return {"error": bind_error}

    server.daemon_threads = True

    with _state_lock:
        _server = server
        _host_ip = ip
        # Reused when one was supplied, which is what a saved link depends on.
        _token = token or secrets.token_urlsafe(TOKEN_BYTES)
        # Only a link that is both the same address and the same token is worth
        # bookmarking, and a fallen-back port is neither.
        _durable = bool(token) and server.server_port == port
        # A fresh code per session, and a fresh allowance of wrong guesses. Both
        # reset here rather than on stop, so a locked-out server recovers by being
        # started again -- which is what the panel tells the user to do.
        _pin = "".join(str(secrets.randbelow(10)) for _ in range(PIN_DIGITS))
        _pin_attempts = 0
        _pin_locked = False
        _uploads = bool(uploads)
        # The one place this is cleared. Nothing uploaded to the previous server
        # is still in flight against this one, so a leftover entry would show a
        # transfer that no longer exists and hold the panel open on it.
        _in_flight.clear()
        # Same reasoning one line up: nothing cancelled against the previous
        # server should refuse a send to this one.
        _cancelled.clear()
        _target_dir = target_dir
        _last_activity = _now()
        _received.clear()

    # After the clear above, so nothing is treated as live that is not. This is
    # where a partial abandoned by an unload or a power cut finally goes: the
    # handler that would have deleted it no longer exists.
    sweep_partials(target_dir)

    thread = threading.Thread(target=server.serve_forever, name="deckyemu-fileserver", daemon=True)
    thread.start()
    _thread = thread

    threading.Thread(target=_watch_idle, name="deckyemu-fileserver-idle", daemon=True).start()

    appenv.logger.info(
        "File server listening on %s:%d, saving into %s", ip, server.server_port, target_dir
    )
    return status()


def _watch_idle():
    """Stop the server once nothing has happened for a while."""
    while True:
        time.sleep(15)
        with _state_lock:
            if _server is None:
                return
            idle = _now() - _last_activity
        if idle >= IDLE_TIMEOUT:
            appenv.logger.info("File server idle for %.0fs, stopping", idle)
            stop()
            return


def stop_if_idle():
    """Stop the server unless something is still arriving. Returns the status.

    The decision belongs here rather than in the dialog that asks for it, and
    that is the whole point of the endpoint. The dialog knows what the last poll
    told it, which is up to a few seconds old -- so closing it quickly after
    sending a file read "nothing is uploading" from a snapshot taken before the
    upload began, and stopped the server underneath a transfer that had already
    started. On the sending device it went on showing progress into a socket
    that was going away; on the Deck the row simply never appeared.

    Asked here, the answer is the live one: `_in_flight` is written by the PUT
    handlers under the same lock this reads it with.

    Paused transfers count as arriving, for the reason `_paused_count` gives --
    a sender between two attempts has no request and no entry, and is seconds
    from coming back.
    """
    # First, because it reads the disk and takes the lock itself.
    paused = _paused_count()
    with _state_lock:
        running = _server is not None
        arriving = len(_in_flight)
        leaving = _downloading
        # A settings form mid-answer counts too: the remote can already exist
        # while the page still waits to hear whether it works, and stopping
        # there answers nobody. See `_cloud_busy`.
        settling = _cloud_busy
    if not running:
        return status()
    if arriving or paused or leaving or settling:
        appenv.logger.info(
            "Leaving the file server up: %d arriving, %d paused, %d downloading,"
            " %d settling",
            arriving, paused, leaving, settling,
        )
        return status()
    return stop()


def stop():
    global _server, _thread, _token, _pin, _report, _download
    global _cloud_setup, _on_cloud_setup, _cloud_logins, _on_cloud_login
    global _account_form
    with _state_lock:
        server = _server
        _server = None
        _token = ""
        # Cleared as well, so a stopped server never reports a code that would
        # still be shown on screen next to a dead address.
        _pin = ""
        # And the report goes with the server that was serving it. It holds the
        # tail of a log, so keeping it in memory past the moment somebody asked
        # for it is a copy of that sitting around for no reason.
        _report = ""
        # The staged file is forgotten with it, for the same reason -- but only
        # forgotten. Deleting it belongs to whoever built it, and the address it
        # was offered at has just stopped existing anyway.
        _download = {}
        # And the setup form, with the callback behind it. Leaving the handler
        # installed past its server would mean a later session, started for some
        # other errand, still had something listening for a password.
        _cloud_setup = {}
        _cloud_logins = {}
        _on_cloud_setup = None
        _on_cloud_login = None
        _account_form = None
        # _in_flight is deliberately left alone. Clearing it here while a PUT was
        # still running would drop an entry its own handler is about to remove --
        # the counter version of this bug drove the count to -1, and since start()
        # never reset it the panel could no longer tell that nothing was in
        # flight for the rest of the session. The requests that added entries are
        # the only things entitled to remove them; start() clears the slate.

    if server is not None:
        try:
            server.shutdown()
            server.server_close()
        except OSError as error:
            appenv.logger.warning("File server did not stop cleanly: %s", error)
        appenv.logger.info("File server stopped")

    _thread = None
    return status()


def current_token():
    """The token this session is serving under, so the caller can persist it.

    Deliberately not part of status(): that payload is for display, and this is
    the credential itself. The URL in status() embeds it because the page has to
    be reachable, but nothing else needs it spelled out.
    """
    with _state_lock:
        return _token


#: How many files the inbox listing will report.
#:
#: The list this replaced kept the last 50 uploads in memory and so was bounded
#: by accident. A folder scan is not: somebody staging a ROM library into this
#: folder would otherwise hand the panel a thousand rows to draw, on a device
#: where that is felt. Newest first, so the cap drops the ones least likely to
#: be what anybody is looking for.
INBOX_LISTED = 100


def saving_into():
    """The folder arrivals are landing in: the running server's, or the default.

    `default_dir` is the ROM inbox and was read directly by everything below,
    which was right while every send went there. It stopped being right the day
    a send could be pointed somewhere else: a BIOS goes to the firmware folder
    and a save backup to its own, and both then arrived into a dialog whose
    list, delete and unpack were all still looking at the ROM inbox -- so a file
    vanished from the list the instant it landed, which reads as a failed
    transfer.
    """
    with _state_lock:
        running = _server is not None
        target = _target_dir
    return target if running and target else default_dir(create=False)


def inbox_files(suffix="", directory=""):
    """What is sitting in the transfer folder now, newest first.

    Read off the disk rather than from a list of what this process happened to
    take delivery of, which is what this used to be and why a file sent
    yesterday had nothing pointing at it: the list was cleared by every new
    server session and by every backend reload, while the file stayed where it
    was. A way back to a sent file that forgets overnight is not one.

    The folder rather than a path the caller supplies. A definition names things
    to install and directories to write into, and the delete button acts on
    whatever is named -- so which file that is must not be the frontend's
    decision. It names one of these.
    """
    directory = directory or default_dir(create=False)
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return []

    found = []
    for name in names:
        if suffix and not name.lower().endswith(suffix.lower()):
            continue
        if name.lower().endswith(_IGNORED_SUFFIXES):
            continue
        path = os.path.join(directory, name)
        try:
            info = os.stat(path)
        except OSError:
            continue
        if not os.path.isfile(path):
            continue
        found.append({"name": name, "path": path, "size": info.st_size,
                      "at": int(info.st_mtime)})
    found.sort(key=lambda item: item["at"], reverse=True)
    return found[:INBOX_LISTED]


def inbox_path(name):
    """The full path of `name` in the folder arrivals land in, or "".

    A name that is not already its own basename is refused outright rather than
    reduced to one. `safe_name` would turn `subdir/thing.json` into
    `thing.json`, which cannot escape the folder but *can* resolve to a
    different real file than the one that was asked for -- and acting
    confidently on the wrong file is worse than not finding it. The frontend
    only ever passes names this listed, so anything with a separator in it is a
    bug or a probe, and both are better answered with "not there".
    """
    name = (name or "").strip()
    if not name or name != safe_name(name):
        return ""
    # The folder the server is saving into, so the buttons beside a listed file
    # act on the file that was listed. Pointed at the default this refused every
    # firmware and backup arrival by name, which is the delete button doing
    # nothing on a row that is plainly there.
    path = os.path.join(saving_into(), name)
    if os.path.isfile(path):
        return path
    # And the ROM inbox regardless, for a file listed by an earlier session or
    # reached from a panel rather than from the running dialog.
    fallback = os.path.join(default_dir(create=False), name)
    return fallback if os.path.isfile(fallback) else ""


def received_files():
    """What the transfer dialog lists as waiting, newest first.

    The folder, not a record of this session's uploads. It was the latter, and
    the cost was written down in the frontend long before it was fixed: the
    received list is the only way back to a sent file, and it did not survive a
    reload -- after one the file was on disk with nothing pointing at it, so a
    ROM sent yesterday could not be added, and nothing could delete it either.

    Kept as its own name rather than folded into `inbox_files` because the two
    answer different questions, and they no longer agree: this one follows the
    server, so a firmware or backup send lists what actually arrived, while
    `inbox_files` stays on the ROM inbox for the callers that mean that folder.
    """
    return inbox_files(directory=saving_into())
