"""Moving DeckyEmu from one device to another over the network, live.

The preferred way between two Decks or PCs: nothing is staged, no zip is
made, and the receiving one needs room only for what it keeps. The sending
device serves its files as they are; the receiving one reads them as if
they were a backup (`RemoteBundle`), so the restore and everything about it
-- picking parts and games, merge or replace, filing games kept outside
`~/deckyemu`, keeping replaced saves -- is the one `fullbackup.restore`.

* **Finding each other.** The sender answers a UDP broadcast on
  `DISCOVERY_PORT` with its name and HTTP port. Nothing to type: the
  receiver lists what answered.
* **Pairing.** The sender shows a six-digit code; the receiver sends it once
  to `/pair` and gets a session token back, which every other request
  carries. After `PAIR_ATTEMPTS` wrong codes, none is accepted until sending
  starts again, so six digits cannot be enumerated.
* **What is served.** Only the files a backup of everything would carry,
  listed in `/index` with the manifest a backup would write. `/file` serves
  a name from that list and nothing else, so the server cannot be walked
  into the rest of the disk.

The receiver picks what it takes; the sender offers everything.
"""

import contextlib
import http.client
import io
import json
import os
import secrets
import socket
import struct
import threading
import time
import urllib.parse
import zipfile
import zlib

import appenv

import hardware
import httpshim
import sysenv

#: Where senders listen for a receiver looking for them.
DISCOVERY_PORT = 47631
_HELLO = b"DECKYEMU-LIVE?"
#: Wrong codes accepted before pairing is refused until sending restarts.
PAIR_ATTEMPTS = 5
#: How long a paired receiver must have been quiet before another can pair.
BUSY_SECONDS = 60
#: How long a receiver waits for answers to its broadcast.
LISTEN_SECONDS = 1.5
#: How long listing the sender's files may take.
INDEX_TIMEOUT = 600
#: A read that stalls this long means the other device has gone.
READ_TIMEOUT = 60
_CHUNK = 1024 * 1024

_lock = threading.Lock()
_sending: dict = {}
_peers: dict = {}


# ------------------------------------------------------------------ sending


def _index():
    """(manifest, {name: (absolute path, size, mtime, mode, crc)}) of
    everything a backup would carry, measured now."""
    import fullbackup
    import savedata  # noqa: F401 -- the saves part reads through it

    entries = [entry for files in fullbackup.plan(fullbackup.PARTS).values()
               for entry in files]
    files = {}
    for path, name in entries:
        try:
            info = os.stat(path)
        except OSError:
            continue
        crc = 0
        # Saves are compared byte for byte before one is replaced, so theirs
        # are worked out; for anything else the size and time are enough.
        if name.startswith("saves/"):
            try:
                with open(path, "rb") as handle:
                    for block in iter(lambda: handle.read(_CHUNK), b""):
                        crc = zlib.crc32(block, crc)
            except OSError:
                continue
        files[name] = (path, info.st_size, int(info.st_mtime), info.st_mode & 0o777, crc)
    members = {key: names for key, names in fullbackup._rom_part(None)[1].items()}
    manifest = {
        "format": fullbackup.FORMAT, "created": int(time.time()),
        "deck": socket.gethostname(), "home": sysenv.user_home(),
        "version": appenv.VERSION, "parts": sorted(fullbackup.PARTS),
        "files": len(files), "bytes": sum(item[1] for item in files.values()),
        "games": {key: [name for name in names if name in files]
                  for key, names in members.items()},
        "live": True,
    }
    return manifest, files


