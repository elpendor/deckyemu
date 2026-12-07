# DeckyEmu

An emulation setup for the Steam Deck that you run with a controller. It
installs emulators, takes ROMs from your other devices, adds games to Steam and
backs up saves.

![The Add games screen in Game Mode, showing a ROM matched to Tobu Tobu Girl
with its boxart, system and core, one press from being added to
Steam.](docs/images/adding-a-game.jpg)

Each emulator installs in one press: RetroArch and its cores, Dolphin, PCSX2,
DuckStation, PPSSPP, RPCS3, shadPS4, Vita3K, Ryujinx, Cemu, Azahar, xemu,
Xenia Canary, Supermodel and BigPEmu. DeckyEmu also sets up the BIOS and firmware each
one needs. You can bring your own emulator instead.

Some games have native ports, rebuilt to run on the Deck with no emulator:
Dusklight, Ship of Harkinian, 2 Ship 2 Harkinian, Ghostship, Starship,
SpaghettiKart, Lighthouse, PaperBoat and DevilutionX. Each port plays one game.
Point it at the dump you already own and the game appears in Steam with its
artwork, and its own menu opens on <kbd>Select</kbd> + <kbd>Start</kbd>.

![The Emulators tab in the settings page, listing Azahar, Cemu and Dolphin
with each one's system, source and update status, and a tick beside each key
file in place.](docs/images/installing-an-emulator.jpg)

You send games to the Deck from a phone or a laptop over your own network.
ROMs, disc sets, zipped archives and PlayStation 3, PS4 and Vita packages are
unpacked and filed under their system. If you send fifty at once, **Add all**
checks each one, lists the few that need a second look, and adds the rest
together.

![The transfer dialog in Game Mode: a short address and a six-digit code, with a
received Game Boy ROM listed underneath and an Add button next to
it.](docs/images/sending-a-game.jpg)

The games play from Steam, with a clean name, boxart and a shelf of their own.
You can back up save data to another device, or to your own cloud storage, where
closing a game uploads that emulator's saves automatically.

![Steam's home screen. A game added from a ROM sits first under Recent Games
with its own wide artwork, beside games bought from
Steam.](docs/images/a-game-in-steam.jpg)

You do all of this with a controller, from DeckyEmu's tab in the Quick Access
menu. Installing DeckyEmu is the one exception: it takes a single command in
Desktop Mode. After that, nothing needs a keyboard, a desktop or a second
device, including updates.

