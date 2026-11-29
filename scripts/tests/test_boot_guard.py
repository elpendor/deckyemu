"""The injector stands aside from a Steam whose UI keeps closing as it boots,
and a version is judged by whether its own tab broke, not Steam's.

    python scripts/tests/test_boot_guard.py

A preload that breaks Steam's UI breaks it on every boot: Steam makes a new
page, we attach again, and it closes again. After GUARD_AFTER early losses in
a row the injector stops attaching until Steam or DeckyEmu changes, or Restart
is pressed. And a version whose tab never shows is rolled back only when an
older one showed it on the same Steam build.
"""

import os
import sys
import tempfile
import time
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402

import appenv  # noqa: E402
import cdp  # noqa: E402
import injector  # noqa: E402

_dir = tempfile.mkdtemp()
injector.RUN_DIR = os.path.join(_dir, "run")
injector.STEAMUI_LIBRARY = os.path.join(_dir, "library.js")
injector.RETRY_SECONDS = 0.05
with open(injector.STEAMUI_LIBRARY, "w") as handle:
    handle.write("steam ui, first build")

_listed = []
_tended = []


def _run(tend, pages, seconds=0.6):
    """Steam lists each of `pages` in turn, a new one after every attach."""
    real = cdp.targets
    queue = list(pages)
    _listed[:] = [{"type": "page", "title": "SharedJSContext", "id": queue.pop(0)}]
    cdp.targets = lambda timeout=0.5: list(_listed)
    running = injector.Injector(".", lambda *_: None)

    def tended(target):
        tend(running, target)
        if queue:
            _listed[:] = [{"type": "page", "title": "SharedJSContext", "id": queue.pop(0)}]

    running._tend = tended
    running.start()
    try:
        time.sleep(seconds)
    finally:
        running.stop()
        cdp.targets = real
        time.sleep(0.05)
    return running


def _closes_early(running, target):
    """Attaches, and the page goes away before our tab shows."""
    _tended.append(target["id"])
    running.state["attached_at"] = time.time()


def _renders(running, target):
    _tended.append(target["id"])
    running.state["attached_at"] = time.time()
    running._note_rendered()


def _losses():
    return injector._read_run(injector.BOOT_LOSSES).get("losses", 0)


section("pages that close early, one after another, are counted")

injector.clear_boot_losses()
_tended.clear()
running = _run(_closes_early, ["A", "B", "C"])
check("each new page counts the one before", _losses(), 2)
check("not yet standing aside", injector.standing_aside(), False)

section("the third in a row and it stands aside")

injector.clear_boot_losses()
_tended.clear()
running = _run(_closes_early, ["A", "B", "C", "D", "E"])
check("three early losses", _losses() >= injector.GUARD_AFTER, True)
check("standing aside", injector.standing_aside(), True)
check("it stopped attaching after the third", _tended, ["A", "B", "C"])
check("and says so", running.state["steam"], "standing aside")

section("a Steam update, a DeckyEmu update or Restart tries again")

with open(injector.STEAMUI_LIBRARY, "a") as handle:
    handle.write(", now updated")
check("a new Steam UI build", injector.standing_aside(), False)

injector._write_run(injector.BOOT_LOSSES, dict(injector._this_boot(), losses=3))
real_version = appenv.VERSION
appenv.VERSION = "next"
check("a new DeckyEmu version", injector.standing_aside(), False)
appenv.VERSION = real_version
check("the same ones again", injector.standing_aside(), True)
injector.clear_boot_losses()
check("Restart", injector.standing_aside(), False)

section("a boot whose tab shows resets the count")

injector._write_run(injector.BOOT_LOSSES, dict(injector._this_boot(), losses=2))
_tended.clear()
_run(_renders, ["A"], seconds=0.2)
check("no losses left", _losses(), 0)
check("and the build it showed on is kept", injector.last_rendered(), injector._this_boot())

section("our connection dropping while the page stays is not a loss")

injector.clear_boot_losses()
_tended.clear()
_run(_closes_early, ["A", "A", "A"], seconds=0.4)
check("the same page attached again counts nothing", _losses(), 0)

section("a missing tab: this version's fault, or Steam's?")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import service  # noqa: E402

marked = []


def _judge(shown):
    injector._write_run(injector.RENDERED_ON, shown) if shown else injector._write_run(injector.RENDERED_ON, {})
    fake = types.SimpleNamespace(healthy=False, mark_healthy=lambda: marked.append(True))
    marked.clear()
    service.Service.tab_missing(fake)
    return bool(marked)


build = injector.steam_ui_build()
check("an older version showed it on this Steam: not confirmed",
      _judge({"build": build, "version": "older"}), False)
check("it showed on an earlier Steam only: Steam changed, confirmed",
      _judge({"build": "earlier", "version": "older"}), True)
check("no version has shown it yet: confirmed", _judge({}), True)
check("this version showed it here before: confirmed",
      _judge({"build": build, "version": appenv.VERSION}), True)

summary()
