# Getting started with DeckyEmu

This page goes from a fresh install to a running game, in order, and nothing on
it needs Desktop Mode or a keyboard. It also says what to do when a step
doesn't work. The other pages are reference, one per subject.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

## Before you start

Open the Quick Access panel (the **…** button) and pick **DeckyEmu**'s tab, the
gamepad icon. Under anything that needs you first, such as **Switch to Game
Mode** on a PC, a line tells you where you stand:

| It says | What it means |
| --- | --- |
| **Setup needed** | Nothing can run a game yet. Start at step 2 |
| **Ready to use** | You have at least one core or emulator available |

Underneath, a button reading **Set up emulators** or **Settings** opens the
settings page, which holds everything you set once. The panel itself is kept
small because you use it while playing.

You don't need RetroArch, a core or an emulator installed beforehand. You can
install all three from here.

## 1. Get a game onto the Deck

If your ROMs are already on the device or on an SD card, skip this step. The
picker in step 3 can reach them where they are.

Otherwise, press **Send from a phone or PC** under **Add a game**. Your
Deck starts a small web server on your local network and shows you two ways in:

- Scan the QR code with your phone. It carries the full address, so you go
  straight to the upload page.
- On a laptop or desktop, type the short address, then enter the six-digit
  code. That saves typing a 22-character token on a computer that can't scan a
  QR code.

Pick your files on that device and they upload. Each one shows a progress bar
as it arrives, and a **Cancel** for anything you started by mistake.

Also:

- You can close the dialog. Transfers keep going, and a **Receiving files** row
  appears in the Quick Access panel with a **Show transfer** button.
- The server stops when you close the dialog, after 30 minutes idle, and when
  DeckyEmu unloads.
