# Standalone emulators

The one-press catalog, moving between published builds, and registering an
emulator yourself.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

## Installing an emulator

![The Emulators tab, listing the installed emulators with each one's system and
source, and a tick beside each BIOS or key file in place.](images/installing-an-emulator.jpg)

The **Emulators** tab lists the emulators you have installed. **Install an
emulator** at the top opens the rest: emulators for the systems RetroArch doesn't
cover. Press install on one and DeckyEmu downloads and sets it up, with the
system, the file types it accepts and its launch arguments filled in.

A build from GitHub still installs when GitHub's hourly limit for your network
has run out: DeckyEmu reads the release from GitHub's website instead.

Each row says the system, where the build comes from, and whether an update is
waiting. Its last line lists the files only you can supply, with a tick for each
one in place and a warning for each one missing.

| Emulator | System | Installed from |
| --- | --- | --- |
| Dolphin | GameCube, Wii | Flathub: [`org.DolphinEmu.dolphin-emu`](https://flathub.org/apps/org.DolphinEmu.dolphin-emu) |
| PCSX2 | PlayStation 2 | Flathub: [`net.pcsx2.PCSX2`](https://flathub.org/apps/net.pcsx2.PCSX2) |
| RPCS3 | PlayStation 3 | GitHub: [`RPCS3/rpcs3-binaries-linux`](https://github.com/RPCS3/rpcs3-binaries-linux) |
| shadPS4 | PlayStation 4 | Flathub: [`net.shadps4.shadPS4`](https://flathub.org/apps/net.shadps4.shadPS4) |
| DuckStation | PlayStation 1 | Flathub: [`org.duckstation.DuckStation`](https://flathub.org/apps/org.duckstation.DuckStation) |
| PPSSPP | PSP | Flathub: [`org.ppsspp.PPSSPP`](https://flathub.org/apps/org.ppsspp.PPSSPP) |
| Vita3K | PS Vita | GitHub: [`Vita3K/Vita3K-builds`](https://github.com/Vita3K/Vita3K-builds) |
| Ryujinx | Switch | Flathub: [`io.github.ryubing.Ryujinx`](https://flathub.org/apps/io.github.ryubing.Ryujinx) |
| Cemu | Wii U | Flathub: [`info.cemu.Cemu`](https://flathub.org/apps/info.cemu.Cemu) |
| Azahar | 3DS | GitHub: [`azahar-emu/azahar`](https://github.com/azahar-emu/azahar) |
| xemu | Xbox | Flathub: [`app.xemu.xemu`](https://flathub.org/apps/app.xemu.xemu) |
| Xenia Canary | Xbox 360 | GitHub: [`xenia-canary/xenia-canary`](https://github.com/xenia-canary/xenia-canary) |
| Supermodel | Sega Model 3 arcade | Flathub: [`com.supermodel3.Supermodel`](https://flathub.org/apps/com.supermodel3.Supermodel) |
| BigPEmu | Atari Jaguar | Direct: [`www.richwhitehouse.com/jaguar`](https://www.richwhitehouse.com/jaguar/) |

> None of these are mirrors or repacks. The application id or repository above
> is where the build comes from, and each link goes to the publisher's own page.
> DeckyEmu downloads what those projects publish and fills in the system, file
> types and launch arguments.

Most come from Flathub and install for your user, so nothing asks for a
password. RPCS3, Azahar, Vita3K and Xenia Canary publish no Flatpak and get
downloaded from their own releases into `~/deckyemu/emulators`. The panel shows
the source in brackets after the name, because the two behave differently when
something goes wrong, and only one has builds you can move between.

### The one marked (Direct)

BigPEmu plays the Atari Jaguar. It's the only good option for that system:
some games don't run at all on RetroArch's Virtual Jaguar core.

It plays Jaguar CD games too. A Jaguar CD arrives as a `.cue` with `.bin`
tracks, the same as a PlayStation or Mega-CD disc, so DeckyEmu reads the disc's
boot track to tell them apart, even inside a zip, and suggests BigPEmu.

BigPEmu ties each Jaguar port to one controller. If port one is tied to a pad
games can't see (one BigPEmu met before Steam Input was on, say), DeckyEmu
clears the controller bindings so BigPEmu binds Steam's pad to port one again
at the next start. Keyboard bindings, and a port one already on Steam's pad,
are left as they are.

Its author publishes no flatpak and uses no release page, so DeckyEmu reads
the same update feed BigPEmu's own **Check for Updates** reads, and downloads
the build that feed names.

That feed states a checksum for the file, so this is the one download here that
DeckyEmu can check against a checksum from the publisher.

You can move between builds as with the others. The list of builds comes from
the release notes inside the build itself, which name every version back
to 1.00. Going back to one needs no network beyond the download, and each build
is checked to be still published before you're offered it.

> An older build can't be checked against a checksum. The feed states one for the current version only, so a fresh install
> is verified and a rollback isn't.

### What installing also sets up

Several emulators aren't playable as they ship: they bind a keyboard instead of
a controller, or start in a window. So installing one also writes a controller
configuration and turns fullscreen on. The bindings come from tested
configurations, credited under
[Credits](https://github.com/elpendor/deckyemu#credits).

On a PC, Wii games aim the Wii Remote's pointer with the **right stick** as well
as the mouse. On a Deck the right trackpad does it, as before.

Installing also turns off whatever an emulator draws over the game. A menu bar
that slides in, a notification in the corner or a mouse pointer are harmless on
a desktop, but on a handheld you have no pointer to dismiss them. For xemu, the
menu bar, notifications and cursor are all switched off on install.

### BIOS, keys and firmware

Some systems need BIOS files, keys or firmware before a game will play. Those
are yours to dump, and DeckyEmu never downloads them. PCSX2 and xemu won't boot without them. The install prompt tells you
which ones before it starts.

The chip button on an emulator's row opens its **BIOS and firmware**. Send the
files from another device and DeckyEmu recognises them by name and puts them
where the emulator reads them when you press **Install**.

> Nothing already in place is overwritten. A dump you put there by hand is left
> alone, and only a placeholder the emulator wrote for you to fill
> in gets replaced.

Keys don't decrypt game dumps. On the 3DS, `aes_keys.txt` opens installed eShop
titles and DLC, and does nothing for a cartridge dump. Azahar decrypts nothing
and refuses an encrypted dump, so a `.3ds` has to be decrypted before you add
it, with GodMode9 on a console or a decryption tool on
a PC.

A filename containing "Decrypted" proves nothing; only the header does.
Mislabelled files are common, so suspect one first when a 3DS game won't start.

Installing **moves** the file, so `~/deckyemu/firmware` doesn't keep a second
copy of every BIOS you've sent. A PS3 firmware update alone is a couple of
hundred megabytes.

> After installing, the file is gone from your transfer folder. Your only copy
> is the one the emulator uses, and removing it from that emulator deletes it.

A file one emulator has is shared with the others that need it. Adding a game
to an emulator, switching a game to it, installing a BIOS another emulator in
use wants, or starting DeckyEmu all share the file straight away, as the same
file and not a copy, so the row reads *In place*.

Removing it from one leaves the other's copy, and the remove dialog says so. It
isn't shared back automatically: the row reads *Also on the Deck for …* with an
**Install** button to take it again.

RetroArch cores are listed too, under **RetroArch**, for the cores your games
run on, based on what each core declares it reads.

A file a core needs, or one already in place, gets a row. Files a core *can* use
but doesn't need are listed together on one **Optional files** line at the top
of the group, with a send button and an info button listing them all and the
cores that read each. One you send turns into a row of its own.

Files go into RetroArch's own system folder, wherever `retroarch.cfg` points it
(not always the default), under the exact name the core opens, so a
`SCPH5501.BIN` sent from a phone lands as `scph5501.bin`.

A dump under any other name is recognised by its contents too, from the checksum
list libretro publishes, which DeckyEmu downloads and keeps for a month.
Offline, only the name counts. A file with the right name but contents the list
doesn't know is flagged on its row, and installing it asks you first. It's never
shared to another emulator automatically. It isn't refused, because the list
doesn't include every legitimate file.

Most cores run without any of them. When a core says it can't, adding a game for
it warns you the same way PCSX2 does.

> Three files can't be installed for you, because the emulator unpacks them
> itself:
> RPCS3's `PS3UPDAT.PUP`, a Switch firmware archive, and xemu's BIOS files.
> They're still detected, and the row tells you the one step left.

## Unpacking a PS4 package

A PlayStation 4 game arrives as a `.pkg`, and shadPS4 can't unpack one. The
code that did was taken out of the emulator and published separately.

So the first time you add a `.pkg`, DeckyEmu downloads a small command-line
tool to do it: the **PS4 package extractor** from
[shadPS4Plus](https://github.com/AzaharPlus/shadPS4Plus), GPL-2.0, taken from
that project's own release page.

It's fetched then, not with the emulator, because most people never add a
`.pkg`. It goes in `~/deckyemu/tools/`, apart from `~/deckyemu/emulators/`,
because it plays nothing: it turns a `.pkg` into a folder shadPS4 can run. It
isn't listed as an emulator anywhere.
Reinstalling DeckyEmu doesn't delete it.

It was chosen because it's descended from shadPS4's own extractor, so its output
is what shadPS4 expects.

The other two consoles need nothing extra. RPCS3 unpacks its own packages, and
Vita3K installs from a `.pkg` directly once it has the licence key.

### Sending a PS3 licence on its own

A `.rap` next to its `.pkg` goes in when the game is unpacked, whatever it's
called. A package that needs one says so in its own header, so **Add games**
won't let you tick it until its `.rap` is there. A licence-free package goes in
without one.

If you send one later, for a game already in RPCS3, a `.rap` named for its content
id, like `UP0000-ABCD12345_00-0000000000000001.rap`, goes where RPCS3 reads it
the moment it arrives, and the transfer list and the page you sent it from both
say so. Any other name says nothing about which game it unlocks,
so it waits in the transfer folder and goes in with its `.pkg`.

Licence keys that are waiting, `.rap` and Vita `.zrif` alike, share one
**Licence keys** entry in the transfer list, with no button: Vita3K reads a key
only while it installs the game, and a waiting `.rap` goes in with its package.

## Getting to the emulator's own menu

DuckStation and PCSX2 both ship every hotkey bound to a key, and both put
**Change Disc** in a menu a controller can drive once it's open.

The combo is <kbd>Select</kbd> + <kbd>Start</kbd>, the same one RetroArch uses (see
[getting into RetroArch's menu](retroarch.md#getting-into-retroarchs-menu)). It
opens DuckStation's pause menu, where save states, settings, quitting and
**Change Disc** live.

It's written for you when DuckStation is set up. DuckStation binds its pause
menu to `Escape`, and in Game Mode you have no keyboard, so without the combo
the menu can't be reached.

Dolphin, the other emulator here with multi-disc games, gets no combo. Its
*Change Disc* opens a file browser instead of listing a playlist's discs, so it's set to change disc by itself instead.

> Multi-disc games usually change disc by themselves. DuckStation is set to
> switch to the next disc when the game stops the CD-ROM motor, which a game
> does when it asks for the next disc. DuckStation's developers say this doesn't
> work for every game, so use the combo above when it doesn't. See
> [multi-disc games](getting-started.md#multi-disc-games).

## Fixes

Some emulators have bugs DeckyEmu can correct. Those corrections appear as
**Fixes** when you edit an emulator on the **Emulators** tab. Motion controls,
below, is the only one today.

Fixes are temporary. Each one names the upstream bug report that will make it
unnecessary, and is removed once that's fixed.

Settings an emulator always needs on a Deck are applied for you and don't
appear here.

Fixes start switched off, because each one costs something. The ❓ next to a fix
says what it fixes and what it costs. The switch always works, both ways.

You can set them per emulator or per game. The emulator's switch is the default for
its games, and editing any game shows you the same fixes. While the link next to
a fix is joined, the game follows the emulator and the switch is greyed out,
showing the emulator's setting. Break the link and you can set it for that game
alone. Join it again to hand the fix back to the emulator.

### When a fix stops doing its job

DeckyEmu tells you in two cases:

- *"The emulator does this itself now. You can switch this off."* This appears
  only once the build you have contains the fix, not just because DeckyEmu was
  updated. If yours is older, nothing is said and the fix goes on
  working.
- *"This build of the emulator would not take it, so it is not running."* This
  is for a fix applied to the emulator's own files, when a build has changed
  too much to accept it. Nothing is altered, and the emulator runs exactly as
  downloaded.

Both appear under the emulator on the **Emulators** tab, and a game that starts
with one shows a dialog as it launches, once per emulator, never while a fix is
on and working. The switch itself is only on the Emulators tab.

## Motion controls

Five consoles here had a motion sensor and games that expect it: the **PS
Vita**, the **PS4**, whose DualShock has a gyroscope, the **Switch**, the **Wii
U**, whose GamePad had one, and the **3DS**, which used its gyro for aiming.

Your Deck has one too, and it can drive all five. On the PS Vita and the PS4
it has a cost, so there it's **off until you turn it on**.

### Switch, Wii U and 3DS: on automatically

Ryujinx, Cemu and Azahar can all take motion over a small local connection
instead of reading the controller, so your Steam layout is untouched and your
back buttons keep working.

There's nothing to switch on and no per-game choice. The motion server is
fetched with the emulator, runs only while a game is open, and stops when you
close it.

A **Tools** section on the Emulators tab shows its state: the motion server,
listed by name with the project it came from, whether it's
installed, and how big it is. You can remove it and download it again from that
row. The emulator's own row says **motion ready** too.

> If it says it's waiting to retry, GitHub is limiting how often one address
> may ask. It clears by itself.

If you set up the emulator's controller yourself, your settings are kept and
never overwritten, so the emulator isn't pointed at the motion server and gyro
won't work. The row says so.

To use it, add a motion source to the emulator's own controller settings, all at
`127.0.0.1` port `26760`:

| Emulator | What to set |
| --- | --- |
| Cemu | A second controller with the **DSUController** API |
| Ryujinx | Motion backend set to **CemuHook** |
| Azahar | Motion device set to the **UDP** engine |

> Tools are kept apart from BIOS and firmware. Everything an emulator's BIOS
> and firmware lists is yours, and none of it is ever downloaded. Everything
> under Tools is fetched from the project that publishes it, and each row says
> which. Installing Ryujinx or Cemu tells you the motion server is coming before
> it's downloaded.

### My game still ignores the Deck's tilt

Check the game's own settings first. Several ship with motion turned off, or
with a motion sensitivity slider at zero, and don't say so.

### PS Vita and PS4: it costs something

To turn it on, edit the emulator on the **Emulators** tab and switch on
**Motion controls** under *Fixes* (see [Fixes](#fixes) above). Vita3K and
shadPS4 are set separately. Ryujinx and Cemu have no such switch, because
motion costs them nothing.

You can set it per game. A typical PS4 library has one game that wants motion
and twenty that would rather keep their back buttons, so set the emulator off
and that one game on.

To reach the sensor the emulator has to read your Deck's
controller directly instead of going through Steam Input. Your Steam layout then
stops shaping it:

- Remapped buttons, stick curves and the **back buttons** do nothing.
- The **STEAM button** opens the Steam menu and nothing else.
- Sticks, triggers and face buttons behave as always, and the right trackpad
  still works as a pointer.

With motion on for an emulator, that applies to **every** game it runs,
including ones with no motion at all. A PS4 library with motion on for the
emulator loses its back buttons everywhere to gain a gyro in one game.

While motion is on, your games get a controller layout called **Gamepad with
Gyro (DeckyEmu)**, because Steam switches your Deck's sensor off unless the
running game's layout uses the gyro. It's Valve's own gyro layout with the gyro
sent to a stick rather than the mouse, since both emulators read the mouse
pointer as a touch surface.

Switching motion off puts those games back on an ordinary gamepad layout,
because a gyro layout left in place would send your tilting to the right stick
and drift the camera.

> A layout you picked for a game yourself is kept. It's never replaced when
> motion goes on, and never taken away when it goes off. If motion doesn't work
> in one game, that's usually why: open its **Controller Settings** and choose
> **Gamepad with Gyro (DeckyEmu)**.

Binding the gyro yourself works too, with one catch. A behaviour that activates
only while you hold or touch something (*Gyro To Mouse* defaults to right-stick
touch) leaves the sensor powered only while you do, so motion works under your
thumb and looks broken otherwise. Pick one that's always on, such as **Gyro To
Joystick Camera**.

> If Vita3K says its build came from a source no longer used, update it once
> from the **Emulators** tab. An emulator already on your Deck is never
> downloaded again automatically, so an older install stays until you update. You're
> told once as a game starts, and the **Emulators** tab keeps saying it until you
> do.

### The two fixes underneath

Neither emulator's motion works on a Deck without a correction, and each needs a
different one.

Vita3K gets four bytes changed in the copy on your Deck. Motion is broken in
current builds, where the bundled SDL reports your Deck's sensor timings in the
wrong unit and the maths comes out a thousand times too small. Vita3K builds SDL
into itself, so unlike shadPS4 it can't be corrected from outside, and the
change has to be in the file.

The emulator is still the authors' own build, downloaded from
[Vita3K/Vita3K-builds](https://github.com/Vita3K/Vita3K-builds/releases) and
updated like any other, so you can be told which build you have and offered an
older one.

The corrected copy is made when it installs and kept next to the original, and
turning the switch off runs the original, unaltered. If a future build no longer
matches what the correction expects, nothing is changed: the emulator runs
exactly as downloaded, and the panel says the fix isn't running. Asked for upstream as
[Vita3K#4100](https://github.com/Vita3K/Vita3K/pull/4100).

shadPS4 gets a small correction at launch instead. It reads your Deck's sensor
axes in the wrong order, because SDL describes a gamepad's axes differently
from a handheld's and shadPS4 passes them straight through. Tilting your Deck
worked, but turning it did nothing.

DeckyEmu loads a tiny library alongside the emulator that rotates the axes
back. shadPS4 itself is the ordinary Flathub build, untouched and still updating
normally. Asked for upstream as
[shadPS4#3871](https://github.com/shadps4-emu/shadPS4/issues/3871), and this
goes away when it lands.

## Xbox 360 files

Xenia works out what a file is by reading it, not by its name, so the extension
matters less here than elsewhere. It runs:

- `.iso`, a game disc image
- `.xex`, an extracted executable
- `.zar`, Xenia's own compressed disc image, which it can also create
- Xbox Live Arcade titles, DLC and title updates, which are **content packages
  with no extension at all**, named with a long string of hex

DeckyEmu matches games to emulators by extension, so for those packages it
reads the first few bytes instead. An XBLA container can then be added like any
other game.

XBLA games start as the full version. Every Xbox Live Arcade title has a
trial mode, and Xenia runs them as trials unless told otherwise. Installing
Xenia from here sets it to report the full-version license, so the game's
"Unlock Full Game" option doesn't appear. Set Xenia's `license_mask` yourself
and your value is kept.

Unzip XBLA titles first. Xenia refuses `.zip`, `.7z`, `.rar`, `.tar` and `.gz` outright,
and XBLA titles are almost always distributed zipped.

1. Send the zip to your Deck.
2. Press **Add** on it in the transfer list.
3. Press **Unpack** on its row. The row becomes the game, with Xenia as its
   emulator. Press **Add**.

Inside is a folder like `58410954/000D0000/` holding one long-named file. That
file is the game, and it comes out named after the zip, ready to add. See
[unpacking a zip](transfers.md#unpacking-a-zip).

You need to create a profile once. Games save to a profile, and the first time Xenia
starts without one it says so and offers to create it:

1. Choose **Create Profile** with the controller.
2. Type a gamertag with the on-screen keyboard (<kbd>Steam</kbd> + <kbd class="face">X</kbd>).

From then on DeckyEmu signs that profile in whenever a game starts, so no game
asks you to sign in. Xenia alone wouldn't: it remembers who was signed in only
when quit from its own menu, and a game closed from Steam never is.

## Arcade ROM sets

Supermodel runs the Sega Model 3 board, and an arcade game for it isn't one
file. It's a set of forty-odd chip dumps, kept together in a `.zip` named after
the game. Supermodel opens the zip and reads the dumps out of it by name,
exactly as MAME does.

> Leave it zipped. Unpacking a ROM set gives you a folder of files nothing can
> load, so DeckyEmu doesn't offer to unpack one.

A ROM set is matched on `.zip` itself, which is what Supermodel, MAME and
FinalBurn Neo all declare, and not on the name of a chip dump inside, which
could make a racing game's set look like a PlayStation image. Many other cores
claim `.zip` only because they unpack archives, so the ones that read a ROM set *as* the cartridge are sorted to
the front and preselected. The rest are still in the list if you want them.

Names come from Supermodel's own game list, so a set named for its board code is
added under the game's real title, which the artwork search can also find.

Supermodel draws at your screen's resolution: 1280×800 on a Deck, and your
monitor's own size on a PC. DeckyEmu sets it when it sets up the emulator.

### Test and Service are the stick buttons

Click the **left stick** in (<kbd>L3</kbd>) for Test, and the **right stick** in (<kbd>R3</kbd>) for
Service. Tilting the sticks does nothing here.

Those two are the buttons inside a real cabinet's coin door. On this board
they're the only way into a game's own settings, and some games won't start
until you change something there.

Some racing games arrive set up as a linked cabinet and stop at *CANCELLED /
NETWORK BOARD NOT PRESENT*. Daytona USA 2 is already fixed for you: DeckyEmu
puts an NVRAM with Link ID set to Single in place when Supermodel is
installed, as long as you don't already have one. For any other game that stops
there:

1. Press the **left stick in** (Test). The test menu opens.
2. Go to **Game System**. The **right stick in** (Service) moves through the
   menu.
3. Change **Link ID** from Master to **Single**.
4. Exit the menu.

You do this once per game. The setting goes into the game's emulated NVRAM,
under the emulator's own data, written when Supermodel exits and read at every
start.

No launch argument or shortcut setting can do it instead. Link ID
is a setting on the arcade board, not an emulator option, and Supermodel models
it as one. The only way to lose it is to clear the emulator's data from
**Reset**, which deletes the NVRAM along with everything else. Daytona USA 2's
comes back on DeckyEmu's next start. For any other game, repeat the menu steps
above.

Only 63 games were made for the board, and it's demanding to emulate, the
racing games most of all.

---

A few emulators are marked as having unconfirmed launch arguments. They install
the same way, but if a game opens the emulator without loading the game, edit
the arguments with the pencil on its row.

Removing an emulator here leaves your saves and configuration alone, and games
you've already added start working again the moment you reinstall it.

### Emulators DeckyEmu does not ship

The list above is fixed, and nothing outside it is linked to or named as a
download here.

Any other emulator can be set up by importing a small JSON file that describes
it:

1. Send the `.deckyemu.json` over **Transfer**, or press **Import a definition**
   at the bottom of **Install an emulator** to reach one already on your Deck.
2. Press **Import**.

It then behaves like any other entry, with the right system, file extensions
and launch arguments, and firmware rows that say what's missing.

A definition says how the emulator is obtained. It can name a Flathub
application, a release to download, or say that you'll supply the binary
yourself and point at it.

> Importing one means trusting whoever wrote it. Before storing anything, the
> panel shows what the definition will install and every directory it may write
> to, and asks you to confirm. A definition can't delete anything, download
> firmware, run a second binary, write outside the directories it declares, or
> replace a built-in emulator. Those limits don't tell you whether its author
> meant well, so read the file first. It's a few lines of plain text.

See [emulator definitions](emulator-definitions.md) for the format, a worked
example, and what to check when one doesn't work.

## Native ports

Some games have been rebuilt to run on your Deck directly, with no emulator. A
port plays one game and needs the disc or cartridge dump you already own. It
builds its own copy of the assets from that file the first time it runs.

They're under **Ports**, and these ship with DeckyEmu. In this table the middle
column is a game, not a system, because the game tells you what dump to supply.
The Ports tab shows it under each name too.

| Port | Plays | Installed from |
| --- | --- | --- |
| Dusklight | The Legend of Zelda: Twilight Princess | GitHub: [`TwilitRealm/dusklight`](https://github.com/TwilitRealm/dusklight) |
| Ship of Harkinian | The Legend of Zelda: Ocarina of Time | GitHub: [`HarbourMasters/Shipwright`](https://github.com/HarbourMasters/Shipwright) |
| DevilutionX | Diablo | GitHub: [`diasurgical/DevilutionX`](https://github.com/diasurgical/DevilutionX) |
| 2 Ship 2 Harkinian | The Legend of Zelda: Majora's Mask | GitHub: [`2ship2harkinian/2Ship2Harkinian`](https://github.com/2ship2harkinian/2Ship2Harkinian) |
| Ghostship | Super Mario 64 | GitHub: [`HarbourMasters/Ghostship`](https://github.com/HarbourMasters/Ghostship) |
| Starship | Star Fox 64 | GitHub: [`HarbourMasters/Starship`](https://github.com/HarbourMasters/Starship) |
| SpaghettiKart | Mario Kart 64 | GitHub: [`HarbourMasters/SpaghettiKart`](https://github.com/HarbourMasters/SpaghettiKart) |
| Lighthouse | Banjo-Kazooie | GitHub: [`HarbourMasters/Lighthouse`](https://github.com/HarbourMasters/Lighthouse) |
| PaperBoat | Paper Mario | GitHub: [`HarbourMasters/PaperBoat`](https://github.com/HarbourMasters/PaperBoat) |

A port behaves like everything else once installed. It's offered under **Run
with** for a file it recognises, its game is filed under **Ports**, not under
the system, and its saves are backed up with the rest.

A port that isn't in the table can still be added. Import a definition, as you
would for an emulator: send a `.deckyemu.json` over **Transfer** and press
**Import**, or find it under **Install a port → Import a definition**. One file
can hold several, and each is checked on its own, so one bad entry doesn't stop
the others. An imported port then behaves like the nine above, but is never
marked as verified, because it hasn't been tested with DeckyEmu.

Three things differ from an emulator:

- The first launch takes minutes and may ask you a question, while the port
  builds its own archive from your dump. The screen may stay black while it
  works.
- Its menu opens with <kbd>Select</kbd> + <kbd>Start</kbd>, because a port is a PC program whose menu
  wants a keyboard key, and Game Mode has no keyboard.
- It plays one game. A port is only offered for a file that identifies as that
  game, and where the port publishes the dumps it accepts, a file that isn't
  one of them is flagged before you add it.

On a desktop, a port opens on the leftmost screen. A Deck has one display, so
this doesn't happen there. Elsewhere an SDL window lands on whichever screen is
furthest left, which may not be your primary, and the port has no setting for
it. RetroArch has had such a setting ignored on Linux
[since 2021](https://github.com/libretro/RetroArch/issues/12635).

So each port's window is given a name your desktop can match: `deckyemu-` plus
the port's id, such as `deckyemu-lighthouse`. On KDE, add a window rule for that
class under **Window Rules** and force **Position** to your screen's offset. Without a
rule, make the screen you play on the leftmost one in your display settings.

## Removing an emulator

Press **Remove** on its row. That uninstalls it and forgets its registration.

Games you've already added keep their shortcuts and launcher scripts, and work
again as soon as you reinstall the emulator.

For a Flathub emulator the dialog offers **Also delete its saves and
configuration**, off by default:

| | |
| --- | --- |
| **Left off** | Everything the emulator owns stays where it is (`flatpak uninstall` doesn't touch `~/.var/app/<id>`), so reinstalling picks up exactly where you left off, memory cards included |
| **Turned on** | Nothing is left behind, which is what a truly fresh install needs. An emulator that keeps its old configuration comes back with whatever state it was in, including a setup wizard you've already answered once |

You aren't offered the switch for an emulator installed from a GitHub release or
one of your own, because their data is in ordinary folders that removing
doesn't touch.

> Removing a port keeps its saves. A port writes its saves and config next to
> its own binary, inside the folder that removing it deletes, so DeckyEmu leaves
> behind what the entry declares as saves, and reinstalling the port finds them where it
> left them. Everything else goes: the binary, the archive it built from your
> dump, its logs.

## Updating an emulator, or going back

Every emulator installed from the panel can be moved between published builds
from the panel, whether it came from Flathub or from the project's own
releases.

For an emulator, press the branch button on its row under **Emulators**. For
RetroArch, **RetroArch version** on its own tab.

Both open the same dialog: which build is installed, an **Update** when a newer
one is published, and every other published build listed by date. Each row opens
to show its full description, the version, and **how much it would download**.
Switching build downloads the entire application again, which for RetroArch is
around 400MB.

Nothing updates automatically. An emulator changes build only when you ask.

### The ones from GitHub

RPCS3, Azahar, Vita3K and Xenia Canary publish no Flatpak, so DeckyEmu
downloads them from the projects' own release pages. That's what **GitHub** on
their rows means. They move between builds like the rest, with two
differences.

Opening the tab doesn't check them for updates, because that takes one request
to each project's repository, every time you open the tab. Instead, the
Emulators tab and the Ports tab each have a **Check for updates** button at the
top, which checks only that tab's list. Press it and the rows say *update
available* where there is one, and the button tells you what it found.

> Until you press it, a row that says nothing means nobody has checked, not
> that the emulator is current.

They can't be held. A hold stops something else from moving an emulator, and
nothing else on your Deck updates an AppImage DeckyEmu downloaded. To stay on a
build, don't press update.

For Flathub emulators, choosing a build also holds it there. Holding stops
*anything* from moving it, not only DeckyEmu: any `flatpak update` on your
device, including the one that runs when you update your Deck from Desktop
Mode.

Without a hold, a build breaks a game, you go back to one that works, you
update your Deck two weeks later, and the game breaks again for no visible
reason. The hold prevents that. It shows on the row
as *held*, and you release it from the same dialog whenever you want updates
again.

> A held emulator gets no updates at all until you release it, security fixes
> included, which is why the row shows it.

You aren't offered this for:

| | Why |
| --- | --- |
| A system-wide Flatpak | It's owned by root, and DeckyEmu can't answer a password prompt |
| RetroArch from a package or an AppImage | Neither was installed from here and neither has builds to move between |
| An emulator you registered yourself | DeckyEmu didn't install it and doesn't know where it publishes |

For a Flathub build, the note on each row describes its *packaging* ("Restrict
nvidia-cg-toolkit to x86_64"), not the emulator's own release notes, which are
on the project's site. For a release build the row shows the tag the project
gave it, which is all a release listing carries.

## Adding your own emulator

The Emulators tab has two lists:

| List | What it is |
| --- | --- |
| **Installed emulators** | The ones from the catalog, which DeckyEmu knows how to install and set up. The pencil on a row edits its system, file types and launch arguments |
| **Your own emulators** | Emulators you added by hand, edited the same way |

For anything the catalog doesn't cover, register a standalone emulator by hand
with **Add an emulator**. You need either a Flatpak application id or an
executable/AppImage path, plus the file extensions it handles and an argument
template where `{rom}` gets substituted.

The System field decides the artwork. Boxart lookup and the SteamGridDB
release-era check both use the libretro system name, so setting it makes a
custom emulator behave exactly like a core, with the same name cleanup, boxart
and collection grouping.

With the system unset, games still launch, but artwork depends entirely on
SteamGridDB matching by title, with no release-era check.

> With at least one emulator registered, DeckyEmu works without RetroArch
> installed at all.
