"""Why a game closed as soon as it started, said in words a player can act on.

The launcher records how its emulator ended (`launch_gate.ENDED_NOTE`); this
decides whether that was a failure, and reads the launch log for a cause it
recognises. What it does not recognise it still reports: the exit code and the
end of the log, which is what somebody helping will ask for first.

Found on a Fedora desktop after a system update (Dec 2026): RetroArch drew
without the graphics card and died, and the game went back to the library
with nothing on screen to say why.
"""

import os
import re

import launch_gate
import launchers

#: A run this short that ended cleanly was not played: nobody quits that fast.
SHORT_SECONDS = 5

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


def _nvidia(sys_root="/sys"):
    return os.path.exists(os.path.join(sys_root, "module", "nvidia", "version"))


#: (pattern, heading's cause, what to do). First match wins, so the most
#: specific come first. Plain text: this goes into a Steam dialog.
_CAUSES = (
    (re.compile(r"Failed to (open|load) libretro core|"
                r"Dynamic library .* not found|Failed to load core", re.I),
     "RetroArch could not load the core this game uses.",
     "Reinstall the core from the Emulators tab, then try again."),
    (re.compile(r"\b(bios|firmware|keys)\b[^\n]*\b(not found|missing|required|"
                r"could not be found|is needed)\b", re.I),
     "The emulator needs BIOS or firmware files it could not find.",
     "Add them from the Emulators tab, then try again."),
    (re.compile(r"Failed to load content|Could not read content|"
                r"Failed to open (rom|game|disc|image)", re.I),
     "The emulator could not open the game file.",
     "It may be damaged or for another system. Try adding it again."),
    (re.compile(r"Segmentation fault|SIGSEGV|core dumped|Aborted", re.I),
     "The emulator crashed.",
     "Try again. If it keeps happening, send a report from the "
     "Diagnostics section of DeckyEmu's panel."),
)


def failed(status, seconds):
    """Whether an emulator that ended this way failed rather than was quit."""
    if status in _QUIT_STATUSES:
        return False
    return status != 0 or seconds < SHORT_SECONDS


def _tail(text):
    lines = [line for line in text.splitlines()
             if line.strip() and not any(noise in line for noise in _NOISE)]
    return "\n".join(lines[-SHOWN_LINES:])


def cause(text, status, sys_root="/sys"):
    """(what went wrong, what to do) for this log, in plain sentences."""
    if _SOFTWARE_GL.search(text) and _nvidia(sys_root):
        return ("It started without your NVIDIA graphics card. That happens "
                "when the system's driver was updated and the copy flatpak "
                "programs use was not.",
                "Run flatpak update in a terminal, then try again.")
    for pattern, what, fix in _CAUSES:
        if pattern.search(text):
            return what, fix
    if status == 0:
        return ("The emulator closed by itself right after starting.",
                "The end of its log is below.")
    if status > 128:
        return ("The emulator was stopped by signal %d." % (status - 128),
                "The end of its log is below.")
    return ("The emulator closed with error code %d." % status,
            "The end of its log is below.")


def diagnose(app_id, launcher, sys_root="/sys"):
    """How this game's last run ended, and if it failed, why.

    {"ended": False} when the launcher has left no note yet; otherwise
    "failed", and for a failure the sentences, the end of the log and where
    the whole log is. The note is consumed.
    """
    ended = launch_gate.take_ended(app_id)
    if ended is None:
        return {"ended": False}
    status, seconds = ended
    if not failed(status, seconds):
        return {"ended": True, "failed": False}
    text = launchers.read_launch_log(launcher, limit=SEARCHED) if launcher else ""
    what, fix = cause(text, status, sys_root)
    return {
        "ended": True,
        "failed": True,
        "status": status,
        "seconds": seconds,
        "cause": what,
        "fix": fix,
        "log": _tail(text),
        "log_path": launchers.launch_log_path(launcher) if launcher else "",
    }
