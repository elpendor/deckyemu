# Your library

Everything about the games you've added: starting them, editing them, romhacks
and DLC, how they get grouped in Steam, and fixing things that have drifted out
of sync.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

## Starting a game

Press play on any row in **Added games**. The panel closes and the game starts.

Steam starts the game, so gamescope, Steam Input and the overlay work exactly as
they do when you launch from your library.

A multi-disc game is one entry, and most swap discs on their own. If
yours doesn't, press <kbd>Select</kbd> + <kbd>Start</kbd> in game and look for **Change Disc**.
More on [multi-disc games](getting-started.md#multi-disc-games).

### Game icons

Every game you add gets an icon, the small picture next to its name in your
library list. If the artwork lookup found one on SteamGridDB, you get that.
Otherwise you get a plain gamepad tile.

To replace the plain tiles with real icons:

1. Go to the **Library** tab.
2. Press **Get real icons for these games**.

It looks each game up in turn, which takes a moment per game. The button only
appears while at least one game is still on the plain tile.

For a single game, open its editor and press **Choose the right game** instead.

### The game's page in Steam

![A game added from a ROM, open on its own page in the Steam library, with hero
artwork, a logo and a Play button.](images/its-page-in-steam.jpg)

Press the ⓘ button next to play. That opens Steam's own page for the game, with
the artwork, your play time, and the per-game controller and performance
settings. The panel closes first so it doesn't cover the page.

### Starting a game while another one is running

Steam normally warns you before launching a second game, but not for non-Steam
shortcuts, so DeckyEmu shows the warning itself.

Start one of these while another game is running and you'll see a quick flicker
back to where you were, then:

> **You are currently running *Some Game*.** It is not recommended to run
> multiple games simultaneously as it can impact performance. How would you like
> to proceed?

You get Steam's own three choices: close the running game and launch this one,
launch anyway, or cancel. Nothing starts until you pick.

> The flicker is normal. Nothing can stop a launch once Steam has started it, so
> the game's launcher script stops it instead, and that brief trip back to the
> library is the launcher stopping.

If the check itself goes wrong, the game just launches.

### My game won't start and nothing happens

A shortcut stays in your library after the files behind it are gone, usually
because an SD card didn't mount or you uninstalled an emulator. The launcher checks
both before it starts anything and tells you which one is missing:

- **The game file is not there.** Reinsert your SD card and try again. If the
  file is gone for good, remove the game and add it again.
- **The emulator is not installed.** The message names it. Open the
  **Emulators** tab and install it. Your saves and settings are still there.
  For a RetroArch game it names the *core*, since that's the part that goes
  missing.

![The Added games list, grouped by system, with play, details, edit and remove
buttons on each row.](images/added-games.jpg)

Every row shows the game's artwork, or a plain controller icon if none was
found, so the titles line up.

### Where the game's name comes from

Adding a game looks the name up before falling back on the filename. In order:

1. **libretro**, if it recognises the ROM.
2. **SteamGridDB**, if it identified the game while grabbing artwork.
3. **The filename**, tidied up. That's how `Some Game, The (USA) (Rev 1)
   Decrypted` becomes *Some Game, The Decrypted*.

When the name is a guess, the panel tells you which of the three produced it,
and you can edit it right there.

> Check the name before you press Add. SteamGridDB sometimes answers with a
> different game in the same series, and a wrong name is harder to spot later
> than a wrong picture.

### Grouped, or one tab per system

By default your games are grouped under their system in one long list. For a
tab per system, press the button at the top right of **Added games**, or turn on
**Settings → Library → One tab per system**. Move between tabs with
<kbd>L1</kbd> and <kbd>R1</kbd>; past the last tab is the first again.

A few games across many systems read better grouped. Many games on a few
systems read better in tabs, where a
system is one bumper press away. The tab you were last on is remembered until
DeckyEmu restarts.

## Editing a game

Press the pencil on any row in **Added games**. Your game keeps its Steam entry,
so its playtime and its place in a collection stay.

You can also get there from the game's own page in Big Picture: open the cog
menu and pick **DeckyEmu → Edit**.

The editor has three tabs, switched with the bumpers:

| Tab | What's in it |
| --- | --- |
| **Game** | Name, artwork, ROM file |
| **Emulator** | Core or emulator, system, launch options, fixes |
| **Add-ons** | ROM hacks, updates and DLC |

**Save**, **Save and test** and **Close** sit under all three. Save covers every
tab except Add-ons, whose changes apply right away.

What each field does:

- **Name**: renaming moves the launcher, since its filename includes the title.
- **ROM file**: point the entry at a moved file, an SD card, or a better dump.
  A file the core can't read is refused.
- **ROM hacks**: patch files, for RetroArch games only.
  [More below](#rom-hacks-and-translations).
- **Updates and DLC**: for Switch games on Ryujinx.
  [More below](#switch-updates-and-dlc).
- **Core or emulator**: changing this can change the system, and the platform
  label and the collection change with it. It's the same list as when adding a
  game, so an emulator that would play it but isn't installed is there too,
  marked *installs when you add*. Pick it and **Save** installs it first.
- **System**: for cores that cover more than one, which is most of them. It
  decides the shelf your game sits on, the folder its ROM goes in, and where its
  cover comes from. Change it to move a game off the wrong shelf, then run
  **Look up name and artwork again**, because the old cover came from the old
  system.
- **Name and artwork**: press **Choose the right game** when the automatic
  match got it wrong. It sets the name as well as the cover, unless you've
  written your own name. Artwork changes right away. A name change waits for Save.
  This also sets the game's icon.
- **Launch options**: override the global fullscreen or notification setting
  for one game, and add extra arguments. They're added on the end, because
  several argument templates finish with the ROM path. Leave an override on
  *follow the global setting* and it still picks up later changes.
- **Save and test**: launches the game through Steam. It saves first, since the
  launcher on disk is what Steam runs.

### ROM hacks and translations

A ROM hack comes as a *patch*: a small `.ips`, `.bps` or `.ups` file that
describes the difference from the original ROM.

To install one:

1. Send the patch to your Deck the same way you send a game.
2. Press **Install** on its row in the transfer list.
3. Pick which game it's for. Patches don't say, so you're asked. Your RetroArch
   games are listed, with the ones named in the patch's filename first.

If you already added the game, you can also open it in the editor and press
**Install a patch**. Either way the file comes out of your transfer folder.

> Your ROM file is never changed. RetroArch applies patches while the game
> loads, from files next to the ROM. DeckyEmu keeps its own copy of every
> patch, so you can switch one off without losing it.

Each patch on the list has a switch and a bin. The switch turns it on and off,
the bin deletes it. Both take effect right away, with no need to save.

You can have several patches on at once. The order on the list is the order
RetroArch applies them, which decides who wins when two hacks change the same
bytes. New patches go on the end.

Anything that isn't an IPS, BPS or UPS is refused, which catches the two usual
mistakes: picking the ROM instead of the patch, and a browser that renamed your
download.

Two things this can't do:

- Other emulators don't get a patch list, because only RetroArch reads patch
  files as it loads a game.
- Disc games might ignore patches. RetroArch patches games it loads into
  memory, and disc images are usually read straight from the file. You'll get a
  warning, not a refusal, because it depends on the core. Zipped ROMs are
  fine.

A patch you put next to a ROM yourself is picked up the first time you open the
editor.

Removing the game deletes its patches too, both DeckyEmu's copies and the files
next to your ROM.

### Switch updates and DLC

Updates and DLC come as their own `.nsp` or `.nsz` files, and each one says
which game it belongs to, so there's nothing for you to pick.

Send one over and its row in the transfer list reads *Update v2.0.2 for* your
game, with an **Install** button. If you haven't added that game yet, pressing
**Install** tells you so.

To send a game with its updates, send them together, then add the game. Its
updates and DLC are installed into it as it's added, and an `.nsz` is unpacked
first. With **Add all…** they're listed under **Other files** too, each with its
own **Install**.

From the editor, press **Install an update or DLC**. Installing takes the file
out of your transfer folder. A file picked from anywhere else is copied, so yours
stays where it is.

DeckyEmu reads the package to see what it is. An update for a different game,
a DLC for a different game, or a whole game picked by mistake are all refused
before anything moves. This needs no keys.

Also:

- The newest update is the one used. Keeping older ones does no harm, and
  deleting the newest makes the one before it current.
- Every DLC is on. Each row has a bin to delete that file.
- Removing the game removes these too.
- This is for Ryujinx only, for now. A game dumped with its update and DLC already
  merged into one file doesn't need any of this.

## Setting variables for every launch

A script in `~/deckyemu/env.d/*.sh` is read just before an emulator starts, in
name order.

This lets another tool, or a file you write yourself, set an environment
variable without touching a shortcut's launch options, which two plugins can't
share.

A mistake in one file loses that file's variables, and the game still starts.

For flatpak emulators, Vulkan layer variables (`LSFGVK_*`, `MAKO_*` and their
off switches) are carried into the sandbox too, which `flatpak run` doesn't do
by itself.

## Collections

Your added games are filed into a Steam collection so you can find them in Big
Picture. It's called `DeckyEmu` unless you rename it.

**One collection per system** is on by default, so every system gets its own
shelf. Turn it off and they all share one.

Pick how the shelves are named:

| Format | You get |
| --- | --- |
| `[{name}] {platform}` (default) | `[DeckyEmu] SNES` |
| `{platform}` | `SNES` |
| `{name}: {platform}` | `DeckyEmu: SNES` |
| `{name} · {platform}` | `DeckyEmu · SNES` |
| `{name} - {platform}` | `DeckyEmu - SNES` |
| `{platform} ({name})` | `SNES (DeckyEmu)` |
| `{name}\n{platform}` | two lines, though Steam shows collection titles on one line, so expect a space |

Which system a game counts as comes from the **System** row in the pencil's
dialog on **Add games**.
It starts on whatever the file says: a `.md` is a Mega Drive cartridge no matter
what else its core reads. When the file doesn't say, because a `.cue` or an `.iso`
names a medium and not a system, you get the core's first system, or the platform picked
on the upload page, and the row is there for you to fix it before adding.

> Games added before that row existed got their system from whichever
> system's cover art matched the filename first. If one of yours is on a shelf
> you didn't expect, edit it and change **System**.

Platform names are short by default: `SNES`, not `Super Nintendo Entertainment
System`, which is 46 characters of shelf header. Systems that aren't listed just
lose the manufacturer prefix (`Acme - Wonder Machine` → `Wonder Machine`).

When you rename the collection or toggle per-system shelves, your existing games
move too. Updating DeckyEmu keeps the layout your games were filed under, so it
never shuffles them. Old collections get
deleted once they're empty, never while they still hold games you dragged in by
hand.

## Fixing entries that have drifted

Press **Check for orphaned entries** on the Library tab. It reports everything
out of sync:

- A ROM or launcher that's gone.
- A record whose Steam shortcut you deleted.
- Launcher scripts nothing points at.
- Games left over from a previous install under a different plugin name.

It checks the other direction too, reading Steam's own `shortcuts.vdf` for
shortcuts DeckyEmu doesn't have records for:

| | |
| --- | --- |
| **Cannot start** | The launcher script is gone, so the entry does nothing. Removing it is all you can do |
| **Duplicate** | A tracked game already runs this launcher, so it shows up twice in Steam. Remove it and you keep the tracked copy |
| **Untracked** | It still plays, but DeckyEmu has no record of it, so you can't edit or remove it from here |

> A shortcut counts as DeckyEmu's when its executable is one of DeckyEmu's
> launcher scripts, never by its name. Two shortcuts can share a title where one
> of them is a real Steam game.

Collections are checked three ways as well: games **missing** from their shelf,
games still on a shelf they've **left**, and shelves left **empty**. A game
recorded as filed might not be there, because the collection was deleted in
Steam or filing it failed at the time.

Every fix asks first, and lists exactly what it will touch (games, shortcuts,
files or collections), one to a line. The list rebuilds after each fix.

When the check finds anything, the Quick Access panel says so and offers the
fix. You wouldn't spot these in your library: an entry whose launcher was
deleted looks like an ordinary game that does nothing.

A previous install that turns up can be discarded instead of adopted. Games
with no surviving shortcut aren't offered for adoption at all, and discarding
only deletes the old record. The launcher scripts stay, because any shortcut
that still works runs through them.

Forgetting a record also pulls the game out of its collection, and deletes that
collection once it's empty.

## Removing everything

**Delete all DeckyEmu games and their files** sits at the bottom of the Library tab.
It undoes everything DeckyEmu added: every shortcut, every launcher script,
and any collection it made that ends up empty.

> **Warning:** this also deletes the games DeckyEmu put on your Deck: ROMs
> filed under a system, and games unpacked into an emulator. [Make an
> archive](backup.md#making-an-archive) first. ROMs you keep somewhere of your
> own are left alone.

Collections are only deleted once they're empty, so one holding games you
dragged in by hand stays. Shelves left empty by anything else, such as a
shortcut you deleted in Steam or an earlier reset, are removed at the end.

It takes a while, and tells you what it's deleting as it goes.