class _Handler(httpshim.BASE):
    def log_message(self, fmt, *args):  # noqa: D401 -- quiet: one line a file
        pass

    def _json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _paired(self):
        given = self.headers.get("X-DeckyEmu-Session") or ""
        with _lock:
            expected = _sending.get("session") or ""
            address = _sending.get("address") or ""
        # Plain HTTP, so another device on the network could read the token
        # off the wire. Held to the address that paired, it cannot reuse it.
        if self.client_address[0] != address:
            return False
        return bool(expected) and secrets.compare_digest(given.encode(), expected.encode())

    def do_GET(self):  # noqa: N802 -- the name http.server dispatches to
        path, _, query = self.path.partition("?")
        args = urllib.parse.parse_qs(query)
        if path == "/pair":
            self._pair((args.get("code") or [""])[0], (args.get("name") or [""])[0])
            return
        if not self._paired():
            self._json(403, {"error": "Not paired."})
            return
        if path == "/index":
            # Listed once per pairing: the picker, the questions and the
            # restore each ask, and must all see the same files.
            with _lock:
                listed = _sending.get("listed")
            if not listed:
                listed = _index()
                with _lock:
                    _sending["listed"] = listed
                    _sending["files"] = listed[1]
                    _sending["total"] = listed[0]["bytes"]
            manifest, files = listed
            with _lock:
                _sending["at"] = time.monotonic()
            self._json(200, {"manifest": manifest, "files": [
                [name, size, mtime, mode, crc]
                for name, (_, size, mtime, mode, crc) in sorted(files.items())]})
            return
        if path == "/file":
            self._file((args.get("name") or [""])[0])
            return
        if path == "/done":
            with _lock:
                _sending["finished"] = True
            self._json(200, {"ok": True})
            return
        self._json(404, {"error": "No such thing."})

    def _pair(self, code, name):
        with _lock:
            expected = _sending.get("code") or ""
            locked = _sending.get("attempts", 0) >= PAIR_ATTEMPTS
            right = bool(expected) and not locked and secrets.compare_digest(
                code.strip().encode(), expected.encode())
            # One receiver at a time: a second pairing would take the session
            # from one mid-transfer. Once the first has gone quiet for a while
            # (it was closed, or it crashed), it can be taken over. The device
            # that paired may pair again at once: it backed out and came back.
            busy = (right and _sending.get("session")
                    and _sending.get("address") != self.client_address[0]
                    and time.monotonic() - _sending.get("at", 0) < BUSY_SECONDS)
            busy_with = _sending.get("peer", "") if busy else ""
            if busy:
                right = False
            elif right:
                _sending["session"] = secrets.token_urlsafe(24)
                _sending["at"] = time.monotonic()
                _sending.pop("listed", None)
                _sending["peer"] = name[:64] or self.client_address[0]
                _sending["address"] = self.client_address[0]
                session = _sending["session"]
            elif not locked:
                _sending["attempts"] = _sending.get("attempts", 0) + 1
        if right:
            appenv.logger.info("Live transfer: paired with %s", _sending.get("peer"))
            self._json(200, {"session": session, "name": socket.gethostname(),
                             "device": hardware.word()})
            return
        if busy_with:
            self._json(409, {"error": "busy", "peer": busy_with})
            return
        appenv.logger.warning("Live transfer: wrong code from %s", self.client_address[0])
        self._json(403, {"error": "locked" if locked else "wrong code"})

    def _file(self, name):
        with _lock:
            found = (_sending.get("files") or {}).get(name)
        if not found:
            self._json(404, {"error": "Not offered."})
            return
        path = found[0]
        try:
            handle = open(path, "rb")
            # The size it has now, not when it was listed: a save written in
            # between would otherwise arrive cut short, or the reply would
            # promise bytes the file no longer has.
            size = os.fstat(handle.fileno()).st_size
        except OSError:
            self._json(404, {"error": "Gone."})
            return
        with handle:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(size))
            self.end_headers()
            left = size
            while left > 0:
                block = handle.read(min(_CHUNK, left))
                if not block:
                    break
                self.wfile.write(block)
                left -= len(block)
                with _lock:
                    _sending["sent"] = _sending.get("sent", 0) + len(block)
                    _sending["at"] = _sending["sent_at"] = time.monotonic()


def _answer(sock, port):
    """Answer receivers looking for a sender, until the socket closes."""
    while True:
        try:
            data, address = sock.recvfrom(256)
        except OSError:
            return
        if data.strip() != _HELLO:
            continue
        reply = json.dumps({"name": socket.gethostname(), "device": hardware.word(),
                            "port": port, "version": appenv.VERSION}).encode("utf-8")
        try:
            sock.sendto(reply, address)
        except OSError:
            pass


def start_sending():
    """Offer this device's DeckyEmu to a receiver on the network.

    Returns {ok, code, name} or {ok: False, error}. A sender already running
    keeps its code.
    """
    with _lock:
        if _sending.get("server"):
            return {"ok": True, "code": _sending["code"], "name": socket.gethostname(),
                    "address": _address(_sending["server"].server_port)}
    if not httpshim.available():
        return {"ok": False, "error": httpshim.UNAVAILABLE}
    try:
        server = httpshim.SERVER(("0.0.0.0", 0), _Handler)
    except OSError as error:
        return {"ok": False, "error": "Couldn't start sending: %s" % error}
    beacon = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        beacon.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        beacon.bind(("0.0.0.0", DISCOVERY_PORT))
    except OSError as error:
        server.server_close()
        beacon.close()
        return {"ok": False, "error": "Couldn't be found on the network: %s" % error}
    code = "%06d" % secrets.randbelow(1000000)
    with _lock:
        _sending.clear()
        _sending.update(server=server, beacon=beacon, code=code, attempts=0, sent=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=_answer, args=(beacon, server.server_port), daemon=True).start()
    appenv.logger.info("Live transfer: sending on port %d", server.server_port)
    return {"ok": True, "code": code, "name": socket.gethostname(),
            "address": _address(server.server_port)}


