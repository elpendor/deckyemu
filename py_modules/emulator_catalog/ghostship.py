"""Ghostship -- native port of an N64 game. Needs your own ROM

The asset is named for the project, not the port, so the pattern and
the extracted name disagree. `unpack` for the data folders beside it.
"""

from .ports import fullscreen_setup

ENTRY = {
    "id": "ghostship",
    "name": "Ghostship",
    "summary": "Native port of an N64 game. Needs your own ROM.",
    "verified": True,
    "port": True,
    "source": {
        "kind": "github",
        "repo": "HarbourMasters/Ghostship",
        "asset": r"^Nautilus-[A-Za-z-]+-Linux\.zip$",
        "unpack": True,
        "extract": r"^ghostship\.appimage$",
    },
    "root": "deckyemu/emulators/ghostship",
    "saves": [
        {"dir": "deckyemu/emulators/ghostship/saves"},
        {"file": "deckyemu/emulators/ghostship/ghostship.cfg.json"},
    ],
    # The port's whole configuration in one file: the window, the pads, and
    # the enhancements chosen in its menu. The backup keeps it; the cloud and a
    # merging restore leave each device its own, because a Deck's window and
    # pad bindings are wrong on a PC and the two would overwrite each other.
    "saves_machine": ["ghostship.cfg.json"],
    "databases": ["Nintendo - Nintendo 64"],
    "needs": {
        "what": "your own ROM of the game, the US or Japanese version",
        "short": "Your ROM: US or Japanese",
        "extensions": ["z64", "n64", "v64"],
        "id": {
            "at": 60,
            "is": ["SM", "MS"],
        },
        "sha1": [
            "8a20a5c83d6ceb0f0506cfc9fa20d8f438cafe51",
            "9bef1128717f958171a4afac3ed78ee2bb4e86ce",
        ],
    },
    "game_beside": True,
    "first_run": {
        "args": "{rom}",
        "unless": ["sm64.o2r"],
    },
    "menu_key": "esc",
    "plays": "Super Mario 64",
    "note": "Reads the ROM once and builds its own archive from it, then "
            "plays from that. Its menu opens with Select+Start. Plays one "
            "game: pick it under Run with for that ROM only.",
    # Fullscreen off a Deck; see `ports.fullscreen_setup`.
    "setup": fullscreen_setup("deckyemu/emulators/ghostship/ghostship.cfg.json"),
}