DeckyEmu ships no games, no BIOS files and no encryption keys, and downloads
none of them. It installs emulators from their own publishers and points them at
files you already have. It also fetches four helpers that aren't emulators:
[the PS4 package extractor](docs/emulators.md#unpacking-a-ps4-package) if you
add a PlayStation 4 `.pkg`,
[a motion server](docs/emulators.md#motion-controls) if you install an emulator
that uses one, a hotkey helper if you add a native port, and a copy of rclone if
you switch on cloud saves.

## Install it

In Desktop Mode, download
[DeckyEmu-install.desktop](https://github.com/elpendor/deckyemu/releases/latest/download/DeckyEmu-install.desktop),
double-click it, and close the window when it says DeckyEmu is installed. Or
open Konsole and run:

```
curl -fsSL https://install.deckyemu.xyz | sh
```

That short address redirects to
`https://github.com/elpendor/deckyemu/releases/latest/download/install.sh`,
which you can use instead if you'd rather see where it goes.

Then go back to Game Mode. Nothing else is needed first: RetroArch and its cores
install from DeckyEmu, and an existing RetroArch is found on its own.

On a Linux PC, run the same command in a terminal. DeckyEmu runs there with
Steam in Game Mode, as on a Deck, and needs gamescope installed;
[Installing](docs/installing.md#on-a-linux-desktop) has the details.

Already use Decky Loader? DeckyEmu also comes as a plugin for it, and you can
switch between the two from either one's tab. The standalone version is the one
to use: the plugin gets minimal support, can't add DeckyEmu's page to the in-game
menu, and doesn't work on Steam's beta channel.

[Installing](docs/installing.md) covers what the script does before you run
it, the plugin version, installing on a Deck that can't reach GitHub, and where
everything goes on your device.

Then [Getting started](docs/getting-started.md) walks from there to a game
running: send a ROM, pick what runs it, add it to Steam.

## Documentation

| | |
| --- | --- |
| [Getting started](docs/getting-started.md) | The walkthrough: install to first game, then everyday tasks and what to do when one misbehaves |
| [Installing](docs/installing.md) | Installing and uninstalling, the plugin version and switching, the install without GitHub, and what DeckyEmu puts on your Deck |
| [Getting files onto the Deck](docs/transfers.md) | Sending ROMs, BIOS files and keys from another device, and where each one ends up |
| [RetroArch](docs/retroarch.md) | Installing it and its cores, fullscreen, on-screen messages, the menu combo, achievements |
| [Standalone emulators](docs/emulators.md) | The one-press catalog, moving between builds, registering your own |
| [Artwork](docs/artwork.md) | Where your cover art comes from, getting a SteamGridDB key in without a keyboard, and game details from IGDB |
| [Your library](docs/library.md) | Editing a game, ROM hacks and add-ons, collections, and putting things back in order |
| [Backing up everything](docs/backup.md) | All of DeckyEmu on an SD card or USB drive, and back after a reset or on another Deck or PC |
| [Save data](docs/saves.md) | Backing saves up, copying them to cloud storage of your own, and putting them back |
| [Updates and problems](docs/updates.md) | Keeping it current, and what to send when something breaks |
| [Emulator definitions](docs/emulator-definitions.md) | The JSON format for setting up an emulator DeckyEmu does not ship |
| [Development](docs/development.md) | Building it, running it against a real Deck, and the layout of the tree |
| [Contributing](CONTRIBUTING.md) | What is worth sending, and what to know before opening a pull request |

## Credits

- [EmuDeck](https://github.com/EmuDeck) and
  [RetroDECK](https://github.com/RetroDECK/RetroDECK) publish controller
  configurations tested on this hardware, and the bindings DeckyEmu writes on
  install come from them. A button table would have got several wrong, because
  face buttons match by position and not by letter. Both projects cover far
  more systems than DeckyEmu does.
- [shadPS4Plus](https://github.com/AzaharPlus/shadPS4Plus) for the PS4
  package extractor. shadPS4 and its forks can't unpack a `.pkg`. The code that
  did was taken out and published as a command-line tool, descended from
  shadPS4's own extractor, so its output is what shadPS4 expects. GPL-2.0, fetched from its own release page the first time a
  PS4 package is added.
- [SteamDeckGyroDSU](https://github.com/kmicki/SteamDeckGyroDSU) is the
  motion server behind gyro in Cemu, Ryujinx, Azahar and any definition you
  import that asks for it. It reads the Deck's sensors and serves them over the
  cemuhook protocol on `127.0.0.1:26760`, so those emulators get motion while
  Steam keeps the controller, with your layout, back buttons and stick curves
  unchanged. MIT, fetched from its
  own release page when you install an emulator that wants it.
- [rclone](https://github.com/rclone/rclone) is the transfer tool behind
  cloud saves. The storage and the account are yours. rclone talks to about
  seventy services and DeckyEmu has an account with none of them, so DeckyEmu
  never holds your credentials. MIT, fetched from its own release
  page when you switch cloud saves on.
- [gptokeyb2](https://github.com/PortsMaster/gptokeyb2) for reaching a
  native port's own menu. A port opens its menu with a keyboard key and Game
  Mode has no keyboard, so gptokeyb2 turns <kbd>Select</kbd> + <kbd>Start</kbd> into that key, as
  PortMaster does. GPL-2.0, fetched from its own release page when you add a
  port.

## Licence

BSD 3-Clause. See [LICENSE](LICENSE).
