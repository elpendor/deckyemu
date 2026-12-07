# Installing DeckyEmu

How to install DeckyEmu, the plugin version and switching between the two,
installing on a Deck that can't reach GitHub, what goes on your device, and how
to remove it.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

## Installing

Installing is the only thing you do in Desktop Mode. Everything after it
happens in Game Mode.

1. Switch to Desktop Mode and download
   [DeckyEmu-install.desktop](https://github.com/elpendor/deckyemu/releases/latest/download/DeckyEmu-install.desktop).
2. Double-click it in your Downloads folder. If it asks whether to run it, say
   yes. A window shows the install, then says **DeckyEmu is installed**; press
   Enter to close it.
3. Switch back to Game Mode.

To type it instead, open **Konsole** and run the same command the file runs:

```
curl -fsSL https://install.deckyemu.xyz | sh
```

That redirects to
`https://github.com/elpendor/deckyemu/releases/latest/download/install.sh`,
which you can paste instead if you'd rather see where it goes.

DeckyEmu shows up as its own tab in the Quick Access menu, and as a **DeckyEmu**
tile in your library.

The script is short, and you can read it before you run it. It's
[`install.sh`](https://github.com/elpendor/deckyemu/blob/main/install.sh) in the
repository. It downloads the newest release and lets that release install
itself: its files go under `~/.local/share/deckyemu`, and it starts as a
background service for your user. Nothing is installed system-wide and it never
asks for a password.

If Steam was already running with its debugging port off, DeckyEmu turns the
port on and its tab appears the next time Steam starts. Switching back to Game
Mode restarts Steam.

> You won't need Desktop Mode again. Updates install from **Settings →
> Updates**, or from the library tile.

### On a Linux desktop

DeckyEmu also runs on a Linux PC, with Steam in **Game Mode**: Big Picture
inside gamescope, the way a Steam Deck runs it. Install DeckyEmu with the same
command in a terminal. You need gamescope installed (on Fedora,
`sudo dnf install gamescope`).

Game Mode makes the Steam button's menu and your controller work in games, and
DeckyEmu needs it: outside Game Mode, Steam can't reach emulators installed as
Flatpaks, which is most of them. While Steam is
outside Game Mode, the panel shows **Switch to Game Mode**, and starting one of
your games asks for it first. Either way you get the same dialog, which
restarts Steam in Game Mode. If you turn on **Always open Steam in Game Mode**,
Steam's own icon opens Game Mode from then on, and **Steam (Desktop)** in your
app menu opens the usual window. You can change that later in **Settings →
Library**, and uninstalling DeckyEmu puts Steam's icon back. If gamescope fails
to start, you get the usual window instead of no Steam at all. To leave Game
Mode, use **Switch to Desktop** in Steam's power menu: Steam closes and opens
its usual window, as on a Deck.

Any controller Steam supports works: an Xbox pad, a DualSense, a Switch Pro,
an 8BitDo. DeckyEmu turns **Steam Input** on for each of its games, so every
emulator gets the same pad whichever one you hold. If you turn it off for a
game in its controller settings, starting that game says so and offers to
turn it back on, as the emulator's controls wouldn't work without it.

With more than one screen, Game Mode opens on your desktop's primary screen
and stays there when a game closes. To use another one, pick it under **Game
Mode screen** in **Settings → Library**; it applies the next time Game Mode
starts. That setting appears once Game Mode has started at least once.

Steam has to be your distribution's own package. The Flatpak build of Steam
can't run the games DeckyEmu adds, because its sandbox keeps them out.

## Installing without GitHub

Only do this if your Deck can't reach GitHub, or you're installing a build you
made yourself.

1. Download `deckyemu-service.tar.gz` from the
   [releases page](https://github.com/elpendor/deckyemu/releases) on another
   machine and copy it to the Deck.
2. Unpack it anywhere, and run the `install.sh` inside:

   ```
   tar xzf deckyemu-service.tar.gz
   sh deckyemu/install.sh
   ```

## The library tile

The **DeckyEmu** tile in your library opens a page of its own in Steam's
browser. On the left, a status card marks each part of DeckyEmu with a tick or
a cross: the service, Steam's UI, the Quick Access tab and the panel, and below
them each change DeckyEmu makes to Steam's UI, so you can see which one a Steam
update broke. On the right are buttons to restart DeckyEmu, update it, go back
to the previous version, or refresh the page. The log is folded away at the
bottom.

The tile is for when something goes wrong. A Steam update that changes the
Quick Access menu can leave DeckyEmu's tab missing, and the tile still works
then, because it doesn't depend on anything inside Steam's menus. If DeckyEmu isn't
answering at all, the tile restarts it, and if that doesn't help it goes back to
the version before.

An update that fails to start three times is rolled back automatically, and
the tile says so. An update whose tab is missing only because a Steam update
moved something is kept, because no earlier version shows the tab on that
Steam either.

If Steam's UI keeps closing right as DeckyEmu loads, three times in a row,
DeckyEmu stands aside so Steam can start without it. The tile says so. Its
**Restart** tries again, and so does the next Steam or DeckyEmu update.

While the plugin version is the one in use, the tile says so and offers **Use
this version instead**, which switches back to the standalone version and
restarts Steam. That works even when a Steam update has broken Decky.

## Where things live

DeckyEmu has two parts inside Steam. The Quick Access tab is for what you do
while playing, such as adding a game or seeing what you've added. The settings
page is for everything you set once:

| Tab | What's there |
| --- | --- |
| **RetroArch** | What's installed, the installer, cores, launch behaviour, achievements, uninstalling |
| **Emulators** | One-press installs for Dolphin, PCSX2 and the rest, plus any you register yourself |
| **Metadata** | Artwork source, your SteamGridDB key, and IGDB for game descriptions |
| **Collections** | How your added games get grouped in Big Picture |
| **Library** | Orphan check, and removing every game DeckyEmu added |
| **Updates** | Which build you have, what changed, installing a newer one, reporting a problem |

DeckyEmu itself lives under `~/.local/share/deckyemu`: the installed versions,
your settings and records, the launcher scripts your games start through, and
its logs.

Anything that's yours to keep lives under `~/deckyemu`:

| Folder | What's in it |
| --- | --- |
| `transfer/` | Your inbox. Everything sent from another device lands here |
| `roms/` | Your library. ROMs move to `roms/<system>/` when you add the game |
| `emulators/` | Emulators from the Emulators tab that aren't Flatpaks |
| `firmware/` | BIOS files, keys and firmware you supplied |

Uninstalling DeckyEmu leaves all of it.

## The plugin version

DeckyEmu also comes as a plugin for
[Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader), built from
the same code and released alongside the standalone version. Both share your
games and settings and keep themselves up to date. They differ in how they get
into Steam, which decides what each can do:

| | Standalone | Plugin |
| --- | --- | --- |
| The DeckyEmu tab: adding games, emulators, firmware, saves, settings | Yes | Yes |
| DeckyEmu in a game's context menu | Yes | Yes |
| Game Info details, Your Stuff achievements and notes, Achievements in the STEAM button's menu | Yes | Yes, on Steam's stable channel |
| The DeckyEmu page in the STEAM button's menu during a game | Yes | No: Decky loads too late to add to that menu |
| Steam's beta channel | Yes | No |
| Keeps working when a Steam update breaks Decky | Yes | No |

DeckyEmu is built around the standalone version. It needs nothing else
installed, it's tested on both of Steam's channels, stable and beta, and when a
Steam update breaks something it's fixed there first. New features that reach
into Steam's own screens are made for it.

> On Steam's beta channel, the screen goes black for about six seconds each
> time Steam starts, and when the standalone version is first installed or
> switched on while Steam is running. DeckyEmu is reloading Steam's screens
> once: the beta only lets it in before they load, and Steam loads them before
> DeckyEmu can reach them. Updates to DeckyEmu don't do it,
> and neither does anything during normal use. On the stable channel it never
> happens.

The plugin version gets minimal support. It is built and released from the
same code, so it gets every fix to the shared parts. It gets no features of its
own, DeckyEmu doesn't follow Decky's own pre-releases, and on
Steam's beta channel it isn't supported at all. If a Steam or Decky update
breaks the plugin's tab, switch to the standalone version, which takes one
button (see below). Your games and settings come with you.

To install the plugin, open the **Decky** menu in Quick Access, go to its
settings, find **Install from URL** and give it `https://get.deckyemu.xyz`. That
redirects to
`https://github.com/elpendor/deckyemu/releases/latest/download/deckyemu.zip`,
which you can paste instead if you'd rather see where it goes.

## Switching between them

You can have both installed. Only one runs at a time, and they share
everything: your games, settings, emulators and firmware are the same whichever
one you're using.

In the header of the tab of the one in use, the ⇄ button beside the cog offers
the other one, once it's installed. Switching turns this one off and the other on, which
takes a couple of seconds, then restarts Steam so the right tab shows.
The standalone version, when it's not the one in use, is off entirely and
doesn't start at login.

The plugin offers the standalone version even before it's installed: switching
then downloads it, checks it against the digest published with the release,
installs it and starts it, all from the tab, with no trip to Desktop Mode.
A plugin installed from a zip by hand offers the switch the same as one Decky
updated. The plugin has to be v0.20.0 or later, since earlier ones can't
switch, so install a newer zip first. The first switch needs the internet, to
fetch the standalone version from GitHub. Offline, the ⇄ button doesn't appear until it's installed.

The tab of the one not in use says which one is, and has a **Use this one
instead** button. Use it to get back if a Steam update breaks the other one's tab.

Running the install script makes the standalone version the one in use, even
if the plugin was.

Plugin releases from before the two shared a codebase kept their state under
`~/homebrew`. Either version moves it to `~/.local/share/deckyemu` the first
time it starts, and leaves a link where it was, so every game you already added
keeps launching without being touched. Update an old plugin, or remove it from
Decky's plugin list: it doesn't know how to share.

## Uninstalling

In Konsole:

```
python3 ~/.local/share/deckyemu/current/service.py --uninstall
```

Your games keep working. The command removes the service and DeckyEmu's own
code, and nothing else. Your records, launcher scripts, ROMs and Steam shortcuts all
survive, so everything in your library launches exactly like before. You just
lose the tab that manages them. Its tab leaves the Quick Access menu the next
time Steam starts.

The plugin version uninstalls from Decky's plugin list, with the same result.

Reinstalling picks up where you left off, with the same games, collections,
emulator setup and firmware.

### Removing it for good

Uninstalling cleans nothing up, so removing DeckyEmu for good takes a few
steps. Do them **before** you uninstall, because afterwards there's no tab to do
them from.

1. **Library → Delete all DeckyEmu games and their files**, if you want them gone.
   This takes the shortcuts and collections as well as the records. Skip it if
   you want to keep playing them.
2. **Library → Check the library**, and take any **Remove** it offers. One of
   them is an entry called *DeckyEmu setup*, the shortcut that opens an
   emulator's own window for firmware installs. It's hidden from your library,
   so you can't find and remove it yourself afterwards.
3. Uninstall, as above, and delete the **DeckyEmu** tile from your library.
4. Delete `~/.local/share/deckyemu` if you want the records and launcher scripts
   gone too. It takes a few hundred kilobytes, and keeping it lets a later
   reinstall carry on where you left off.

If you already uninstalled and want that hidden entry gone, install DeckyEmu
again and run the library check. Only that check can find it.

None of this touches your emulators, ROMs, saves or firmware. They're
under `~/deckyemu` and in each emulator's own folder.
