"""Ship of Harkinian -- native port of an N64 game. Needs your own ROM

Builds its own archive beside itself, which is why `root` is under the
plugin's emulators directory rather than a dot-directory.
"""

from .ports import fullscreen_setup

ENTRY = {
    "id": "shipwright",
    "name": "Ship of Harkinian",
    "summary": "Native port of an N64 game. Needs your own ROM.",
    "verified": True,
    "port": True,
    "source": {
        "kind": "github",
        "repo": "HarbourMasters/Shipwright",
        # A bare AppImage since 9.3.0; before that, one inside a -Linux.zip.
        "asset": r"^SoH-[A-Za-z-]+\.appimage$",
    },
    "root": "deckyemu/emulators/shipwright",
    "databases": ["Nintendo - Nintendo 64"],
    "needs": {
        "what": "your own ROM of the game (.z64, .n64 or .v64)",
        "short": "Your ROM: .z64, .n64 or .v64",
        "extensions": ["z64", "n64", "v64"],
        "id": {
            "at": 60,
            "is": ["ZL", "LZ"],
        },
    },
    "game_beside": True,
    "note": "Reads the ROM once and builds its own archive from it, then "
            "plays from that. Its menu opens with Select+Start. Plays one "
            "game: pick it under Run with for that ROM only.",
    "saves": [
        {"dir": "deckyemu/emulators/shipwright/Save"},
        {"file": "deckyemu/emulators/shipwright/shipofharkinian.json"},
    ],
    # The port's whole configuration in one file: the window, the pads, and
    # the enhancements chosen in its menu. The backup keeps it; the cloud and a
    # merging restore leave each device its own, because a Deck's window and
    # pad bindings are wrong on a PC and the two would overwrite each other.
    "saves_machine": ["shipofharkinian.json"],
    "menu_key": "esc",
    "plays": "The Legend of Zelda: Ocarina of Time",
    "first_run": {
        "args": "{rom}",
        "unless": ["oot.o2r", "oot-mq.o2r"],
    },
    # Fullscreen off a Deck; see `ports.fullscreen_setup`.
    "setup": fullscreen_setup("deckyemu/emulators/shipwright/shipofharkinian.json"),
}
