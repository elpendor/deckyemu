"""Starting NVRAM for a Model 3 set that stops at boot as it comes.

A fresh `daytona2` is set up as one cabinet of a linked pair, so it stops at
"NETWORK BOARD NOT PRESENT" until Link ID is changed in its test menu.
Supermodel's own net board options do not get past it. This writes the file
Supermodel would save after that change: its block file, with the settings
EEPROM filled in and the backup RAM, where a game keeps its records, empty
as on a board just reset.
"""

import struct

#: Supermodel's names for the blocks of an NVRAM file, and the version it
#: stamps in the header. It checks the header's name, not the version.
_HEADER = "Supermodel NVRAM State"
_VERSION = "Supermodel Version 0.3a-WIP"
_EEPROM = ("93C46", "Src/Model3/93C46.cpp")
_BACKUP = ("Backup RAM", "Src/Model3/Model3.cpp")
_BACKUP_SIZE = 128 * 1024

#: The 93C46 as Supermodel saves it: 64 words of operator settings in the
#: game's layout (two copies, each with its checksum), Link ID Single, then
#: the chip's serial state.
_DAYTONA2_EEPROM = bytes.fromhex(
    "334d45534147e0db10a2430102000400ff0201ff010101000001000000000000"
    "0101000180800003000008080204080808080201010101010101070700000000"
    "00000000000002000400ff0201ff010101000001000000000000010100018080"
    "0003000008080204080808080201010101010101070700000000000000000000"
    "00000000000000000000000000000000b2cc0000000000000000000001000000"
    "000400000001")


def _block(name, comment, data):
    name_bytes = name.encode("ascii") + b"\0"
    comment_bytes = comment.encode("ascii") + b"\0"
    size = 12 + len(name_bytes) + len(comment_bytes) + len(data)
    return (struct.pack("<III", size, len(name_bytes), len(comment_bytes))
            + name_bytes + comment_bytes + data)


def nvram(game, eeprom):
    """The bytes of a Supermodel NVRAM file for `game` with this EEPROM."""
    header = struct.pack("<I", 0) + game.encode("ascii") + b"\0"
    return (_block(_HEADER, _VERSION, header)
            + _block(*_EEPROM, eeprom)
            + _block(*_BACKUP, bytes(_BACKUP_SIZE)))


def files():
    """{file name: contents} for Supermodel's NVRAM folder."""
    return {"daytona2.nv": nvram("daytona2", _DAYTONA2_EEPROM)}
