# RetroArch

Installing RetroArch and its cores, the launch behaviour DeckyEmu sets, the
menu combo, and achievements.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

## Installing RetroArch and cores

You don't need either of them set up beforehand.

RetroArch installs from Flathub for your user only (`flatpak install --user`),
so nothing asks for a password. A progress bar shows how it's going.

> It's a big download, and the bar may not show a percentage, because flatpak
> doesn't always print one. If you close the panel and come back, the bar is
> still there. Pressing install again does nothing while one is running, so you don't
> end up with two.

Cores come from the libretro buildbot, the same place RetroArch's own Core
Downloader uses.

The catalog lists every core, including ones you haven't installed. Pick a ROM
that nothing installed can run, and DeckyEmu offers the cores that could, then
carries on adding the game.

> About a third of what the buildbot publishes isn't a game system: media
> players, image viewers, tech demos. You're only offered cores that
> declare both a `database` and `supported_extensions` and aren't in an excluded
> category.

### BIOS files for cores

A **BIOS** section on the RetroArch tab lists the files your games' cores need.
Send a file from another device and DeckyEmu recognises it by name. A core that
asks for one BIOS per region, like Beetle PSX HW, stops asking for the others
once you have one: you only need the regions you play. Files a core can use but
doesn't need are folded into one **Optional files** line.

### Uninstalling RetroArch

You're only offered this for a user-scope flatpak, which DeckyEmu removes with
`flatpak uninstall --user`.

You won't get the option for:

- A system-wide flatpak, which is owned by root. That's what you get if you
  installed it from Discover or from another setup tool.
- A native package, which would mean unlocking SteamOS's read-only filesystem.
- An AppImage, which DeckyEmu never installed.

Each of those shows the reason in place of the button.

Your configuration and saves are kept unless you tick the separate toggle, and
games you've already added work again the moment you reinstall RetroArch.

## Fullscreen and RetroArch's on-screen messages

**Launch custom emulators fullscreen** applies each emulator's own fullscreen
switch. They share no flag (Dolphin has none, PCSX2 uses `-fullscreen`, RPCS3
uses `--fullscreen`), so it's stored per emulator and suggested for the ones
DeckyEmu recognises.

It stays an editable field because several emulators silently ignore arguments
they don't know, so you wouldn't see a wrong guess.

RetroArch announces itself when content loads: a load animation, then notices
about controller autoconfig, refresh rate and config overrides. **RetroArch
notifications** turns those off for games launched from DeckyEmu.

| Mode | What you get |
| --- | --- |
| `Hide startup banner` | No load animation, and none of the notices after it |
| `Hide all messages` (default) | Also sets `video_font_enable = false`, so save-state confirmations and errors go quiet too. With achievements shown by RetroArch, it turns each other message off by name instead, achievement ones included, so only unlock popups still show |
| `Show everything` | RetroArch behaves exactly like it does on its own |

These are passed per launch and never written into your own `retroarch.cfg`.
The override turns RetroArch's save-on-exit off so they can't become permanent
defaults.

> As a result, changes you make in RetroArch's own menu during a game launched
> from here aren't saved either. Use *Save Current Configuration* if
> you want them kept.

Launch behaviour is written into each game's launcher script, so changing this
rewrites the launchers of games you've already added.

## Getting into RetroArch's menu

**RetroArch menu shortcut** binds a controller combination that opens
RetroArch's menu mid-game. It defaults to <kbd>Select</kbd> + <kbd>Start</kbd>.

It's on by default because otherwise you usually have no way in. RetroArch sets
no combo of its own, and on a Deck Steam takes the Guide button that
RetroArch's autoconfig binds. That leaves `F1`, on a keyboard you don't have.

> This is for libretro cores only. Games launched through a custom emulator
> aren't affected. PCSX2, Dolphin and the rest each have their own menu binding,
> and nothing here can set it.

RetroArch takes a combo from a fixed list, so these are the choices:

| Setting | Also available |
| --- | --- |
| `Select + Start` (default) | `L1 + R1 + Select + Start`, `L3 + R3`, `L1 + R1`, `L2 + R2`, `L3 + R` |
| `D-pad Down + Select` | `D-pad Down + Y + L1 + R1`, `Hold Start`, `Hold Select` |
| `Off` | Writes nothing, so whatever's in your `retroarch.cfg` applies |

Pick one your games don't use themselves. `Hold Start` and `Hold Select` fire on
a single button and are the most likely to get in the way. The four-button
combos are safest.

Like the notification setting, this goes into the `--appendconfig` file, so
changing it rewrites the launchers of games you've already added.

## The DeckyEmu page in a game's Steam menu

Press the Steam button during a RetroArch game and the menu down the left has a
**DeckyEmu** row above Exit game. It opens a page beside the menu, the way
Notes does, with the things RetroArch can do mid-game that a Deck otherwise has
no button for:

- **Fast forward** turns on and off with <kbd class="face">A</kbd>. <kbd class="face">X</kbd> changes its speed, from the next
  launch of that game, because RetroArch only reads the speed when it starts.
- **Reset game** asks for a second press, since anything unsaved is lost.
- **RetroArch menu** opens RetroArch's own menu, for when the menu shortcut is
  one your game needs.