def _address(port):
    """Where a receiver that can't find this one can type: address:port."""
    import fileserver

    here = fileserver.local_ip()
    return "%s:%d" % (here, port) if here else ""


def sending_status():
    """{running, code, peer, sent, total, active, finished} for the sender's dialog."""
    with _lock:
        if not _sending.get("server"):
            return {"running": False}
        return {"running": True, "code": _sending.get("code", ""),
                "peer": _sending.get("peer", ""), "sent": _sending.get("sent", 0),
                "total": _sending.get("total", 0),
                "active": time.monotonic() - _sending.get("sent_at", 0) < 5,
                "finished": bool(_sending.get("finished")),
                "locked": _sending.get("attempts", 0) >= PAIR_ATTEMPTS}


def stop_sending():
    with _lock:
        server, beacon = _sending.get("server"), _sending.get("beacon")
        _sending.clear()
    if beacon:
        beacon.close()
    if server:
        server.shutdown()
        server.server_close()
        appenv.logger.info("Live transfer: stopped sending")


# ---------------------------------------------------------------- receiving


def _broadcasts():
    """Where to ask: every network this machine is on, by each one's own
    broadcast address, and 255.255.255.255.

    The limited broadcast goes out of one interface only, the default
    route's, which on a machine with a VPN up is the tunnel: the Deck on the
    same Wi-Fi would never hear it. Each interface's own address reaches its
    network whatever the default route is. Read from `ip`, which SteamOS and
    every desktop has; the default route's network is the fallback without it.
    """
    import subprocess

    import fileserver

    found = ["255.255.255.255"]
    try:
        listing = subprocess.run(["ip", "-o", "-4", "addr", "show"], capture_output=True,
                                 text=True, timeout=3, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        listing = ""
    for line in listing.splitlines():
        words = line.split()
        if "brd" in words and words.index("brd") + 1 < len(words):
            found.append(words[words.index("brd") + 1])
    here = fileserver.local_ip()
    if here.count(".") == 3:
        found.append(here.rsplit(".", 1)[0] + ".255")
    return list(dict.fromkeys(found))


def discover(seconds=LISTEN_SECONDS):
    """[{name, device, address, port}] of senders on this network."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(0.2)
    found = {}
    try:
        for target in _broadcasts():
            try:
                sock.sendto(_HELLO, (target, DISCOVERY_PORT))
            except OSError:
                pass
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                data, (address, _) = sock.recvfrom(1024)
            except (TimeoutError, socket.timeout):
                continue
            except OSError:
                break
            try:
                answer = json.loads(data.decode("utf-8"))
                port = int(answer.get("port"))
            except (ValueError, TypeError, AttributeError):
                continue
            found[(address, port)] = {"name": str(answer.get("name") or address)[:64],
                                      "device": str(answer.get("device") or ""),
                                      "address": address, "port": port}
    finally:
        sock.close()
    return sorted(found.values(), key=lambda one: one["name"].lower())


def _get(address, port, path, session="", timeout=READ_TIMEOUT):
    connection = http.client.HTTPConnection(address, port, timeout=timeout)
    connection.request("GET", path, headers={"X-DeckyEmu-Session": session})
    return connection, connection.getresponse()


def pair(address, port, code):
    """Pair with a sender. {ok, path, name} where `path` stands for it in a
    restore ("live:<id>"), or {ok: False, error}."""
    query = urllib.parse.urlencode({"code": str(code).strip(), "name": socket.gethostname()})
    try:
        connection, response = _get(address, int(port), "/pair?" + query, timeout=10)
        with contextlib.closing(connection):
            body = json.loads(response.read().decode("utf-8") or "{}")
    except (OSError, ValueError) as error:
        return {"ok": False, "error": "Couldn't reach it: %s" % error}
    if response.status != 200:
        if body.get("error") == "busy":
            return {"ok": False, "error": "It's already sending to %s. Wait until that's "
                    "done." % (body.get("peer") or "another device")}
        if body.get("error") == "locked":
            return {"ok": False, "error": "Too many wrong codes. Start sending again on "
                    "the other device to get a new one."}
        return {"ok": False, "error": "That code isn't the one it shows."}
    peer = secrets.token_hex(8)
    with _lock:
        _peers[peer] = {"address": address, "port": int(port), "session": body["session"],
                        "name": body.get("name") or address}
    return {"ok": True, "path": "live:" + peer, "name": body.get("name") or address}


def known(path):
    with _lock:
        return path.startswith("live:") and path[5:] in _peers


def finished(path):
    """Tell the sender the receiver is done, so its dialog can say so."""
    with _lock:
        peer = _peers.get(path[5:]) if path.startswith("live:") else None
    if not peer:
        return
    try:
        connection, response = _get(peer["address"], peer["port"], "/done",
                                    peer["session"], timeout=5)
        with contextlib.closing(connection):
            response.read()
    except OSError:
        pass


class _Stream(io.RawIOBase):
    """One file off the sender, read as it arrives.

    A connection that ends mid-file raises `http.client.IncompleteRead`,
    which is not an OSError: the restore, which counts an OSError as one file
    that failed and goes on, ended there instead. Raised as an OSError, and
    the bundle told the device has gone so the rest fail at once.
    """

    def __init__(self, connection, response, bundle):
        super().__init__()
        self.connection, self.response, self.bundle = connection, response, bundle

    def readable(self):
        return True

    def read(self, size=-1):
        try:
            data = self.response.read(None if size is None or size < 0 else size)
        except (http.client.HTTPException, OSError) as error:
            self.bundle.lost = True
            raise OSError("The other device stopped sending: %s" % error) from error
        # A read with a size returns b"" at a closed connection, short of
        # Content-Length or not; only the length left tells the two apart.
        if not data and size and self.response.length:
            self.bundle.lost = True
            raise OSError("The other device stopped sending mid-file.")
        return data

    def close(self):
        try:
            self.connection.close()
        finally:
            super().close()


def _zip_date(mtime):
    """A zip's date for `mtime`, kept inside the 1980 to 2107 a zip can hold.
    The real time travels in the UT field, which is what a restore uses."""
    date = time.localtime(mtime)[:6]
    if date[0] < 1980:
        return (1980, 1, 1, 0, 0, 0)
    if date[0] > 2107:
        return (2107, 12, 31, 23, 59, 58)
    return date


class RemoteBundle:
    """A sender's files, read the way `fullbackup.restore` reads a zip:
    `infolist`, `read` and `open`, and as a context manager."""

    def __init__(self, path):
        with _lock:
            peer = _peers.get(path[5:]) if path.startswith("live:") else None
        if not peer:
            raise OSError("The other device isn't paired any more. Connect again.")
        self.peer = peer
        # Long: the sender reads every save to list it, which on a large
        # library takes minutes rather than seconds.
        connection, response = _get(peer["address"], peer["port"], "/index", peer["session"],
                                    timeout=INDEX_TIMEOUT)
        with contextlib.closing(connection):
            if response.status != 200:
                raise OSError("The other device stopped sending.")
            index = json.loads(response.read().decode("utf-8"))
        self.manifest = index["manifest"]
        self.infos = []
        for name, size, mtime, mode, crc in index["files"]:
            info = zipfile.ZipInfo(name, _zip_date(mtime))
            info.file_size = int(size)
            info.CRC = int(crc)
            info.external_attr = (int(mode) & 0o777) << 16
            # The time as a zip's UT field, which `fullbackup._mtime` reads
            # first, so a save keeps its own to the second.
            info.extra = struct.pack("<HHBl", 0x5455, 5, 1,
                                     max(-2**31, min(2**31 - 1, int(mtime))))
            self.infos.append(info)
        self._names = {info.filename for info in self.infos}
        self.lost = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        pass

    def infolist(self):
        return list(self.infos)

    def namelist(self):
        return [info.filename for info in self.infos]

    def open(self, info, mode="r"):
        import fullbackup

        name = info if isinstance(info, str) else info.filename
        if name == fullbackup.MANIFEST:
            return io.BytesIO(json.dumps(self.manifest).encode("utf-8"))
        # One file failing to arrive means the device went: the rest would
        # fail one by one, each after a timeout.
        if name not in self._names:
            raise KeyError(name)  # as a zip says it
        if self.lost:
            raise OSError("The other device stopped answering.")
        try:
            connection, response = _get(self.peer["address"], self.peer["port"],
                                        "/file?" + urllib.parse.urlencode({"name": name}),
                                        self.peer["session"])
        except (OSError, http.client.HTTPException) as error:
            self.lost = True
            raise OSError("The other device stopped answering: %s" % error) from error
        # Listed but not sent: changed or deleted since the list (404), so
        # one file fails, or the session was taken over (403), so all do.
        if response.status != 200:
            connection.close()
            if response.status == 403:
                self.lost = True
            raise OSError("The other device didn't send %s (%d)." % (name, response.status))
        return _Stream(connection, response, self)

    def read(self, name):
        with self.open(name) as handle:
            return handle.read()
