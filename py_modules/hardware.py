"""Which machine this is: a Steam Deck, or a Linux desktop running Big Picture.

Both are supported. What differs is hardware only a Deck has -- the IMU the
motion server reads (`has_deck_sensors`) -- and the label a diagnostic report
leads with, since a report from a desktop is read differently.

Read from DMI rather than from /etc/os-release, and the difference matters in
both directions. A Deck running Bazzite or ChimeraOS reports Fedora in
os-release and is still a Deck; a desktop running HoloISO reports SteamOS and is
not one. The firmware tables are what the hardware says about itself.

    $ cat /sys/class/dmi/id/sys_vendor    -> Valve
    $ cat /sys/class/dmi/id/product_name  -> Galileo

Both are world-readable (-r--r--r--), so this needs no privileges. Measured on
an OLED Deck; `Jupiter` for the LCD is taken from Valve's published board names
and is *not* verified here, which is the reason the vendor is what decides and
the board name only labels the answer.

Until Dec 2026 a machine that was not a Deck was refused outright, behind an
override. Desktop support replaced that: nothing here gates on the answer now.
"""

import os
import re
import subprocess

import appenv

DMI_DIR = "/sys/class/dmi/id"

#: The vendor string that means "Valve made this". Lowercased on both sides
#: before comparing -- nothing promises the case of a DMI field.
DECK_VENDOR = "valve"

#: Board names that name a Deck, and what to call each one.
#:
#: Only used for the label. An unrecognised Valve board is still treated as
#: a Deck, deliberately: a whitelist written today would lock out a Deck
#: revision released tomorrow, and being wrong in that direction costs a Deck
#: its gyro.
DECK_BOARDS = {
    "jupiter": "Steam Deck (LCD)",
    "galileo": "Steam Deck (OLED)",
}


def _dmi(name):
    """One DMI field, or "" if it cannot be read.

    Absent is normal rather than exceptional -- a VM or an ARM box may have no
    DMI at all -- so this never raises and the caller reads "" as "the hardware
    did not say".
    """
    try:
        with open(os.path.join(DMI_DIR, name), "r", encoding="utf-8", errors="replace") as handle:
            return handle.read().strip()
    except OSError:
        return ""


def detect():
    """What this machine is, as the UI and the diagnostic report need it.

    `deck` is the only field anything should branch on, and only for hardware
    the Deck has and a desktop lacks. `why` tells a report "a desktop" from "a
    machine that would not say what it is".
    """
    vendor = _dmi("sys_vendor")
    product = _dmi("product_name")
    board = product.strip().lower()

    if vendor.strip().lower() == DECK_VENDOR:
        return {
            "deck": True,
            "vendor": vendor,
            "product": product,
            "model": DECK_BOARDS.get(board, "Valve hardware (unrecognised board)"),
            "why": "deck" if board in DECK_BOARDS else "valve-unknown",
        }

    return {
        "deck": False,
        "vendor": vendor,
        "product": product,
        "model": (" ".join(part for part in (vendor, product) if part)) or "unknown",
        # A machine with no DMI at all (a VM, say) is told apart from one that
        # names its maker, so a report does not call it a desktop on a guess.
        "why": "desktop" if vendor else "unknown",
    }


_WORD: list = []


def word():
    """What the user calls this machine, in DeckyEmu's text: "Deck" or "PC".

    "this Deck" in a message on a desktop reads as a bug. Worked out once: the
    hardware does not change while the service runs.
    """
    if not _WORD:
        _WORD.append("Deck" if detect()["deck"] else "PC")
    return _WORD[0]



def say(text):
    """`text` with "Deck" as a word replaced by `word()`: "this Deck" becomes
    "this PC" on a desktop. "Steam Deck", the product, is kept. Only for fixed
    text, never for a file's name.
    """
    return re.sub(r"(?<!Steam )\bDeck\b", word(), text)


DECK_SCREEN = (1280, 800)

_MODE_RE = re.compile(r"^\s+(\d+)x(\d+)\S*\s.*\*")


def screen_size(output=""):
    """(width, height) of the screen games are drawn on.

    A Deck's panel, known without asking. Elsewhere `output`'s current mode
    (the screen picked for Game Mode) if it is connected, else the primary's,
    else the first connected output's, read through XWayland as
    `steam-game-mode.sh` reads it, since that is the size it gives gamescope.
    The Deck's size when there is no answer, which is what it always was.
    """
    if detect()["deck"]:
        return DECK_SCREEN
    try:
        out = subprocess.run(["xrandr", "--current"], capture_output=True,
                             text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return DECK_SCREEN
    first = primary = picked = None
    connected = is_primary = is_picked = False
    for line in out.splitlines():
        if not line.startswith(" "):
            connected = " connected" in line
            is_primary = " primary " in line
            is_picked = bool(output) and line.split(" ", 1)[0] == output
            continue
        match = _MODE_RE.match(line)
        if connected and match:
            size = (int(match.group(1)), int(match.group(2)))
            first = first or size
            if is_primary:
                primary = primary or size
            if is_picked:
                picked = picked or size
    return picked or primary or first or DECK_SCREEN


def describe():
    """One line for the diagnostic report."""
    found = detect()
    return "%s (%s)" % (found["model"], "deck" if found["deck"] else found["why"])


def log_once():
    """Say what this is at startup, so a report explains itself without asking."""
    found = detect()
    if found["deck"]:
        appenv.logger.info("Device: %s", found["model"])
    else:
        appenv.logger.info(
            "Device: %s (vendor=%r product=%r)", found["why"], found["vendor"], found["product"],
        )
    return found


def has_deck_sensors():
    """Whether this machine has the motion sensors an emulator would be sent to.

    Its own function so the callers say why they ask: the motion server reads the *Deck's own* IMU off hidraw,
    and the gyro layout exists to stop Steam powering that IMU down. No other
    machine has one for either to find.

    Measured on an ASUS desktop running the plugin build, rather than assumed: the server
    downloads, starts, binds its UDP port and sends nothing at all, because
    there is no Deck controller behind it. Every launcher for an emulator that
    speaks DSU was rewritten to start it, so the cost was real and the benefit
    was zero.
    """
    return detect()["deck"]
