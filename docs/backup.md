# Live transfers and archives

How to move DeckyEmu straight to another Deck or PC, or put all of it in an
archive on an SD card, a USB drive, or a phone or PC and bring it back after
a reset.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

## Moving to another Deck or PC

This is the quickest way between two devices that both run DeckyEmu. Files
go straight across the network, so neither device makes a backup file or
needs room for one.

1. On the device you're moving from, press **Send** under **Add a game**
   (or **Send to another Deck or PC** under **Live transfer** on the Library
   tab). It shows a six-digit code. Keep that dialog open.
2. On the device you're moving to, press **Receive** under **Add a game**
   (or **Receive from another Deck or PC** on the Library tab). The other
   device shows up in the list after a few seconds. Pick it and type the
   code.
3. Choose what to bring over, as for [a restore](#restoring): the games,
   and whether their saves come too, then press **Continue** and
   **Transfer**.

What you bring over is added beside the games already there, and their
settings stay. To have the device you're moving to end up with only what you
pick, turn on **Start from scratch**: its other games are deleted with their
files (their saves stay), and it takes the other device's settings. It's
shown only when the device you're moving to has games that wouldn't come
over.

When adding, what the device you're moving to already has stays:

- A file it already has, the same size and date, isn't sent again.
- A ROM or firmware file at the same place but different, such as another
  dump or region, stays as it is there.
- A game it has in another file, with the same name on the same system,
  stays as its own copy. The other one isn't brought, so the game doesn't
  show up twice.
- A save that's newer there stays.

The end of the move says how many of each were kept. Under Games, a game the
device already has is marked **On this PC**, and one it lists but whose files
are missing is marked **Missing on this PC**: pick it to bring its files back.

Games moved by an earlier version may still carry the other device's Steam
ids, so Steam offers to stream them from there. The next time you open
DeckyEmu's panel, it points them at this device's own shortcuts, or adds one
with artwork where there's none. Nothing is removed.

If the other device doesn't show up in the list, press **Type its address**
and type the address shown at the bottom of the sending device's dialog, such as
`192.168.0.5:41234`, with the code. A firewall or a VPN can stop the devices
from finding each other this way, but the move itself still works.

Both devices must be on the same network, and both stay awake until the
move is done. After five wrong codes, the sending device stops accepting
codes. Close its dialog and send again to get a new code. Closing the dialog
on the sending device stops the move.

## Making an archive

Press **Make an archive** under **Archives** on the Library tab, and
pick where it goes: a connected SD card or USB drive, or **Phone or PC**.
To move to another Deck or PC, you don't need an archive: see [Moving to
another Deck or PC](#moving-to-another-deck-or-pc).

Everything starts picked: all your games, **Their saves** and **Cloud
sign-ins**. Each game is archived with the emulator it runs in, that
emulator's BIOS and firmware, its place in your library and its artwork. With
some games picked, only their emulators and saves go in. The sign-ins are
login tokens for your cloud storage, so keep an archive that holds them
somewhere safe.

The BIOS and firmware are the BIOS files and keys already installed into
each emulator, and a restore installs them again. Firmware an emulator
unpacks itself, such as the PS Vita and PS3 firmware, is downloaded and
installed again at the end of the restore. One that has to be installed
from the emulator's own window, such as the Switch firmware, is named when
the restore finishes.

To archive only some games, press **Choose** beside **Games**.
Each system is a row, and a system with several games opens its own list.
A game's ROMs come with everything they need wherever they are kept: the
discs a playlist names, patches, updates and DLC, a PS4 game's folder, a PS3
or Vita game installed into its emulator with its licence, and ROMs you added
from another folder, such as another app's library. On restore, those last
ones are put in DeckyEmu's own ROMs folder.

The archive is one uncompressed file. On a drive that can't hold files over 4 GB
it's written in pieces (`.zip.001`, `.zip.002`, …), which belong together. You
don't need to format anything first.

Your Deck stays awake while it copies. When the drive is safe to pull, it says **You can
remove the drive**. A USB drive is unmounted for you. An SD card stays mounted,
since it may hold your Steam games.

**Phone or PC** shows a QR code and a six-digit code, the same as [sending
files](transfers.md#sending-files-from-another-device). Open it on the phone or
PC and press Download. The zip is made as it downloads, so the Deck needs no
free space for it, and it stays awake until the download ends. Leave the dialog
open while it downloads.

A drive keeps one DeckyEmu archive. The old one is deleted once the new one is
complete, so an archive that fails or that you cancel leaves the old one in place.
If the drive has no room for both, you're asked before the old one goes. Nothing
else on the drive is touched.

An archive leaves out what removed games left behind: their updates and DLC,
ROM hacks and icons. **Check the library** lists those and offers to delete
them, along with removed games still sitting in Steam collections.

## Restoring

Insert the drive with your archive, then press **Restore an archive** under
**Archives** and pick the archive by its date.

Next you choose what to bring back. Everything starts picked. To bring back
only some games, press **Choose** beside **Games**: each system is a row, and
a system with several games opens its own list. **All games** at the top turns
them all on, and **None** turns them all off. B goes back a page.

A game comes back whole: its discs, patches, updates and DLC, its place in
your library and its artwork, and the emulator it runs in with that
emulator's BIOS files. **Their saves**, on unless you turn it off, brings the
saves of the emulators your picked games run in. A game you leave out isn't
added to your game list, unless its ROM is already on this Deck or PC.
**Cloud sign-ins** brings the accounts for your cloud storage.

A game the archive has no files for, and that isn't on this Deck or PC
either, is left off the game list. The restore names those games when it
finishes. This happens with archives made before DeckyEmu archived games kept
outside its own folders.

An archive on a phone or PC goes back with **Phone or PC**, then **Send an
archive to this Deck**. Send the zip, then press **Restore** beside it. While it restores, the
Deck needs room for the zip and for what it holds. The zip is deleted once the
restore is done, unless you left something out, so you can still restore the
rest from it.

An archive that's already on the machine, in Downloads for example, goes back with
**Choose a file**. Pick the `.zip`, or the `.zip.001` of an archive in pieces with
the other pieces beside it. That file is kept after the restore.

If this Deck or PC has games the archive doesn't, **Start from scratch** is
shown too, and it starts off. Off adds
the archive's games beside the ones already here and keeps this machine's
settings. On, this machine ends up with only what you pick: its other games
are removed from Steam with their files, as removing a game does, and it
takes the archive's settings. Their saves stay.

Either way, an emulator's own settings for the machine it ran on stay where
they are: its controller bindings, screen and graphics settings. The archive
holds them, but no restore puts them in place, even onto the same Deck after
a reset, because two machines of the same kind still differ in screen, dock
and controller. Each emulator keeps this machine's settings, or gets DeckyEmu's
recommended ones as a fresh install would. Settings you tuned by hand have to
be set again.

Each save the restore overwrites is kept under *This Deck — earlier copies*
in **Restore saves**, so a newer save isn't lost to an older archive.

**Continue** then asks once, saying what the restore will do, and
**Restore** starts it. Made to match, it replaces DeckyEmu's settings, games
and saves on this Deck with the archive's. Then it
installs RetroArch, its cores and your emulators
if they're missing, rebuilds the launchers, and adds your games back to Steam
with their artwork and collections. That part downloads, so it needs a network
and takes a while. When it's done it lists the games that came back, then
anything that didn't work. A move from another device ends the same way.

> The drive has to be one your Deck can read. If it says it can't
> read the drive, the card or stick is unformatted or encrypted, for example a
> card a phone adopted as internal storage. Format it in **Settings → Storage**,
> or use another.
