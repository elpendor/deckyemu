import emu_config

_PCSX2_PAD = {
    # `Keyboard/UpArrow` is the same default under the name DuckStation
    # v0.1-12640 writes: with only `Keyboard/Up` listed, its fresh pad read as
    # one the user had bound, and Ape Escape had no controller.
    emu_config.ANCHOR: {"key": "Up", "defaults": ("Keyboard/Up", "Keyboard/UpArrow")},
    "Type": "DualShock2",
    "Deadzone": "0.000000",
    "AxisScale": "1.330000",
    "LargeMotorScale": "1.000000",
    "SmallMotorScale": "1.000000",
    "PressureModifier": "0.5",
    "Up": "SDL-0/DPadUp",
    "Right": "SDL-0/DPadRight",
    "Down": "SDL-0/DPadDown",
    "Left": "SDL-0/DPadLeft",
    "Triangle": "SDL-0/Y",
    "Circle": "SDL-0/B",
    "Cross": "SDL-0/A",
    "Square": "SDL-0/X",
    "Select": "SDL-0/Back",
    "Start": "SDL-0/Start",
    "L1": "SDL-0/LeftShoulder",
    "L2": "SDL-0/+LeftTrigger",
    "R1": "SDL-0/RightShoulder",
    "R2": "SDL-0/+RightTrigger",
    "L3": "SDL-0/LeftStick",
    "R3": "SDL-0/RightStick",
    "LUp": "SDL-0/-LeftY",
    "LRight": "SDL-0/+LeftX",
    "LDown": "SDL-0/+LeftY",
    "LLeft": "SDL-0/-LeftX",
    "RUp": "SDL-0/-RightY",
    "RRight": "SDL-0/+RightX",
    "RDown": "SDL-0/+RightY",
    "RLeft": "SDL-0/-RightX",
    "Analog": "SDL-0/Guide",
    "LargeMotor": "SDL-0/LargeMotor",
    "SmallMotor": "SDL-0/SmallMotor",
}

_PCSX2_SETUP = {
    "format": emu_config.PLAIN_INI,
    "label": "controller bindings",
    #   1  Pad1 bound to the Deck
    #   2  the setup wizard answered, and PCSX2's keyboard defaults recognised
    #      as replaceable after its first run overwrote the pad
    #   3  the pause menu on Select+Start, so a disc can be changed
    #   4  a pad whose default reads `Keyboard/UpArrow` is rebound too
    "version": 4,
    "files": {
        ".var/app/net.pcsx2.PCSX2/config/PCSX2/inis/PCSX2.ini": {
            # PCSX2 runs a setup wizard until this says otherwise, and a wizard
            # is a modal a gamepad cannot complete -- it stops a game launched
            # from Steam before it starts, and its first run rewrites the whole
            # config, which is what wiped the pad bindings below.
            "UI": {"SetupWizardIncomplete": {"value": "false", "default": "true"}},
            # Without SDL as an input source the bindings above address nothing.
            # `false` is stated as replaceable rather than assuming the default:
            # PCSX2 decides it per platform at runtime.
            "InputSources": {"SDL": {"value": "true", "default": "false"}},
            # **The only way to change disc on a two-disc PS2 game.** PCSX2
            # cannot be handed an `.m3u` -- its own file-type filter lists
            # every format it takes and a playlist is not among them -- so
            # unlike PlayStation and GameCube, a set here is one Steam entry per
            # disc and the swap happens inside the emulator. `Change Disc` and
            # `Swap Disc` are both in its pause menu; what was missing was any
            # way to open that menu, which shipped as `Keyboard/Escape` with no
            # keyboard in Game Mode to press it.
            #
            # Select + Start, because that is already this plugin's combo --
            # RetroArch's `menu_combo` defaults to it in `store.py` and
            # DuckStation was given the same. Three emulators, one gesture.
            #
            # The `&` chord is PCSX2's own syntax, not an inference from
            # DuckStation: this file already contains
            # `GSDumpMultiFrame = Keyboard/Control & Keyboard/Shift &
            # Keyboard/F8`, written by PCSX2 itself.
            "Hotkeys": {
                "OpenPauseMenu": {
                    "value": "SDL-0/Back & SDL-0/Start",
                    "default": "Keyboard/Escape",
                },
            },
            "Pad1": _PCSX2_PAD,
        },
    },
}
# Fullscreen is not here: PCSX2 takes `-fullscreen` on the command line and the
# launch recipe already passes it. Working configs leave StartFullscreen false
# for the same reason.

