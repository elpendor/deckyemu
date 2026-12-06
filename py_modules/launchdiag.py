"""Why a game closed as soon as it started, said in words a player can act on.

The launcher records how its emulator ended (`launch_gate.ENDED_NOTE`); this
decides whether that was a failure, and reads the launch log for a cause it
recognises. What it does not recognise it still reports: the exit code and the
end of the log, which is what somebody helping will ask for first.

Found on a Fedora desktop after a system update (Dec 2026): RetroArch drew
without the graphics card and died, and the game went back to the library
with nothing on screen to say why.

What counts as failing, and why each rule is there:

- A quit the player asked for never does: Steam's Exit game leaves a note
  (`launch_gate.mark_quit`), and Steam's signals (`_QUIT_STATUSES`) count too.
- Within `START_SECONDS`, an error code does. A clean exit does only when the
  log names a cause, as a player can quit from an emulator's own menu at once.
- After that, nothing does. Some emulators exit with an error code on an
  ordinary quit, and some crash on the way out of their own Quit menu (Ship
  of Harkinian died with a bus error just after saving, Dec 2026). A quit
  from inside the game leaves no note, so a crash then cannot be told from
  one mid-game, and a dialog after a session the player ended was too much.
  The launch log still has it.
"""

import re

import gldriver
import launch_gate
import launchers

#: Up to here an ending is "right after starting".
START_SECONDS = 30

#: Statuses a shell gives a program stopped by a signal somebody sent on
#: purpose -- Steam's own "Exit game", a hang-up, Ctrl-C -- which are quitting,
#: not failing.
_QUIT_STATUSES = (128 + 1, 128 + 2, 128 + 9, 128 + 15)

#: How much of the log to show, and how much to search for a cause.
SHOWN_LINES = 25
SEARCHED = 64 * 1024

#: Lines the in-game page's own questions put in the log, which say nothing
#: about the failure and would push the useful lines out of the tail.
_NOISE = ("GET_STATUS",)

#: The software renderer, which a game falls back to when it cannot reach
#: the graphics card.
_SOFTWARE_GL = re.compile(r"llvmpipe|softpipe|Software Rasterizer", re.I)

#: (pattern, what went wrong, what to do). First match wins, so the most
#: specific come first. Plain text: this goes into a Steam dialog.
_CAUSES = (
    (re.compile(r"Failed to (open|load) libretro core|"
                r"Dynamic library .* not found|Failed to load core", re.I),
     "RetroArch couldn't load the core this game uses.",
     "Reinstall the core from the Emulators tab, then try again."),
    (re.compile(r"\b(bios|firmware|keys)\b[^\n]*\b(not found|missing|required|"
                r"could not be found|is needed)\b", re.I),
     "The emulator couldn't find the BIOS, firmware or keys it needs.",
     "Add them from the Emulators tab, then try again."),
    (re.compile(r"Failed to load content|Could not read content|"
                r"Failed to open (rom|game|disc|image)", re.I),
     "The emulator couldn't open the game file.",
     "The file may be damaged or for a different system. Try adding it again."),
    (re.compile(r"Segmentation fault|SIGSEGV|core dumped|Aborted", re.I),
     "The emulator crashed.",
     "Try again. If it keeps crashing, use Send a report."),
)


def _tail(text):
    lines = [line for line in text.splitlines()
             if line.strip() and not any(noise in line for noise in _NOISE)]
    return "\n".join(lines[-SHOWN_LINES:])


def recognised(text, sys_root="/sys"):
    """(what went wrong, what to do, action) for a cause this log names.

    `action` is "driver" when an update of flatpak's NVIDIA driver copy is
    the fix, else "". None when the log names nothing this knows.
    """
    if _SOFTWARE_GL.search(text) and gldriver.version(sys_root):
        lagging = gldriver.out_of_step(sys_root)
        if lagging:
            return ("Your NVIDIA driver was updated to %s, but flatpak "
                    "programs still use the old copy, so the game started "
                    "without your graphics card." % lagging,
                    "Update driver fetches the matching copy and starts the game again.",
                    "driver")
        return ("The game started without your graphics card, though "
                "flatpak's copy of the NVIDIA driver is up to date.",
                "Check that the NVIDIA driver loads, then try again. If it "
                "keeps happening, use Send a report.", "")
    for pattern, what, fix in _CAUSES:
        if pattern.search(text):
            return what, fix, ""
    return None


def _unrecognised(status, has_log):
    if status == 0:
        what = "The emulator closed by itself."
    elif status > 128:
        what = "The emulator was stopped by signal %d." % (status - 128)
    else:
        what = "The emulator closed with error code %d." % status
    fix = ("Its last messages are below." if has_log else
           "It left no log. If it happens again, use Send a report.")
    return what, fix, ""


def judge(status, seconds, text, quit=False, sys_root="/sys"):
    """The failure as {kind, cause, fix, action}, or None if it was not one.

    `kind` is "start": only an ending within `START_SECONDS` is one.
    The rules are in the module's docstring.
    """
    if quit or status in _QUIT_STATUSES:
        return None
    found = recognised(text, sys_root)
    if seconds >= START_SECONDS:
        return None
    if status == 0 and found is None:
        return None
    kind = "start"
    what, fix, action = found or _unrecognised(status, bool(_tail(text)))
    return {"kind": kind, "cause": what, "fix": fix, "action": action}


def diagnose(app_id, launcher, sys_root="/sys"):
    """How this game's last run ended, and if it failed, why.

    {"ended": False} when the launcher has left no note yet; otherwise
    "failed", and for a failure the sentences, the end of the log, where
    the whole log is, and for the driver action the version to fetch. The
    notes are consumed.
    """
    ended = launch_gate.take_ended(app_id)
    if ended is None:
        return {"ended": False}
    status, seconds = ended
    quit = launch_gate.take_quit(app_id, seconds)
    text = launchers.read_launch_log(launcher, limit=SEARCHED) if launcher else ""
    verdict = judge(status, seconds, text, quit, sys_root)
    if verdict is None:
        return {"ended": True, "failed": False}
    return dict(
        verdict,
        ended=True,
        failed=True,
        status=status,
        seconds=seconds,
        log=_tail(text),
        log_path=launchers.launch_log_path(launcher) if launcher else "",
        driver=gldriver.version(sys_root) if verdict["action"] == "driver" else "",
    )
