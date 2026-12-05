# Backing up everything

How to put all of DeckyEmu on an SD card, a USB drive, or a phone or PC, and
bring it back after a reset or on another Deck.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

## Backing up

Press **Back up DeckyEmu** under **Backup and restore** on the Library tab, and
pick where it goes: a connected SD card or USB drive, or **Phone or PC**.

Everything starts ticked: ROMs, saves, emulators, BIOS and firmware, settings
and games, and cloud sign-ins. Untick what you don't want. Emulators you leave
out are downloaded again when you restore. The sign-ins are login tokens for
your cloud storage, so keep a backup that holds them somewhere safe.

To back up only some games, press **Choose** beside **Games**, under ROMs.
Each system is a row, and a system with several games opens its own list.
A game's ROMs come with everything they need wherever they are kept: the
discs a playlist names, patches, updates and DLC, a PS4 game's folder, a PS3
or Vita game installed into its emulator with its licence, and ROMs you added
from another folder, such as another app's library. On restore, those last
ones are put in DeckyEmu's own ROMs folder.

The backup is one uncompressed file. On a drive that can't hold files over 4 GB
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

A drive keeps one DeckyEmu backup. The old one is deleted once the new one is
complete, so a backup that fails or that you cancel leaves the old one in place.
If the drive has no room for both, you're asked before the old one goes. Nothing
else on the drive is touched.

## Restoring

Insert the drive with your backup, then press **Restore DeckyEmu** under
**Backup and restore** and pick the backup by its date.

Next you choose what to bring back. Everything starts ticked. Untick a part
to leave it out. To bring back only some games, press **Choose** beside
**Games**: each system is a row, and a system with several games opens its
own list. B goes back a page. A game comes back with all of its files: its
discs, patches, updates and DLC. A game you leave out isn't added to your
game list either, unless its ROM is already on this Deck or PC. Its saves
still come back with **Saves**, so they're there if you restore the game
later.

A game the backup has no files for, and that isn't on this Deck or PC
either, is left off the game list. The restore names those games when it
finishes. This happens with backups made before DeckyEmu backed up games kept
outside its own folders.

A backup on a phone or PC goes back with **Send a backup to this Deck** in the
same dialog. Send the zip, then press **Restore** beside it. While it restores, the
Deck needs room for the zip and for what it holds. The zip is deleted once the
restore is done, unless you left something out, so you can still restore the
rest from it.

A backup that's already on the machine, in Downloads for example, goes back with
**Choose a file**. Pick the `.zip`, or the `.zip.001` of a backup in pieces with
the other pieces beside it. That file is kept after the restore.

If this Deck or PC has games the backup doesn't, the restore asks first. **Merge**
keeps them beside the backup's games and keeps this machine's settings. **Replace
everything** makes it match the backup: it removes those games from Steam and
deletes their files, as removing a game does. Their saves stay. Use Merge to
bring a Deck's games to a PC you already play on.

It replaces DeckyEmu's settings, games and saves on this Deck with the backup's.
It asks first, the same way **Restore all** does in **Restore saves**: **Keep a
copy first** puts the saves it overwrites under *This Deck — earlier copies*, so
a newer save isn't lost to an older backup. Then it
installs RetroArch, its cores and your emulators
if they're missing, rebuilds the launchers, and adds your games back to Steam
with their artwork and collections. That part downloads, so it needs a network
and takes a while. When it's done it says **Everything is back**, or lists what
didn't work.

> The drive has to be one your Deck can read. If it says it can't
> read the drive, the card or stick is unformatted or encrypted, for example a
> card a phone adopted as internal storage. Format it in **Settings → Storage**,
> or use another.