- **Save slots 0 to 3**, each with the screenshot RetroArch took. <kbd class="face">A</kbd> saves into
  a slot, asking for a second press when that would replace a save, and keeps
  the menu open so you see the slot change. <kbd class="face">X</kbd> loads a slot and takes you back to
  the game. Loading drops anything unsaved, so it is only ever on <kbd class="face">X</kbd>, and <kbd class="face">A</kbd> never
  loses progress. <kbd class="face">Y</kbd> deletes a slot, after a second press, and <kbd class="face">Y</kbd> on it again puts the
  save back until you save something there.
- **Achievements**, when you are signed in to RetroAchievements: how many you
  have, your points, which mode you play in, and what you have unlocked this
  session, updated as it happens. **All achievements** opens
  Steam's own achievements page for the game.

It appears only for RetroArch games DeckyEmu added, and only in the standalone
install, because a Decky plugin loads too late to add anything to that menu. After the
update that brings it, the panel asks you to restart Steam once, since Steam
only picks up that part of DeckyEmu when it starts.

The slots follow wherever your RetroArch keeps save states, including a moved
folder or states kept beside the game. In RetroAchievements hardcore mode they
are replaced by a note, because hardcore turns save states off.

> The page talks to RetroArch through a pipe each game's launcher
> creates, which only that RetroArch reads. RetroArch's network command port,
> which does the same job, listens on your whole network with no password, so
> DeckyEmu leaves it off.

## Fast forward speed

RetroArch's own fast forward is unlimited, which on a Deck runs most games ten
times over or more, too fast to play through. **Fast forward speed** in the
RetroArch tab sets it for games launched from here: 2×, 3×, 4×, 6× or
unlimited, 3× unless you change it. Like the other launch settings it goes into
the per-launch config, so your own `retroarch.cfg` keeps its value. A speed
chosen for one game on its in-game page wins over this one.

## PlayStation games get a DualShock

The PS1 cores (Beetle PSX, Beetle PSX HW, PCSX ReARMed and SwanStation) plug
in a plain digital pad unless told otherwise, and games that need the analog
sticks stop at a "DUALSHOCK analog controller is required" screen. DeckyEmu
plugs in a DualShock instead, by writing a core remap file into RetroArch's
remaps folder the first time it sets up a game for that core. On Beetle the
DualShock starts in analog mode. On the other three it may start in digital
mode, and the core's analog toggle combo switches it.

It's an ordinary remap: change the controller type in RetroArch's Controls
menu and save it, or remove it there, and DeckyEmu won't write it again. If a
core already has a core remap of yours, DeckyEmu leaves it alone.

## RetroAchievements

RetroArch has achievement support built in. This turns it on for games launched
from here and signs you in.

**Sign in from your phone** shows a QR code. Scan it, or type the address on a
PC, and the page asks for three things: your username, your password and your
**web API key**, which is on the [Applications tab of your RetroAchievements
settings](https://retroachievements.org/settings?tab=applications). That
browser is usually signed in to the site already, so you can copy and paste the
key. All three are checked before anything is kept.

The password is used **once**, to get the Connect token RetroArch signs in
with, and is not stored. The key lets DeckyEmu read your progress, which
RetroAchievements only shares with a tool that has it. The
page goes over your home network without encryption, the same as a file
transfer, so use it on a network you trust. Signing out forgets the token and
the key.

Hardcore mode is off by default, although RetroArch defaults to on. Hardcore
disables save states, rewind, slowdown and cheats, which most handheld players
rely on, and turning achievements on shouldn't take them away. Switch it on yourself if you want unlocks to
count on the hardcore leaderboard.

An unlock pops up in the game with the achievement's badge and a chime, both of
which RetroArch leaves off by default. **Unlock sound** switches the chime off.
**Show unlocks as Steam notifications** shows them the way Steam shows its own
achievements instead, with Steam's sound, and turns RetroArch's popup off.

### The full achievement list

The full list comes from the web API key you signed in with.

The game's own page in your library shows them too, the way a Steam game's
does. **Your Stuff** has the Achievements section, and pressing it opens the
full list with unlock dates and how many players have each one. While the game
runs, the STEAM button's menu has **Achievements** too, as for a Steam game,
and the DeckyEmu page links to it. A cartridge or arcade game is identified when
you add it, or when you point it at a different file, so its achievements are
there before you first play it. Games already in your library are identified
in the background when DeckyEmu starts. A disc game shows them once it has been
launched with achievements on, because that's when RetroArch identifies it. The page shows the list it last fetched straight
away and brings it up to date in the background.

### Why some of my cores can't do achievements

Achievements work by watching emulated memory. Most cores allow it. If one
can't, RetroArch says so when the game starts, and that system needs another
core.

The tab lists the cores whose `.info` file says they support it, and the rest
as not stated. Most of those work too: a core whose file says it has no memory
map has still unlocked achievements, because RetroArch can read the console's
memory without one. So the tab never calls a core unsupported. Only RetroArch's
notice at launch is certain.

> Your token is handled like your SteamGridDB key: it's stored in DeckyEmu's
> settings, never sent to the frontend, and the launch override file that
> carries it is `0600`.