ENTRY = {
    "id": "pcsx2",
    "name": "PCSX2",
    "summary": "PlayStation 2.",
    "source": {"kind": "flatpak", "id": "net.pcsx2.PCSX2"},
    # **Not a playlist.** The extension list is derived from what libretro cores
    # declare for this system, and `pcsx2_libretro` reads `m3u` -- but that is a
    # different program. This PCSX2's own file-type filter is the whole answer
    # and a playlist is not in it: `*.bin *.iso *.cue *.mdf *.chd *.cso *.zso
    # *.gz *.dump`, read off the installed binary. `m3u` does not appear
    # anywhere in it.
    #
    # Without this the multi-disc switch was offered for a two-disc PS2 game,
    # wrote the playlist, and handed PCSX2 a file it cannot open -- one library
    # entry that starts nothing. A two-disc PS2 game is one entry per disc and
    # the swap happens in PCSX2's own menu, which is what the Select+Start
    # binding above is for.
    "cannot_open": ("m3u",),
    # **But it can still swap them.** `Change Disc` and `Swap Disc` are both in
    # PCSX2's own pause menu, read off the installed binary, and that menu is
    # the one Select+Start opens above -- so a two-disc PS2 game is worth
    # offering as one entry with its discs filed together, even though the
    # shortcut has to start a disc rather than a playlist.
    #
    # Not a property of "cannot read a playlist": Xenia cannot either, and has
    # no disc changing at all -- only the XEX header flags that say a game is
    # multi-disc, one of them marked TODO. Offering a 360 set as one entry would
    # be one library entry that can only ever play disc one.
    "changes_disc": True,
    # The ini holds the screen, the renderer and the pads; the cache is this
    # GPU's shaders. Memory cards and play time travel.
    "saves_machine": [
        "PCSX2.ini",
        "QtProject.conf",
        "inputprofiles/",
        "cache/",
        "logs/",
    ],
    "databases": ["Sony - PlayStation 2"],
    # -nogui hides the main window, which otherwise appears for a second
    # before the game does, and PCSX2's own help says it implies batch mode
    # -- so quitting the game exits rather than dropping back to the game
    # list, which for a Steam shortcut means Steam keeps counting playtime
    # against a game nobody is playing.
    "args": "-nogui -- {rom}",
    "fullscreen_args": "-fullscreen",
    "recipe": 2,
    "setup": _PCSX2_SETUP,
    "verified": True,
    "firmware": [
        {
            "name": "PS2 BIOS",
            "note": "PCSX2 will not start a game without one. Dump it from your own console.",
            "blocks": True,
            # A PS2 BIOS is scph + *five* digits; the PS1's is four, and both
            # are called scph*.bin. That digit count is the only thing
            # separating a DuckStation BIOS from a PCSX2 one by name.
            # The companion files are part of the same dump and PCSX2 wants
            # them beside it.
            "match": r"(?i)^scph[-_]?\d{5}.*\.(bin|mec|nvm|rom0|rom1|rom2|erom)$",
            "expects": "Named scph plus five digits, e.g. scph39001.bin. Send the .mec, .nvm, .rom0, .rom1, .rom2 and .erom files from the same dump too.",
            "dest": ".var/app/net.pcsx2.PCSX2/config/PCSX2/bios",
        }
    ],
}
