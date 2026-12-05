# Save data

How to back your saves up, copy them to cloud storage of your own, and put them
back when something goes wrong.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

Resetting your Deck or moving to another? [Back up everything](backup.md)
instead: ROMs, emulators and settings go with the saves.

## Backing up save data

Press **Back up saves** under **Save data** on the Library tab. It gathers the
saves of every emulator on your Deck into one file and sends it to your phone or
PC over your network, with the same QR code and six-digit code that [send files
the other way](transfers.md#sending-files-from-another-device).

It doesn't change or remove anything on your Deck.

> Back up before anything that deletes. Removing a game, removing everything,
> and uninstalling an emulator with its data all delete saves, and you can't
> undo any of it.

Every emulator is a row you can untick. What each one includes:

| | |
| --- | --- |
| **Most emulators** | Just the save folders. RPCS3's saves are 28 KB next to 367 MB of games and firmware in the same folder, and the games aren't in your backup |
| **Some emulators** | Everything they keep, configuration included. The row tells you, because that can mean the whole emulator directory and not a few megabytes |

DeckyEmu asks RetroArch where its saves are, so if you or another setup tool
moved them from the default, the backup reads the folder actually in use.

> Download it before you press Done, which deletes the file from your Deck. It's
> also deleted when the transfer server times out.

If you moved an emulator's saves to your SD card and linked them back, they
aren't included, and you'll be told. Neither the .zip nor the copy to cloud
storage follows links. The emulator's row names the folders it skipped, and
so does the diagnostic report. Move the files back under the emulator's own
folder if you want them carried.

## Setting up cloud storage

Press **Set up** beside **Cloud saves**, the first row under **Save data**, to
pick somewhere off your Deck for saves to go. The storage and the account are
yours. Your Deck only records how to reach it.

You fill in the form on your phone or PC, with the same QR code and six digits
as everywhere else, because it needs an address, a username and a password.

There are two kinds of storage on that page.

Storage you type the details for:

| | |
| --- | --- |
| **WebDAV** | Your WebDAV endpoint address, plus username and password |
| **SFTP or SSH** | Hostname, username and password, for a NAS or any machine you can already log into. Leave the port empty for the usual one |
| **FTP** | Same again, for plain FTP servers. FTP offers no checksums, so copies there compare size and modification time |
| **S3 storage** | Your endpoint and an access key pair. You're not asked which S3 provider it is, because the generic settings are enough for save files |

Storage you sign in to, which is Dropbox, OneDrive and pCloud:

1. Pick one and press **Sign in**.
2. Log in like you normally would.
3. Your browser lands on a page that won't load. That's expected.
4. Press **Paste the address and finish**.

That reads your clipboard, sends the address to your Deck and finishes the
sign-in in one press. If your browser won't share its clipboard, paste the
address into the box underneath instead.

The last step is needed because signing in sends the answer back to
`localhost`, which on your phone means *your phone*. The answer is in the
address of the page that failed, and pasting it sends it to your Deck. Either
way, you type nothing on the Deck.

You can also sign in on the Deck itself. **Sign in on this Deck**, under the
code,
opens Dropbox's or OneDrive's sign-in in Steam's browser. There the answer
comes straight back to your Deck, so there's nothing to copy: sign in, and the
storage appears. Signing in with Google, Apple or a passkey saves typing.
pCloud is phone or PC only, because the region your account lives in only
comes back in the address you paste.

> Google Drive isn't offered. The shared credentials rclone uses for it are
> being retired during 2026, and the alternative is registering your own
> application in Google's developer console.

For WebDAV, your address goes to the server exactly as you type it, so use the
full WebDAV endpoint your server documents, which is often not the address you'd
open in a browser. Copies get compared by size and modification time, since WebDAV servers
rarely offer a checksum. If your server doesn't report free space, you won't see
a figure.

The page saves your settings and then checks that the storage answers, so a
typo in the hostname is caught at once, not days later. If
it can't be reached, nothing is kept.

You're never asked to name anything. A storage is named after its service, on
the page and on your Deck.

### Managing your storages

Once one is set up, the row names the service and says whether everything is
copied ("Dropbox. Everything copied 5 minutes ago"), and its button reads
**Change**. Open it and you'll see every storage on this
Deck, with **In use** next to the one saves go to.

- **Pick another** to switch.
- **Add another** puts the code back on screen for a second account. It'll say
  it's waiting, and once you finish signing in on your phone the Deck comes back
  to the list with the new storage marked in use.
- **Sign out** removes a storage and its credentials. If you sign out of the one
  saves go to, the next storage on the list takes over, and the question tells
  you which: *Saves go to Dropbox after this*. Sign out of your last one and
  cloud saves is off until you set another up. There's no separate switch for
  it.

Dropbox, OneDrive and pCloud sign-ins can expire: OneDrive's lapses after about 90 days unused, and any of them ends if
you change your password or remove access on the website. The storage's row
then says *Sign-in expired*, the Library row says nothing is being copied, and
**Sign in again** renews it in Steam's browser. The storage, its folder and
whether it's the one in use all stay as they were.

Signing in again to an account that's already here doesn't add it twice. The
Deck asks Dropbox, OneDrive or pCloud which account it is, and renews the
storage you already have. A different account becomes a storage of its own,
named with its address.

Two accounts on the same service are numbered, here and in **Restore
saves**, so the storage you copy to and the storage you restore from are
named the same way.

When a storage becomes the one saves go to, whether it's the first you set up
or one you pick under **Change**, DeckyEmu brings it in step. Whatever it holds
that this Deck doesn't comes down, without replacing any save here, and then
this Deck's saves go up. So a second Deck has every save as soon as it's set up,
without waiting for you to play each emulator.

If both devices already had different saves for the same emulator, you're asked
which to keep, once per emulator. It's the same question as [when a game
starts](#i-was-asked-to-choose-between-two-saves), without *Don't start*. The
one not chosen is kept under **Restore saves**, in the storage's or this Deck's
earlier copies.

## Sending saves to the cloud

This is also under **Back up saves**, because it's the same choice of which
emulators and where to.

Tick what you want and you get two destinations:

- **Copy to a device** makes the .zip and hands it to your phone or PC.
- **Copy to Dropbox** (or whichever storage is in use) sends the same saves
  straight up.

What goes up is loose files in one folder per emulator, so only what changed is
sent.

Emulator settings stay on the Deck or PC they were made on. The screen,
renderer and controller files of Dolphin, PCSX2, PPSSPP, Cemu, DuckStation,
xemu and Supermodel, and the settings file of each native port, aren't sent
or brought down, because a Deck's resolution and pad bindings are wrong on a
PC. A backup to a drive or device still carries them, so a Deck you reset
gets them back.

You can open your own storage in its website or app and look around. It's laid
out as `DeckyEmu/saves/<emulator>/`, and you can delete an emulator's saves from
there without any tool.

> DeckyEmu never deletes anything from your storage. A save you remove
> from your Deck stays in the cloud, and uninstalling an emulator doesn't empty
> its folder up there.

Copying always sends your Deck's version. So if you restore an old save and then
press copy, the cloud now holds the old one.

### Earlier copies

Whatever a copy replaces is kept, in both directions, so taking the cloud's
copies keeps yours too.

Look under **Restore saves** for a row reading *Dropbox — earlier copies
(3)*. Each one tells you which saves it holds and when they were set aside:
*RetroArch — 3 Sep, 22:10*. Pick one and you see what's in it before anything
is put back.

This stops an automatic copy from destroying a save. Say a save is corrupted, or
you restore an old one, then play for five minutes and quit. The automatic copy
sends that state to the cloud on top of your good save, and without earlier
copies the good save would be gone from both places.

Ten are kept and all ten are offered, so everything in your storage can be
reached from your Deck. One copy counts as one of the ten, whether it covered
one emulator or fourteen. Older ones are removed after each copy. Your current
saves are never deleted by this.

> Everything that removes or replaces something is logged: copies ageing out,
> saves moved aside, a restore that overwrote, a storage you signed out of. One line each in `destructive.log`, next to your settings.
> Unlike the ordinary log, it's never rotated.

## Copying when a game closes

Once a storage is set up, closing a game uploads that emulator's saves, with no
dialog. Only that emulator's changed files go up, so closing a Mega Drive game
sends a few kilobytes.

To check it's working, look at the **Cloud saves** row, which says when saves last went
up, and reads *Copying...* while a copy is running. Turn off *Sync
automatically* if you're on a hotspot and would rather choose when to spend the
connection; **Copy saves now** then appears, for doing it by hand.

### Some of my saves haven't been copied

The **Cloud saves** row says so: *RetroArch and DuckStation have saves not
copied yet*, and **Copy saves now** appears under it. Press it and they go up
at once.

This matters because the copy after a game only covers the emulator you were
playing. One that failed while you were offline would otherwise sit there until
you next play *that* emulator, which might be never.

If something's still waiting after a later copy has come and gone, DeckyEmu's
front panel tells you too, with the same button.

After you restore a backup, saves that your storage already has are marked as
copied, so only the ones that really differ are listed.

> Only one copy runs at a time. Press **Copy saves now** or start a restore
> while one is going and you'll be asked to try again in a moment.

Copying doesn't run in the launcher, so your library tile goes back to
"Stopped" as soon as you quit, without waiting for the network.

## Saves coming back before a game starts

When you start a game, DeckyEmu checks your storage for saves this Deck doesn't
have, and for saves another device has played since this Deck last sent its
own. Both come down before the emulator opens anything, so you can play on one
device and carry on on the other.

It asks you nothing, because nothing can be lost. A newer save only replaces one
this Deck hasn't touched since it sent it, and this Deck's copy is kept first,
under **Restore saves** in *This Deck — earlier copies*.

If it takes more than a moment you'll see *Getting your saves*, with a bar and a
**Start now** button. If there's nothing to fetch, you see nothing.

It's one request with a deadline, so your game starts within about six seconds
whatever your storage is doing. If DeckyEmu can't answer at all, because your
network is down or DeckyEmu is restarting, the launcher starts the game on the
saves already there.

*Sync automatically* covers this half too, and it's on by default. Turn it off
and games start straight away on whatever's on your Deck, and nothing goes up
when you stop playing. **Copy saves now** copies by hand. This helps on a slow
connection.

### I was asked to choose between two saves

You're asked only when a save has changed on both sides: here, and on another
device since this Deck last sent it. Your game waits while you decide.

> The question covers the emulator, not the one game. Saves can't reliably be
> traced to a single game: RetroArch names them after the ROM, but RPCS3 files
> them by title id and a PS1 memory card holds a dozen games in one file. So starting
> one RetroArch game can raise a question about a save belonging to a different
> one, and whichever button you press applies to all of them.

You get a date for each side (*This Deck: changed 2 hours ago*, *Cloud storage:
changed 20 minutes ago*), the files that differ, and three answers:

| | |
| --- | --- |
| **Play with this Deck's** | Nothing is written. Your storage keeps its copy, and the next copy up replaces it, keeping what it replaced |
| **Play with the cloud's** | The cloud copies come down first, then your game starts |
| **Don't start** | Your game doesn't launch, so you can go and look before deciding |

Neither of the first two loses anything. You're asked because DeckyEmu can't
tell which copy you want.

Your answer is remembered, so the same conflict won't come back next time you
play. If the other device writes again, you'll be asked about that.

The dialog waits for you while your game is paused. If it's left long enough
that something has clearly gone wrong, the game starts with this Deck's saves,
which writes nothing.

### I restored an old backup and my old saves came back

A restore from a .zip only writes to your Deck. Your storage still holds what it
held, so the next launch of that emulator brings down the files it has that your
Deck no longer has.

If you've deliberately gone back to an older set of saves, either turn *Sync
automatically* off, or copy the older set up first so the two agree.

## When there is no network

You can always play without a network. Offline, the check before a game gives up in about a second and your game starts
on the saves it already has.

Closing a game still tries to copy. A copy that can't reach your storage waits
out a short outage, and if it fails, nothing is recorded as sent, so that save
goes up on the next copy, whether that's the next game you
close or **Copy saves now**.

## Restoring from the cloud

Press **Restore saves** and you'll see your signed-in storages listed next to
the backup files on your Deck, and you restore from either the same way. The one saves are copied to comes first, marked **In use**.

Pick one and you get the same per-emulator rows and the same two buttons as a
.zip:

| | |
| --- | --- |
| **Restore missing** | Writes only what isn't already here |
| **Restore all** | Writes everything, overwriting. Asks you to confirm, and can't be undone |

The list appears before it's complete. Emulator names come back in about a
second, then each row fills in as its answer arrives, so the one you came for is
usually readable while the rest are still counting. The line
under the storage name reads *Reading what it holds - 6 to go*. Both buttons
wait for that.

> Every account is offered, not only the one saves go to now. If you move from
> Dropbox to pCloud, nothing needs moving or copying across: Dropbox keeps what
> it had and is still one press away.

An emulator you uninstalled still shows its saves in the list, marked, so you
can see your Vita saves are safe on a Deck with no Vita3K on it.

Restoring everything from a storage can be undone. Press **Keep a copy first**
and the saves about to be overwritten go up, appearing under earlier copies as
one more dated row, so you can undo a mistaken restore by restoring that row. **Replace without keeping** is the other button.

## Restoring a backup

Press **Restore saves** under **Save data** on the Library tab, right next to
the button that made the backup.

If there's no backup on your Deck yet, press **Send a backup to this Deck** in
that dialog.
It opens the [same transfer
flow](transfers.md#sending-files-from-another-device) you use for everything
else.

It finds the file itself. It recognises a backup by what's inside, not by its
name, so renaming changes nothing. With more than one
on your Deck, you pick which.

> Backups don't land in your transfer folder. They're recognised on
> arrival and filed under `~/deckyemu/backups/`, so they never show up in the ROM
> picker as something to add to Steam.

The two buttons do different things:

| | |
| --- | --- |
| **Restore missing** | Writes only the saves you don't have. Anything already on your Deck is left alone, so a game you played since the backup can't lose progress |
| **Restore all** | The backup wins, which is what you want after wiping a Deck. It asks first and says how many files it would overwrite. **Keep a copy first** puts those under *This Deck — earlier copies*, so you can restore them if you change your mind. **Replace without keeping** doesn't |

Before you press anything, the screen tells you how many files are in the backup
and how many you already have.

*This Deck — earlier copies* works like a storage's: one dated row per restore
that kept a copy, *RetroArch — 12 Nov, 18:21*, ten at most, oldest removed first.
Restoring from one leaves it there.

Restoring everything from a storage also takes that storage's record of what it
holds, so the next game you close doesn't copy the same saves straight back up.

A restore that wouldn't fit is refused before anything is written, and says
what it needs and what's free. It counts only what the restore would write, so
restoring what's missing isn't refused because the whole backup wouldn't fit.

Saves for an emulator you don't have installed are named and left in the
archive, not written into a folder nothing reads. Install that emulator and
restore again.

Your backup is deleted from the Deck once it's been read, the same way
unpacking a zip deletes the zip. The copy you sent it from is untouched, so to
restore again, send it again. A restore that *fails* leaves the file, so you can
try again.