- BIOS files and keys go the same way. DeckyEmu recognises them by name and
  offers them to the emulator that needs them (see
  [step 2](#2-get-something-to-run-it)). xemu's two files are the exception:
  they are told apart by size, so send those from their own row in xemu's
  **BIOS and firmware** (the chip button on its row).
- For a multi-disc or `.cue`/`.bin` game, send every file. DeckyEmu won't file
  a game until all its files are there.

Everything lands in `~/deckyemu/transfer`. Each file you receive gets an **Add**
button that takes you to step 3 with the name and artwork already filled in.

### Skipping the code next time

By default your address, token and six-digit code are new every session, so a
saved link stops working the next day and you type the code each time.

Set **Trusted devices** to keep the address, and it stays the same. Your laptop
or phone can bookmark the upload page and come back to it with no address or
code to type. If you send games often, this saves the most time.

> A kept address turns a bookmark into a standing key that works whenever the
> server is running. That suits your own laptop, and doesn't suit a house guest
> who scanned the QR code once, so it is off by default.

While it's on, **Reset link** appears and invalidates every bookmark at once.
There is no list of devices to remove one by one, because the link itself is
the credential. You can't reset it during a transfer, so an upload is never
cut off halfway.

## 2. Get something to run it

There are three routes, and you can use all of them. Which one you want depends
on the game.

### RetroArch and cores, for most retro systems

1. Open **Settings → RetroArch**.
2. Press **Install RetroArch** if it isn't installed. It installs from Flathub
   for your user only, so nothing asks for a password.
3. Under **Install cores**, pick a system and pick a core.

Cores come from libretro's own buildbot, the same source RetroArch's Core
Downloader uses.

> You don't have to work out which core you need. In step 3, a ROM that nothing
> installed can run says *Installs the ‹core› core on Add*, and the pencil lists
> the cores that could. Once one is installed, the row is a game like any other.

### Standalone emulators, for the bigger consoles

Open **Settings → Emulators** for the systems RetroArch doesn't cover: GameCube
and Wii, PlayStation 1 through 4, PSP, PS Vita, Switch, Wii U, 3DS and original
Xbox.

Press install on one and DeckyEmu downloads and sets it up, with the system it
plays, the file types it accepts and its launch arguments filled in.

Two things to expect:

- Some systems need BIOS files, keys or firmware before a game will play. Those
  are yours to dump, and DeckyEmu never downloads them. You're told which ones
  before the download starts, and the emulator's row then lists them, with a
  warning on each one still missing. Send those files the same way as a ROM,
  open the row's **BIOS and firmware** and press **Install**.
- DeckyEmu writes controller bindings and turns on fullscreen, because several
  of these emulators ship bound to a keyboard and start in a window.

If an emulator isn't in the list, see
[emulator definitions](emulator-definitions.md).

### Native ports, for a handful of specific games

Open **Settings → Ports**. A few games have been rebuilt to run on the Deck
directly, with no emulator, and DeckyEmu ships nine of these ports.

Each row names the game it plays, so you know what to supply. You still need
your own dump of that game, and the port builds its own copy of the assets from
it the first time it runs.

Install one the same way as an emulator. In step 3 it then runs the one file it
recognises, that game's, so there is nothing to choose.
[More on ports](emulators.md#native-ports).

## 3. Add the game to Steam

Every way in leads to the same screen, **Add games**, for one file or fifty:

- **Add** on a file in the transfer dialog, or **Add all…** for everything
  there.
- **Choose a file on this Deck** under **Add a game** in the Quick Access panel,
  for a game already on your Deck. The picker opens on your home folder the
  first time, and after that wherever you last picked a file.

DeckyEmu checks each file and gives it a row: its name, the file it came from,
its cover, its system and what will run it. Games it's sure of sit under
**Ready**. Anything worth a look sits under **Check these**, with a line saying
why. Untick what you don't want and press **Add**. Each game gets its shortcut,
its artwork and a place in a collection, so you can find it among your other
non-Steam shortcuts.

The pencil on a row turns the dialog to that game's page. The page shows the
name in Steam and one line for each choice you can make. Pressing a line shows
that choice in its place, and **Back** (or <kbd class="face">B</kbd>) steps back out, first to the page
and then to the list. Nothing opens on top. The lines are:

- **Name in Steam**, at the top. When the name is a guess, the line under it
  says where it came from.
- **Game**, the game the file was matched to. It lists the closest matches with
  a search box. Picking one sets the cover, and the name too unless you typed
  your own. Title matching is fuzzy, and a wrong cover is easier to fix here
  than later.
- **Emulator**, for this game alone. A native port that plays this exact
  game comes first, then the emulators for the game's system. Ones that
  aren't installed yet sit in the same order, marked *installs when you add*.
  Pick one and the row says *Installs ‹emulator› on Add*, and **Add** installs
  it before adding the game. The game's system is what the file itself says
  (a GameCube, Wii or Xbox disc does) or the folder it's in. When nothing says, every
  emulator that opens the file type is listed. **Include emulators for other
  systems** lists everything installed, for a file taken as the wrong system.
  A package has no such line, because it names its own emulator.
- **System**, when the emulator covers more than one. It starts on what the
  file says it is, and it decides which shelf the game goes on and where its
  cover comes from.
- **Discs**, for a set of discs: one game, or each disc on its own.
- Every warning in full: a game already in your library, a dump that won't
  boot, a missing BIOS.

Some files need a step before they are a game, and their row says what **Add**
will do first: unpack a zip that nothing can open as it is, install a core when
none you have runs it, or install a package and the emulator it goes into. The
pencil has a button to do it now instead.

The game is now in Steam and launches like any other. Steam starts it, so
gamescope, Steam Input and the overlay all work as usual.

A multi-disc game's discs are one row. See
[multi-disc games](#multi-disc-games).

### PlayStation and Vita packages

A `.pkg` isn't a game yet. Its row already has its name and cover, looked up
before anything installs, and says *Installs into ‹emulator› on Add*. **Add**
unpacks it with a progress bar, then carries on from whatever came out. You
never need the product code or the executable's location. When the emulator it
goes into isn't installed, the row says so, and **Add** installs that first and
carries on.

RPCS3 and Vita3K unpack packages themselves. shadPS4 can't, so the first PS4
`.pkg` you add downloads a small tool to do it. See
[Unpacking a PS4 package](emulators.md#unpacking-a-ps4-package).

A Vita package needs its licence key, a `.zrif` or a `.txt` holding one, sent
with it under any name. DeckyEmu matches each key to its package by the game it
unlocks, so a key for another game is never used. Before anything installs, the
row says *key matched* or names what's missing.

Firmware works the same way on every system. What DeckyEmu can download itself
(the Vita's and the PS3's, from Sony) downloads as the game is added, and the
row says so. What only you can supply, like a PS2 BIOS or Switch keys, is named
on the row, for you to send from the transfer page. The game is added anyway,
and many run without it. If no game can start without the file, as with Switch
keys or a PS2 BIOS, the game moves to *Check these* with a warning. It stays
ticked, because DeckyEmu finds these files by name, and a file you set up under
another name looks missing. Where a BIOS comes one per region, only the game's
own region is named.

If a BIOS or key DeckyEmu installed goes missing later, for example deleted
or left behind when an emulator's folder was copied, the panel says which file
and how many games it stops. A game that needs it doesn't start; it says
which file is gone and offers **Open Emulators** (or **Open RetroArch**) and
**Start anyway**, for a file you put there yourself under another name.

Games that RPCS3, shadPS4 or Vita3K have already installed are listed under
**Add a game** too.

## Everyday tasks

| You want to | Where |
| --- | --- |
| See what you've added | **Added games (n)** in the Quick Access panel |
| Start a game without leaving the panel | The play button on its row in **Added games** |
| Rename a game, or change its core, system or artwork | The pencil on its row, or the cog on the game's own page → **DeckyEmu → Edit** |
| Remove a game | The bin on its row, or **DeckyEmu → Remove** on its page. **This deletes the ROM** if DeckyEmu filed it |
| Move a game to the right system | Edit it and change **System**. Saving moves it to that system's collection |
| Update an emulator, or go back to an earlier build | **Settings → Emulators**, the branch button on its row |
| Update RetroArch, or go back | **Settings → RetroArch → RetroArch version** |
| Change how games are grouped | **Settings → Collections** |
| Improve artwork, or add game descriptions | **Settings → Metadata**, which sets up SteamGridDB and IGDB |
| Turn on achievements | **Settings → RetroArch → Achievements** |
| Stop RetroArch's on-screen messages | **Settings → RetroArch → Launching** |
| Reach RetroArch's menu with a controller | **Settings → RetroArch → Launching** |
| Update DeckyEmu | **Settings → Updates** |
| Find entries that drifted out of sync | **Settings → Library** |
| Change disc in a multi-disc game | <kbd>Select</kbd> + <kbd>Start</kbd> in game, if it hasn't switched by itself |

Editing a game keeps its Steam entry, so its playtime and its place in a
collection stay.

### Multi-disc games

A set's discs are one row, named for the game and the discs you have
(*… · Discs 1–2*), reading *2 discs as one game*. You get one entry in your
library, with every disc filed into one folder. The pencil has a **Discs**
choice for adding each disc on its own instead, or **this disc only**, which
leaves the other discs in the transfer folder.

The transfer list shows a set as one row too, with every file a press away.

A disc whose tracks aren't all there comes in unticked and names what's
missing, so a `.cue` sent without its `.bin` doesn't become a game that can't
start. A disc sent as a zip is unpacked on **Add** first, because RetroArch
takes only the one file it opens out of an archive.

A disc that turns up later joins the game you already added. Send it, and its
row reads *disc 2 of ‹game›* and offers **Add to game** in place of **Add**,
both in the transfer dialog and under **Other files** in **Add games**.
Pressing it asks once, then files the disc with the others, extends the
playlist and repoints the shortcut. The game keeps its entry, its play time and
its controller layout. Answer *Its own entry* to add the disc separately.

What runs the game decides the rest:

| Runs it | Shortcut starts | Changing disc |
| --- | --- | --- |
| A libretro core that reads playlists | the playlist | By itself. Otherwise <kbd>Select</kbd> + <kbd>Start</kbd> → **Disc Control** |
| DuckStation | the playlist | By itself. Otherwise <kbd>Select</kbd> + <kbd>Start</kbd> → **Change Disc** |
| Dolphin | the playlist | By itself only. Its own *Change Disc* opens a file browser no controller can drive |
| PCSX2 | the **first disc** | <kbd>Select</kbd> + <kbd>Start</kbd> → **Change Disc**, which finds disc 2 next to disc 1 |
| Xenia | the **first disc** | By itself. A split game asks for its next disc and gets it from the folder |

Every row is one library entry with its discs kept together. PCSX2 and Xenia
can't read a playlist, so their shortcut starts a disc, and keeping the rest in
the same folder is how they reach the others.

On Xbox 360, a game split across discs asks the console for the next one and
Xenia serves it from the folder, so there's nothing to press.

> Not every Xbox 360 set is split that way. On some, disc 1 is the whole game
> and disc 2 holds extra content that deserves its own entry. Pick **Each disc
> on its own** for those.

An emulator that can neither read a playlist nor change disc itself gets one
entry per disc, and the row says so, because a single entry would be stuck on
disc 1.

PlayStation 3 has no multi-disc games.

<kbd>Select</kbd> + <kbd>Start</kbd> is the same combo everywhere it works, including
[RetroArch's own menu](retroarch.md#getting-into-retroarchs-menu).

DeckyEmu recognises discs by their filenames, because the disc number isn't
inside the file. Every emulation tool works this way.

| Recognised | Not recognised |
| --- | --- |
| `Game (Disc 1).cue` | `Game Disc 1.cue` (the marker has to be in brackets) |
| `Game (Disc 1 of 2).chd` | `Game d1.cue` |
| `Game [Disk 1].cue` | `Game - Disc 1.cue` |
| `Game (CD 1).bin` | |
| `Game (Disc 1) (Rev 1).cue` | |

Other names aren't recognised. **Add a disc** on the game's page lets you
choose the rest by hand, from the same folder. Everything except the disc
number has to match exactly, so `Game` and `Game 2` are never merged, and a
set missing a disc isn't offered at all.

DeckyEmu warns about three layouts:

| What you picked | What it says |
| --- | --- |
| A disc whose other discs are in folders of their own, as a Redump download arrives | Send every disc's files together. They arrive in one folder, and that's enough |
| A `.bin` whose `.cue` never arrived | Send the `.cue` too. Without it the audio track is invisible and the game may not start |
| One `.bin` track of a disc | Pick the `.cue` that names it. Tracks aren't discs, even though they're usually numbered like them |

## When something does not work

| Symptom | Likely cause |
| --- | --- |
| The panel says the backend is not responding | DeckyEmu restarts when its files change, and calls made at that moment are dropped. Press **Try again**. This is expected right after an update |
| No cores are offered for a ROM | Nothing installed handles that file type. Its row says *Installs the ‹core› core on Add*, or *Installs ‹emulator› on Add* when a native port plays that very game (or an emulator plays it and no core would), and **Add** installs it |
| A core is installed but a ROM still matches nothing | The core may be missing its `.info` file, so nothing knows what it plays. Reinstall it from **Install cores** |
| An emulator says "installed, but not set up for adding games yet" | Something other than DeckyEmu installed it, so nothing knows what it plays. Press the chain-link button on its row to register it |
| A game launches the emulator but no game | Its launch arguments are wrong. Edit them with the pencil on the emulator's row |
| A game starts in a window | The emulator's fullscreen switch is wrong, or the emulator uses a setting for fullscreen and not a flag |
| An emulator closes immediately | For an AppImage you supplied yourself, the execute bit is usually missing. Saving it again in the editor fixes that |
| A game worked and stopped after an emulator update | Open that emulator's version dialog and pick an earlier build. Choosing one also holds it, so nothing moves it back |
| An emulator you held updated anyway | The hold was released, or it isn't the one you held. A held row says *held* under its name |
| A game won't boot and the system needs firmware | Check the emulator's row on the Emulators tab for a warning. A file DeckyEmu installed that has since gone is named in the panel and when the game starts; one it never installed looks exactly like a game failing |
| A bookmarked transfer link stopped working | Either **Trusted devices** is set to a new link each session, or **Reset link** was pressed |
| A ROM stayed in `transfer/` after adding | Something was missing or in the way: a disc the playlist names, or a different dump of the same name already filed |
| The cover or the name is wrong | The pencil on its row in **Add games**, then pick the right match; or the pencil on an added game |
| A game is on the wrong system's shelf, with that system's cover | Its core covers several systems and you added it before the **System** row existed. Edit it, set **System**, and look the artwork up again |
| A game opens with the sticks moving a pointer and no buttons | Steam picks a layout by the game's *name*, so a title it recognises can arrive with a browser layout. Games added now get a gamepad layout pinned. For an older one, open its controller settings and pick **Gamepad With Joystick Trackpad** |
| A collection is left holding nothing | **Settings → Collections** tidies stale ones |
| A game you removed is still in Steam | **Settings → Library** finds entries that drifted apart and offers a fix for each |

For anything not listed here, look in DeckyEmu's log:

```
~/.local/share/deckyemu/logs/
```

## Where your files are

Everything DeckyEmu puts on your device that's yours to keep is under
`~/deckyemu`, and uninstalling DeckyEmu leaves all of it.

| Folder | What's in it |
| --- | --- |
| `transfer/` | Your inbox. Everything sent from another device lands here |
| `roms/` | Your library. ROMs move to `roms/<system>/` when you add the game |
| `emulators/` | Emulators installed here that aren't Flatpaks |
| `firmware/` | BIOS files, keys and firmware you supplied |

> A ROM sent through a transfer is *moved* into your library when you add its
> game. A ROM you picked from anywhere else (an SD card, your home folder, an
> existing library) stays exactly where it is. That also decides what removing
> a game can delete: only ROMs DeckyEmu filed itself. Details are under
> [where a ROM ends up](transfers.md#where-a-rom-ends-up).
