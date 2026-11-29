# RetroArch

Installing RetroArch and its cores, the launch behaviour DeckyEmu sets, the
menu combo, and achievements.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

## Installing RetroArch and cores

You don't need either of them set up beforehand.

**RetroArch** installs from Flathub for your user only
(`flatpak install --user`), so nothing asks for a password. You get a progress
bar rather than one long wait.

> **Note:** it's a big download, and the bar may not show a percentage — flatpak
> doesn't always print one. Close the panel and come back and the bar is still
> there. Pressing install again does nothing while one is running, so you don't
> end up with two.

**Cores** come from the libretro buildbot — the same place RetroArch's own Core
Downloader uses.

The catalog knows about every core that exists, not just the ones you have
installed. That's what makes this work: pick a ROM nothing installed can run and
DeckyEmu offers you the cores that could, then carries straight on into adding
the game.

> **Note:** about a third of what the buildbot publishes isn't a game system —
> media players, image viewers, tech demos. You're only offered cores that
> declare both a `database` and `supported_extensions` and aren't in an excluded
> category.

### BIOS files for cores

A **BIOS** section on the RetroArch tab lists what the cores your games run on
need. Send a file from another device and it's recognised by name. A core that
asks for one BIOS per region, like Beetle PSX HW, stops asking for the others
once you have one: you only need the regions you play. Files a core can use but
doesn't need are folded into one **Optional files** line.

### Uninstalling RetroArch

You're only offered this when DeckyEmu can honestly do it — a user-scope
flatpak, removed with `flatpak uninstall --user`.

You won't get the option for:

- **A system-wide flatpak**, which is root-owned. That's what you get if you
  installed it from Discover or from another setup tool.
- **A native package**, which would mean unlocking SteamOS's read-only
  filesystem.
- **An AppImage**, which is a file DeckyEmu never installed.

Each of those tells you the reason rather than showing you a dead button.

Your configuration and saves are kept unless you tick the separate toggle, and
games you've already added work again the moment you reinstall RetroArch.

## Fullscreen and RetroArch's on-screen chatter

**Launch custom emulators fullscreen** applies each emulator's own fullscreen
switch. There's no flag they all share — Dolphin has none at all, PCSX2 uses
`-fullscreen`, RPCS3 uses `--fullscreen` — so it's stored per emulator and
suggested for the ones we recognise.

It stays an editable field because several emulators ignore arguments they don't
know without saying anything, which would make a wrong guess invisible to you.

RetroArch announces itself when content loads: a load animation, then notices
about controller autoconfig, refresh rate and config overrides. **RetroArch
notifications** shuts that up for games launched from DeckyEmu.

| Mode | What you get |
| --- | --- |
| `Hide startup banner` | No load animation, and none of the notices after it |
| `Hide all messages` (default) | Also sets `video_font_enable = false`, so save-state confirmations and errors go quiet too. With achievements shown by RetroArch, it turns each other message off by name instead, achievement ones included, so only unlock popups still show |
| `Show everything` | RetroArch behaves exactly like it does on its own |

These get passed per launch rather than written into your own `retroarch.cfg`,
and the override turns RetroArch's save-on-exit off so they can't settle in as
permanent defaults.

> **Trade-off:** changes you make from RetroArch's own menu during a game
> launched from here aren't saved either. Use *Save Current Configuration* if
> you want them kept.

Launch behaviour is baked into each game's launcher script, so changing this
rewrites the launchers of games you've already added.

## Getting into RetroArch's menu

**RetroArch menu shortcut** binds a controller combination that opens
RetroArch's menu mid-game. It defaults to **Select + Start**.

It's on by default because otherwise you usually have no way in. RetroArch sets
no combo of its own, and the Guide button its autoconfig binds never reaches it
on a Deck — Steam claims that button first. That leaves `F1` on a keyboard you
don't have.

> **This is for libretro cores only.** Games launched through a custom emulator
> aren't affected. PCSX2, Dolphin and the rest each have their own menu binding,
> and nothing here can set it.

RetroArch takes a fixed list rather than a free-form binding, so your choices
are exactly what it supports:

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

- **Fast forward** turns on and off with A. X changes its speed, from the next
  launch of that game, because RetroArch only reads the speed when it starts.
- **Reset game** asks for a second press, since anything unsaved is lost.
- **RetroArch menu** opens RetroArch's own menu, for when the menu shortcut is
  one your game needs.
- **Save slots 0 to 3**, each with the screenshot RetroArch took. A saves into
  a slot, after a second press when that would replace a save, and keeps the
  menu open so you see the slot change. X loads one and takes you back to the
  game. A never loses progress: loading, which drops anything unsaved, is only
  ever X. Y deletes a slot, after a second press, and Y on it again puts the
  save back until you save something there.
- **Achievements**, when you are signed in to RetroAchievements: how many you
  have, your points, which mode you play in, and what you have unlocked this
  session, all current the moment it happens. **All achievements** opens
  Steam's own achievements page for the game.

It is there only for RetroArch games DeckyEmu added, and only in the standalone
install: a Decky plugin loads too late to add anything to that menu. After the
update that brings it, the panel asks you to restart Steam once, since Steam
only picks up that part of DeckyEmu when it starts.

The slots follow wherever your RetroArch keeps save states, including a moved
folder or states kept beside the game. In RetroAchievements hardcore mode they
are replaced by a note, because hardcore turns save states off.

> **Note:** the page talks to RetroArch through a pipe each game's launcher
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
remaps folder the first time it sets up a game for that core. On Beetle the DualShock starts in
analog mode; on the other three it may start in digital mode, and the core's
analog toggle combo switches it.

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
browser is usually signed in to the site already, so the key is a copy and a
paste. All three are checked before anything is kept.

The password is used **once**, to get the Connect token RetroArch signs in
with, and is not stored. The key is what lets DeckyEmu read your progress:
RetroAchievements only answers a tool's questions about it with that key. The
page goes over your home network without encryption, the same as a file
transfer, so use it on a network you trust. Signing out forgets the token and
the key.

**Hardcore mode is off by default**, which is a deliberate disagreement with
RetroArch — it defaults to on. Hardcore disables save states, rewind, slowdown
and cheats, which is most of how a handheld gets played. Turning achievements on
isn't a request to give that up. Switch it on yourself if you want unlocks to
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
and the DeckyEmu page links to it. A game shows
them once it has been launched with achievements on, which is when RetroArch
identifies it.

### Why some of my cores can't do achievements

Achievements work by watching emulated memory. Most cores allow it; if one
can't, RetroArch says so when the game starts, and that system needs another
core.

The tab lists the cores whose `.info` file says they support it, and the rest
as not stated. Most of those work too: a core whose file says it has no memory
map has still unlocked achievements, because RetroArch can read the console's
memory without one. So the tab never calls a core unsupported; only RetroArch's
notice at launch is sure.

> **Note:** your token is treated like your SteamGridDB key — stored in the
> plugin's settings, never sent to the frontend, and the launch override file
> carrying it is `0600`.
