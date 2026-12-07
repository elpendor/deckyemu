#!/usr/bin/env python3
"""Moving DeckyEmu from one device to another, live: pairing, what is
served, and a restore read straight off the sender.

    python scripts/tests/test_livetransfer.py

Both devices are this process: the sender's files are listed while its home
is the current one, and the receiver restores after the home is switched.
The sender serves from the absolute paths it listed, as a real one would.
"""

import http.client
import json
import os
import socket
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import TMP, check, section, summary  # noqa: E402

import appenv  # noqa: E402
import fullbackup  # noqa: E402
import livetransfer  # noqa: E402
import savedata  # noqa: E402

_sender = os.path.join(TMP, "live-sender")
_receiver = os.path.join(TMP, "live-receiver")
_real = (os.environ.get("DECKYEMU_USER_HOME"), appenv.SETTINGS_DIR, appenv.DATA_DIR,
         savedata._all_sources)


def _drop(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def _become(home):
    os.environ["DECKYEMU_USER_HOME"] = home
    appenv.SETTINGS_DIR = os.path.join(home, ".settings")
    appenv.DATA_DIR = os.path.join(home, ".data")
    os.makedirs(appenv.SETTINGS_DIR, exist_ok=True)


savedata._all_sources = lambda empty=False, anywhere=False: [{
    "id": "plain", "name": "Plain", "whole": False,
    "roots": [("saves", os.path.join(os.environ["DECKYEMU_USER_HOME"], "plain-saves"))]}]

try:
    _become(_sender)
    _rom = _drop(os.path.join(_sender, "deckyemu", "roms", "nes", "Sent.nes"), "nes rom")
    _drop(os.path.join(_sender, "deckyemu", "roms", "snes", "Kept.sfc"), "snes rom")
    _drop(os.path.join(_sender, "plain-saves", "slot.sav"), "save")
    # Dated 1970, as a file unpacked without its times is: a zip can't hold
    # that date, and listing it must not fail the whole transfer.
    os.utime(_drop(os.path.join(_sender, "plain-saves", "old.sav"), "old save"), (0, 0))
    _drop(os.path.join(appenv.SETTINGS_DIR, "library.json"), json.dumps({
        # Started in the emulator whose saves are below: a game brings its
        # emulator's saves.
        "3300000001": {"title": "Sent", "platform": "NES", "rom_path": _rom,
                       "core_id": "emu:plain"},
        "3300000002": {"title": "Kept", "platform": "SNES",
                       "rom_path": os.path.join(_sender, "deckyemu", "roms", "snes",
                                                "Kept.sfc")}}))
    _drop(os.path.join(appenv.SETTINGS_DIR, "settings.json"), "{}")

    section("sending")
    _started = livetransfer.start_sending()
    check("starts, with a six-digit code", (_started["ok"], len(_started["code"])), (True, 6))
    _port = livetransfer._sending["server"].server_port
    check("and says it again while running", livetransfer.start_sending()["code"],
          _started["code"])

    section("finding it")
    # On the same machine a broadcast may not come back to its own sender, so
    # the answer is asked for directly; what it says is what matters.
    _probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    _probe.settimeout(3)
    _probe.sendto(b"DECKYEMU-LIVE?", ("127.0.0.1", livetransfer.DISCOVERY_PORT))
    _answer = json.loads(_probe.recvfrom(1024)[0])
    _probe.close()
    check("it answers a receiver looking for it, with its port",
          (_answer["port"], bool(_answer["name"])), (_port, True))

    section("asking every network this machine is on")
    _asked = livetransfer._broadcasts()
    check("the limited broadcast, and each network's own",
          (_asked[0], len(_asked) >= 1, all(a.count(".") == 3 for a in _asked)),
          ("255.255.255.255", True, True))
    check("and the sender says where to type, for when it can't be found",
          livetransfer.start_sending()["address"].endswith(":%d" % _port), True)

    section("pairing")
    check("a wrong code is refused", livetransfer.pair("127.0.0.1", _port, "000000")["ok"]
          if _started["code"] != "000000" else False, False)
    _bad = urllib.request.Request("http://127.0.0.1:%d/index" % _port)
    try:
        urllib.request.urlopen(_bad, timeout=5)
        _status = 200
    except urllib.error.HTTPError as error:
        _status = error.code
    check("and nothing is served without pairing", _status, 403)
    _paired = livetransfer.pair("127.0.0.1", _port, _started["code"])
    check("the right code pairs", (_paired["ok"], _paired["path"].startswith("live:")),
          (True, True))
    _path = _paired["path"]
    check("and the restore knows it", livetransfer.known(_path), True)

    section("a token read off the network")
    _session = livetransfer._peers[_path[len("live:"):]]["session"]
    _thief = http.client.HTTPConnection("127.0.0.1", _port, timeout=5,
                                        source_address=("127.0.0.2", 0))
    _thief.request("GET", "/index", headers={"X-DeckyEmu-Session": _session})
    check("is refused from any device but the one that paired",
          _thief.getresponse().status, 403)
    _thief.close()

    section("what it offers, read like a backup")
    _seen = fullbackup.contents(_path)
    check("its games, by their files", sorted(game["title"] for game in _seen["games"]),
          ["Kept", "Sent"])
    with fullbackup.open_backup(_path) as _bundle:
        check("a file arrives as it is", _bundle.read("roms/nes/Sent.nes"), b"nes rom")
        try:
            _bundle.read("../../etc/passwd")
            _refused = False
        except KeyError:
            _refused = True
        check("a name it did not list is refused", _refused, True)

    section("one receiver at a time")
    _other = http.client.HTTPConnection("127.0.0.1", _port, timeout=5,
                                        source_address=("127.0.0.2", 0))
    _other.request("GET", "/pair?code=%s&name=other" % _started["code"])
    _answer = _other.getresponse()
    check("a second device with the right code is turned away while the first is busy",
          (_answer.status, json.loads(_answer.read())["error"]), (409, "busy"))
    _other.close()
    _again = livetransfer.pair("127.0.0.1", _port, _started["code"])
    check("the device that paired can pair again at once, having backed out",
          _again["ok"], True)
    _path = _again["path"]

    section("a file that changed since it was listed")
    _grown = os.path.join(_sender, "plain-saves", "slot.sav")
    with fullbackup.open_backup(_path) as _bundle:
        with open(_grown, "w", encoding="utf-8") as _handle:
            _handle.write("save, played on")
        check("arrives as it is now, whole", _bundle.read("saves/plain/saves/slot.sav"),
              b"save, played on")
    with open(_grown, "w", encoding="utf-8") as _handle:
        _handle.write("save")

    section("a file deleted since it was listed")
    with fullbackup.open_backup(_path) as _bundle:
        os.rename(_grown, _grown + ".away")
        try:
            _bundle.read("saves/plain/saves/slot.sav")
            _raised = ""
        except OSError:
            _raised = "OSError"
        except KeyError:
            _raised = "KeyError"
        os.rename(_grown + ".away", _grown)
        check("is an OSError, which the restore counts as one failed file", _raised,
              "OSError")
        check("and the rest still come", _bundle.read("roms/nes/Sent.nes"), b"nes rom")

    section("a connection that drops mid-file")
    import http.client  # noqa: E402

    class _Dropped:
        def read(self, size=None):
            raise http.client.IncompleteRead(b"half", 10)

    class _Closed:
        def close(self):
            pass

    class _Bundle:
        lost = False

    _gone = _Bundle()
    try:
        livetransfer._Stream(_Closed(), _Dropped(), _gone).read(65536)
        _raised = ""
    except OSError as error:
        _raised = type(error).__name__
    check("is an OSError, which the restore counts and goes past", _raised, "OSError")
    check("and marks the device gone, so the rest fail at once", _gone.lost, True)
    check("and the restore says so", fullbackup._failed_note(3, True).startswith(
        "The other device stopped sending, so 3 files didn't arrive"), True)

    class _Short:
        """A response whose connection closed with bytes still owed."""
        length = 10

        def read(self, size=None):
            return b""

    _short = _Bundle()
    try:
        livetransfer._Stream(_Closed(), _Short(), _short).read(65536)
        _raised = ""
    except OSError as error:
        _raised = type(error).__name__
    check("a file cut short with no error is still a failure", (_raised, _short.lost),
          ("OSError", True))

    class _Ended(_Short):
        length = 0

    check("a file read to its end is not", livetransfer._Stream(
        _Closed(), _Ended(), _Bundle()).read(65536), b"")

    section("restoring from it, picking one game")
    _become(_receiver)
    _back = fullbackup.restore(_path, games=["3300000001"])
    check("restored", (_back["ok"], _back["failed"]), (True, 0))
    check("the game picked came over, the other did not",
          (os.path.isfile(os.path.join(_receiver, "deckyemu", "roms", "nes", "Sent.nes")),
           os.path.exists(os.path.join(_receiver, "deckyemu", "roms", "snes", "Kept.sfc"))),
          (True, False))
    _listed = json.load(open(os.path.join(appenv.SETTINGS_DIR, "library.json")))
    check("the list has it, at this home", _listed["3300000001"]["rom_path"],
          os.path.join(_receiver, "deckyemu", "roms", "nes", "Sent.nes"))
    check("and the saves came with it",
          open(os.path.join(_receiver, "plain-saves", "slot.sav")).read(), "save")
    check("one dated before 1980 too, keeping its time",
          os.path.getmtime(os.path.join(_receiver, "plain-saves", "old.sav")), 0)
    check("the sender saw it all go", livetransfer.sending_status()["sent"] > 0, True)

    section("stopping")
    livetransfer.stop_sending()
    check("ends it", livetransfer.sending_status()["running"], False)
    try:
        fullbackup.contents(_path)["ok"]
        _after = fullbackup.contents(_path)["ok"]
    except OSError:
        _after = False
    check("and the receiver can no longer read from it", _after, False)
finally:
    livetransfer.stop_sending()
    if _real[0] is None:
        os.environ.pop("DECKYEMU_USER_HOME", None)
    else:
        os.environ["DECKYEMU_USER_HOME"] = _real[0]
    appenv.SETTINGS_DIR, appenv.DATA_DIR, savedata._all_sources = _real[1], _real[2], _real[3]

if __name__ == "__main__":
    summary()
