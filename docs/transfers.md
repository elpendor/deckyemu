# Getting files onto the Deck

Sending ROMs, BIOS files and emulator definitions from another device, and where
each one ends up.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

## Sending files from another device

![The transfer dialog: a short address and a six-digit code, with a received
file listed below it.](images/sending-a-game.jpg)

Without this, getting a ROM onto a Deck takes Desktop Mode or a shell. Press
**Send from a phone or PC** in the Quick Access panel and your Deck starts
a small HTTP server on your local network, with two ways in:

- A QR code, for anything with a camera. It carries the full token URL, so
  scanning takes you straight to the upload page.
- A short address and a six-digit code, for anything with a keyboard, so a
  computer that can't scan never has to type a 22-character token.

Your files land in `~/deckyemu/transfer`, an inbox of their own, because uploads
arrive unsorted and nothing knows their system yet. Each one gets an **Add**
button that opens the add flow with the name and artwork already filled in.

Adding a game moves its ROM out of the inbox and into `roms/<system>/`, because
that is when its system becomes known, so the inbox empties as you use it. See [where a ROM ends up](#where-a-rom-ends-up).

> A `.deckyemu.json` emulator definition isn't a ROM, and gets an **Import**
> button instead. That's how you set up an emulator DeckyEmu doesn't ship. See
> [emulators DeckyEmu does not ship](emulators.md#emulators-deckyemu-does-not-ship).

### Reading the dialog

Most of the dialog's height goes to the list. With a transfer running or files
waiting, the QR square folds to one line showing the address and the code, and
**QR code** opens the square again for a second device. Several files
arriving report as one line and one bar, with **Details** for the per-file rows
and their Cancel buttons.

**Done** is pinned to the bottom and only the received list scrolls, so you
never scroll to reach **Done**. With nothing arriving and nothing waiting, the
code stays open, since then you opened the dialog to scan it.

The list shows the whole folder, so a file you sent last week is still there to
act on.

Every file has a **delete** button next to its action, for a ROM you changed
your mind about, a BIOS for an emulator you removed or a definition that was
refused. It's the only way to clear the inbox from Game Mode, and it asks first,
naming the size.

A disc set is one row. A CD rip is a `.cue` and a dozen `.bin` files, and a
multi-disc game adds an `.m3u` on top. All of it is one game, and no track is
worth adding on its own, so the sheet gets the row and everything it names
folds into it. The row reports the size of the whole set and how many
files it speaks for, a list button opens their names, and **Add** and **delete**
both act on all of it.

> A track whose `.cue` hasn't arrived stays a row of its own, because it's a
> game that can't be put together and you need to see it.

A multi-disc game is one row, in the transfer list and in Add games. **Add**
takes every disc as one game, and the row says so. The pencil adds each disc on
its own instead, or only one of them.

A game and what you send with it are one row too: its update and DLC, or a
package's licence key. The row says what it brings (*+ 1 update ·
1 DLC*), **≡** lists every file, **Add** takes them all and the trash deletes
them all. An update or DLC whose game is already in your library, sent on its
own, keeps a row of its own with **Install**.

A disc of a game you've already added says so. Its row reads *disc 2 of
‹game›* with an **Add to game** button, because the filename shows where it
belongs. Pressing it puts the disc into that game: the Steam entry stays, the
playlist grows and the shortcut is repointed. *Its own entry* adds it separately
instead. You won't be offered this when two added games would both match. See
[multi-disc games](getting-started.md#multi-disc-games).

### Adding what arrived

**Add** on a row, and **Add all…** in the **Received** heading once two or more
files are waiting, open the same screen: **Add games**. It checks every file, a
few at a time, then lists them:

- **Ready**: games it's sure of, with their cover, system and emulator.
- **Check these**: anything worth a second look, with a line saying why (a name
  that wasn't recognised, a close match, a game you've already added), and files
  that need a step first, saying what **Add** will do: unpack them, install a
  core, or install a package and its emulator.
- **Other files**: files that belong to a game, with the same button the
  transfer list gives them: **Install** for an update, DLC or a ROM hack, **Restore** for a save backup, **Import** for an emulator definition,
  **Add to game** for a disc of a game you added. BIOS files are installed from
  the transfer list, where their emulator is known. Licence keys have no
  button: they go in with their game.
- **Can't be added**: files nothing can use. A file that no installed emulator
  claims waits under *Check these* instead, and the pencil picks one to run it.

The pencil on a game turns the dialog to its page, before anything is added:
its name, the game and cover (the closest matches are listed there, with a
search box), the emulator for that file alone (a game
taken for the wrong platform usually needs another one), the system where the
emulator covers several, its discs, and every warning in full.

When several emulators could run a type of file, one dropdown at the top of the
list picks for every file of that type. **Add** then works through the ticked
games one by one, doing each one's step first, and the result lists what went in.

<kbd class="face">B</kbd> leaves **Add games** without losing it. Opening it again with the same files
brings it back as you left it, and rechecks anything an install since then might
have changed. **Cancel** throws the check away.

You can say which system a file is for when you send it. The upload page has a
**Platform** dropdown above the file picker. Systems you have an emulator for
come first, then the ones you could install, since games often arrive before
their emulator does. It's only worth setting for formats several systems share,
like `.chd`, `.iso` or `.bin`. Left on **Detect from the file**, nothing
changes. What you pick goes with the files you send next, and the dropdown goes
back to **Detect from the file** afterwards. Each game row, on the page and in
the Deck's Received list, says *for PS2* or *detect from the file*, so you can
see which files carry a pick. Both **Add all…** and the single **Add** use it.

### My transfer stopped partway

Arriving files show a progress bar of bytes received against the declared total,
and you can **cancel** each one. That status also appears in the Quick Access
panel, so dismissing the dialog doesn't hide a transfer that's still running.

Cancelling stops the transfer and keeps what arrived. The sending page stops
instead of retrying, and its row gets a **Resume** button that carries on from
where it was cancelled, which saves a lot of time on a game of several
gigabytes over a slow connection. A transfer that gave up on
a dead connection gets the same button.

After you reload the page the button is gone, but choosing the same file again
resumes it the same way.

> Resuming works only while the transfer dialog stays open on your Deck. Closing
> it lets the server stop, and a cancelled transfer's half-file is cleared the
> next time the server starts.

Interrupted transfers carry on where they left off. Wifi dropping, a phone
locking its screen or a tab left in the background can each stop an upload
partway.
Your Deck keeps what it has and the sending page reconnects and sends the rest,
so a 4 GB ROM that stopped at 90% resumes at 90%.

A connection that stops carrying data without closing, which looks like a
frozen progress bar, is dropped after twenty seconds and picked up the same
way. Files go one at a time, and the page asks your
sending device to stay awake while they're moving.

A half-sent file that nothing is sending any more, because it was cancelled or
was interrupted and never picked up, is listed under **Stopped** with how far it
got. Its bin
deletes what arrived, after asking. Sending that file again then starts from the
beginning.

> Keep the page open. A closed tab can't resume by itself, and your browser asks
> before closing it. The panel says **Paused**, not **Waiting**, while a
> transfer is between attempts.

### The same server runs backwards

Two things travel the other way over the same server, and you reach both from
DeckyEmu, not from the upload page:

- The [diagnostic report](updates.md#reporting-a-problem).
- An [archive](backup.md#making-an-archive), when you make one for a phone or PC.

Each starts the server if it isn't already running, and a server started for
either of them **accepts no files**. Someone you show a report or an archive to
shouldn't also get a writable folder on your Deck without knowing it.

### Keeping the same address

By default the port, token and code all change every session, so a saved link
stops working after one transfer.

Set **Trusted devices** to keep the address and it reuses the port and token,
so a device that bookmarked the link lands on the upload page with
nothing to type.

It's a **Change** button with a confirmation, not a switch, because changing it
reissues the link, and a press meant for the button below shouldn't do that.

> The change never interrupts a transfer. Reissuing the link restarts the
> server, so while a file is arriving the change is saved and takes effect the
> next time receiving starts.

It's off by default because a bookmark becomes a standing credential that works
whenever the server runs. That suits your own laptop, not a house guest's phone.
**Reset link** invalidates every bookmark at once, and you can't use it while a
transfer is running.

### Since this listens on the network

- Every path needs a random token, which the QR code carries. Without it every
  request is refused, so a port scan finds nothing usable.
- The root path is the one exception, and serves the code form. Wrong codes are
  counted and none is accepted after eight, which bounds anyone already on your
  network to roughly 1-in-125,000 over the server's 30-minute life. The code
  rotates every session even when the address is remembered.
- Writes stay inside the chosen folder. Path segments are decoded
  individually and reduced to a basename, so an encoded slash can't climb out.
- The server stops when you close the dialog, after 30 minutes idle, and when
  DeckyEmu unloads. A transfer in progress survives a dismissed dialog and stops
  the server once idle.
- It's plain HTTP. It's fine for moving ROMs around a home network, and
  shouldn't be exposed beyond one.

## Fetching a definition by link

At the bottom of the transfer page, open **Add an emulator or port from a
link**. Paste a link and press **Fetch**. Your Deck downloads it into the same folder
your files land in, and it appears with an **Import** button like anything else
you sent. Shortened links work, since the redirect is followed.

It's on the upload page because that page is open on a device with a keyboard.

Two things it won't do:

- It only downloads. You still see what the definition installs and where it
  may write, and you confirm the import on your Deck.
- It takes definitions only. The download is capped at a definition's size and
  must be a valid definition, or it's deleted, so it can't be used to download
  games.

## Unpacking a zip

Add the zip the way you'd add any game. When nothing can open it as it is, as
with an Xbox 360 title or a zipped disc, its row in **Add games** is unticked
and has an **Unpack** button where the pencil would be. Otherwise it's an
ordinary row, and **Unpack instead** on the game's page takes it apart.

Both are offered because both can be right. RetroArch reads a zip directly, so
a zipped SNES ROM can be added as it is. Standalone emulators mostly can't: Xenia refuses one outright, and a zip
holding a `.cue` and its `.bin` files has to come apart before any of it works.

Pressing it extracts the contents **flat into your transfer folder**, next to
the zip, ignoring whatever folders the archive named them in. Xbox Live Arcade
titles need this: they arrive as a single file buried under
`58410954/000D0000/`, and the rest of DeckyEmu only acts on files sitting
directly in the transfer folder.

What comes out takes the zip's place in **Add games**, checked like any other
file, so you carry on adding rather than going back to a list. Several files
get a row each, except a disc's tracks, which go with its `.cue` as one game.

A single file with no extension is named after the zip. An XBLA container is
called something like `DA78E477AA5E31A7D01AE8F84109FD4BF89E49E858`, which is no
use in a list and no use to the artwork search either. A file that already has
an extension keeps its own name, since that's one somebody chose.

A few limits:

- Only zips in your transfer folder. That's the one folder DeckyEmu unpacks
  archives into, so a zip on an SD card is left alone and has no button.
- Nothing is overwritten. If a name is already taken, or two files inside the
  zip would come out with the same name, the whole thing is refused and says why.
  These arrived over your network and there's no undo in Game Mode.
- Only `.zip`. Nothing on a stock SteamOS reads `.7z` or `.rar`, so those get
  no button, where it would only fail.

The zip is deleted once its contents are out, the same way importing a
definition consumes it and adding a ROM files it under its system: whatever uses
a file in the transfer folder takes it out. The zip is deleted only after a
clean extraction. If anything goes wrong, it stays where it was.

## Unpacking a Switch .nsz

An `.nsz` is a Switch package compressed to save space, and Ryujinx can't open
one.

Its row in **Add games** has an **Unpack** button, which writes the `.nsp`
into your transfer folder with a progress bar. The row then becomes the `.nsp`,
ticked and with its emulator, like any other game.

It takes seconds: a 577 MB `.nsz` became its 1.34 GB `.nsp`
in under five seconds on a Deck. No keys are involved. An `.nsz` carries what it
needs to be put back together, and every part is checked against the original
before the `.nsz` is deleted, so what you get is the file it was made from, bit
for bit.

> It needs room for the `.nsp`. With room for both files, your `.nsz` is left
> untouched until the `.nsp` has been checked. With room only for the `.nsp`,
> the `.nsz` is used up as it's read, so the most space it takes is the `.nsp`
> alone. If that unpack fails, you have to send the `.nsz` again.

Updates and DLC sent as `.nsz` need no step of their own. They're unpacked as
they install. See [Switch updates and DLC](library.md#switch-updates-and-dlc).

## Where a ROM ends up

Whether your ROM gets moved when you add it, and whether it gets deleted when
you remove the game, both depend on one thing: where the file was when you
picked it.

A file in the `transfer/` inbox is moved into `~/deckyemu/roms/<system>/`. The
system comes from the core or emulator you chose, because the extension alone
can't say: an `.iso` could be GameCube, PS2, PSP or Xbox. The
move happens before the launcher is written, so nothing is ever left pointing at
the old path.

It moves the whole game or none of it. Companion files are found by name
(`Game.cue` next to `Game.bin`) and by reading playlists, since a `.cue`, `.m3u`
or `.gdi` names files that don't share its name. If a disc a playlist expects is
missing, nothing moves, so you never get a filed game that won't start.

Send the same ROM twice and the second copy is recognised as identical and
discarded, with your game pointed at the one already filed. A *different* dump
of the same name is never overwritten; it stays in the inbox and the row says
so.

A file anywhere else stays exactly where it is, whether on an SD card, in your
home folder, in a library another tool laid out or in a subfolder of
`transfer/`. The launcher points at it in place.

That decides what removing a game can delete:

| Where the ROM is | Moved when added | Deleted when the game is removed |
| --- | --- | --- |
| `transfer/` | Yes, into `roms/<system>/` | Yes |
| `roms/<system>/` | Already filed | Yes |
| `roms/` itself | No | No |
| SD card, home, anywhere else | No | No |

Only ROMs sitting one level under `~/deckyemu/roms` count as DeckyEmu's, which
is exactly the set it put there. For anything else, removing a game says
the file isn't DeckyEmu's to delete. See also
[removing everything](library.md#removing-everything).
