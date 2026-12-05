# Adding an emulator DeckyEmu does not ship

DeckyEmu installs a fixed set of emulators. Any other emulator can still be
*set up* for you, with its system, file extensions, launch arguments and
firmware layout, by importing a small file that describes it.

Nothing outside the set is linked to or named as a download here. A definition
is something you bring.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

## Using one

1. Press **Send from a phone or computer** in the Quick Access panel and send
   the `.deckyemu.json` from your phone or laptop. The suffix makes the panel
   offer **Import** instead of **Add**.
2. Press **Import**. You get a confirmation first, showing what the definition
   will install and every directory it may write to.
3. Read it, then confirm.
4. The emulator appears under **Emulators**, alongside the built-in ones.

You can also start from **Emulators → Install an emulator → Import a
definition**, which lists every `.deckyemu.json` waiting in your transfer
folder, including ones you sent in an earlier session. That dialog has its own
**Send from a phone or computer** button, so you can send and import a
definition without leaving it.

Importing takes the file out of your transfer folder, because DeckyEmu keeps
its own copy.

> A definition that's *refused* stays where it is. It's still the only copy on
> your Deck, and the reasons it was refused tell its author what to change.

None of this needs Desktop Mode or typing on the Deck.

## After importing

The row behaves like any other. Its buttons depend on how the definition says
the emulator is obtained:

| Button | When |
|---|---|
| **Download** | The definition names a source and the emulator isn't installed |
| **Folder** | The definition is `byo`: pick the binary you already have |
| **Bin** | Uninstall what was installed, keeping the definition |
| **Eraser** | Remove the definition, uninstalling the emulator with it |

An imported entry is never marked *verified*, because it hasn't been tested with
DeckyEmu.

## Writing one

A definition is JSON. Below is a template, not a working setup for any
emulator, since the id, paths and arguments depend on which emulator you have.

`format` is the one field about the file and not the emulator. It says which
version of this format you wrote the definition in, so a DeckyEmu too old to
read it says so plainly instead of reporting the first field it doesn't
recognise.

> Put `2` unless you know you need `1`. Format 2 adds omitting `args`, patterns
> and `{"dir": …}`/`{"file": …}` in `saves`, and a `game_config` that takes its
> file from `setup`. A definition using any of them under `"format": 1` is
> refused here, so it can't confuse an older Deck.

```json
{
  "format": 2,
  "id": "my-emulator",
  "name": "My Emulator",
  "summary": "Nintendo Switch.",
  "source": {
    "kind": "github",
    "repo": "owner/name",
    "asset": "^Thing-Linux-v[0-9][0-9A-Za-z.+-]*-steamdeck\\.AppImage$"
  },
  "root": [".config/my-emulator", ".local/share/my-emulator"],
  "platform": "Nintendo - Switch",
  "args": "-g {rom}",
  "fullscreen_args": "-f",
  "note": "Shown in the panel as a caveat.",
  "firmware": [
    {
      "name": "Console keys",
      "note": "Your own dump. Nothing decrypts without it.",
      "match": "(?i)^prod\\.keys$",
      "expects": "The file must be named exactly prod.keys.",
      "dest": ".local/share/my-emulator/keys"
    }
  ]
}
```

## Fields

You need `id`, `name`, `summary`, `source` and `args`. You can leave `args` out
when `game_config` or `game_beside` passes the game instead. Everything
else is optional.

`py_modules/emulator_catalog/schema.py` is the authority. The importer names
every problem it finds, so the quickest way to get a definition right is to
import it and read what comes back.

| Field | |
|---|---|
| `id` | Lowercase letters, digits, `-` and `_`. Becomes a directory name. Don't change it after sharing one: it's what an installed emulator is recorded under. |
| `name` | What the panel shows. |
| `summary` | One line. Say which system it runs. |
| `source` | How the emulator is obtained. See below. |
| `args` | How to launch a game. `{rom}` is where the ROM path goes. Leave it out entirely for a port that takes the game through `game_config` or `game_beside`. |
| `fullscreen_args` | The switch that starts fullscreen. Omit if it has none. |
| `root` | The directory under your home the emulator owns, or a list. Everything the definition writes must sit inside one. It can be a list because emulators following the XDG layout split their files: settings under `~/.config/<name>`, saves and keys under `~/.local/share/<name>`. |
| `saves` | Where it keeps save data, relative to home, so the backup carries it off the device. Each path must sit inside a `root`. A filename may be a `*` or `?` pattern, for a program that numbers its saves: `…/controllerPak_file_*.sav` instead of sixteen lines. The directory holding it becomes the save's place, and only matching names are carried, so a Deck with none of them still knows where they go. An entry may be written as `{"dir": …}` or `{"file": …}` instead of a bare path, and **should be, for a single file**. Otherwise its kind is read off the disk, and a restore runs on the Deck that's missing the file. Omit `saves` entirely and that whole directory is backed up, which suits an emulator that only reads ROMs off the disk, and not one that installs games into itself. |
| `saves_except` | What to leave behind, inside `saves` or inside the directories an entry that declares none owns. A plain name, a `*`/`?` pattern, or a directory and everything under it when it ends in `/`, such as `logs/`, `*.log` or `sentry/`. Matched wherever it appears. Use it for the caches and crash dumps a program leaves among the saves, and for a config that binds a controller by device id, which breaks the pad when restored onto another Deck. |
| `platform` **or** `databases` | What it plays. `databases` takes libretro system names, e.g. `["Sony - PlayStation"]`, and gives you extensions, boxart and collection grouping at once. `platform` is for systems libretro has no database for. One or the other, never both. |
| `firmware` | Files the user must supply. See [below](#firmware-and-keys). |
| `note` | A caveat shown in the panel. |
| `setup` | Configuration written once, just after installing, such as controller bindings or skipping a first-run wizard. Every path it writes must sit inside a `root`. The formats it understands are in `py_modules/emu_config.py`; `json-flat` is for a settings file whose keys contain dots at the top level, like `"backend.option": true`. This is the most complex field, and the one to check most carefully against a real install, since it edits a file the emulator owns. |
| `installed_args` | How to start a title the emulator has already installed, when a file path won't do it. `{title}` is the title id. |
| `command`, `env` | The binary to run inside a flatpak when it isn't the one the manifest names, and any environment it needs. |
| `aliases` | Extra names to match when suggesting arguments for a hand-registered binary. |
| `cannot_open` | Extensions to subtract from the list `databases` derives. That list describes a *system*. This is for a format this particular emulator doesn't read. |
| `changes_disc` | `true` when the later discs of a multi-disc game are reachable once the first is running, so only the first is added. |
| `splits_args` | `true` when the emulator's own launcher word-splits what it's handed, so a path with a space in it arrives as several. |
| `game_content` | Where it reads each game's updates and DLC: `{"format": "ryujinx", "path": <directory relative to home>}`. Gives the game editor a row for adding them. |
| `motion` | How it reaches the Deck's gyro: `{"server": {…}}`. The server is fetched the way a helper is and serves the sensors over cemuhook, so the controller stays Steam's. |
| `seed` | Files a flatpak ships where the application can't find them, as `{source inside the flatpak's files directory: destination relative to home}`. Flatpak sources only. |
| `recipe` | Version of the launch arguments. Bump it when you correct `args` or `fullscreen_args`, or the correction reaches nobody who already installed it. |
| `source_moved` | `{"recipe": <number>, "note": <sentence>}`, set when `source` starts naming a different place, so an install that came from the old one is told. |
| `verified` | `true` once the launch arguments were confirmed against the emulator, not just read off its help text. Leave it out and the panel says so, because several emulators silently ignore an argument they don't know. |
| `workarounds` | Corrections for bugs in the emulator itself, each one a switch. The panel calls them **fixes**; the key keeps its older name because it's written into records already on people's devices. Unlike everything above, a fix is *temporary*: it must name the upstream issue or pull request that will retire it and say what it costs in the user's terms, and it's off by default. Configuration this emulator always needs belongs in `env`, `layout` or `setup` instead. The fields are in `py_modules/emulator_catalog/schema.py`. An imported definition may not use a fix that patches the emulator's files. |
| `port` | `true` for a native port of one game rather than an emulator for a system. It's listed under **Ports** instead of **Emulators**; installing, setup and launching work the same. |
| `needs` | For a `port`, the one file it plays: `{"what": <a line shown wherever the port is>, "extensions": [...], "id": {"at": <byte offset>, "is": [...]}, "sha1": [...]}`. A port covers one game, so the extensions its system's cores declare are wrong for it in both directions. `id` reads bytes at a fixed offset and decides whether to offer the port at all; a file that reads as another game isn't offered, one that can't be read still is. `sha1` lists the dumps the port accepts (most of these projects publish that list) and is checked only once `id` has matched, so a wrong dump is flagged while the user is still looking at the file, not by the port after a long first launch. Neither may be declared beside a compressed extension, since neither survives compression. |
| `game_config` | For a program that reads its game from its own settings file instead of the command line. `{"format": "json-flat", "path": <file under a root>, "keys": {key: value}}`. `{rom}` in a value becomes the game's path, written each time a game is saved onto it. With this, `args` may be left out. `format` and `path` may be left out too when `setup` names one file, which is usually the same file: `setup` seeds a recommendation once and leaves what the user changed, while this is rewritten on every save. |
| `first_run` | Arguments for the run that sets a port up: `{"args": "{rom}", "unless": [<file names>]}`. Passed only while none of those files exist beside the program, so a port that builds its own archive from a dump asks for it only once. |
| `game_beside` | `true` for a program that looks for its game in the directory it runs in instead of taking a path: the game is linked in and the program runs there. `{"as": <name>}` where it insists on one filename. |
| `game_picker` | `true` when the port asks for its game through a file picker instead of a path. The picker is answered with the game the shortcut was made for, since a controller can't navigate it. |
| `menu_key` | The key that opens the port's own menu, e.g. `esc`. Reached by holding Select and pressing Start. |
| `menu_modifier` | The button held instead of Select, for a port of a console that uses Select. The pad is taken from the game while the chord is held. |
| `hotkeys` | Further keys on the pad while that button is held, as `{button: key}` in `gptokeyb2`'s names, e.g. `{"y": "f5"}`. |
| `plays` | The game a port plays, for the shortcut's name. Used only when nothing else identified the file. A ROM libretro knows is named from libretro, like any other game. |

### `source`

```jsonc
{ "kind": "byo" }                                  // you supply it and point at it
{ "kind": "flatpak", "id": "org.example.App" }     // installed from Flathub
{ "kind": "github", "repo": "owner/name",          // taken from the latest release
  "asset": "^…\\.AppImage$" }
```

A release that ships the program inside a zip adds `"extract"`, a regex matching
the file to run, and `"unpack": true` where the whole archive must come out
because the program has data folders beside it.

> Take that name from the release asset, not from the project's readme. The two
> drift apart, and a pattern that matches nothing leaves a folder that looks
> installed and an entry that never appears. If an install fails, the error lists what the
> archive actually held.

Add `"host": "git.example.com"` to a `github` source for a project that left
GitHub and self-hosts the same releases API. Its old repository answers HTTP
451, so no asset pattern reaches it. `host` is a host name, not a URL.

## Several in one file

Usually a file holds one definition, as described above. A file may instead
hold a list, so a dozen definitions take one **Import**:

```jsonc
{
  "format": 2,
  "definitions": [
    { "id": "some-emulator", … },
    { "id": "some-port", "port": true, … }
  ]
}
```

Emulators and ports can share a file or not. A port is a definition with
`"port": true`, and nothing else about it differs.

Every entry is validated on its own and stored under its own id, so if one is
bad, the rest still import. An id already imported is
refused unless the user presses **Replace**, and the confirmation says which
entries that would be. A file with a refused entry stays in the transfer folder;
one that imported cleanly is taken out of it.

## Firmware and keys

`firmware` is a list of files the emulator needs and DeckyEmu will never
supply. Each entry becomes a row under **BIOS & firmware** saying whether it's
present, and files sent over **Transfer** are matched to it by name.

| Key | |
|---|---|
| `name` | Required. What the row is called. |
| `note` | What it is and whether a game runs without it. |
| `match` | A regex the sent filename must match. |
| `expects` | What to tell someone whose file was rejected. Required whenever `match` is set, because otherwise the only explanation is the pattern itself. |
| `optional` | The emulator runs without it, so its absence isn't a warning. |
| `dest` | Where to copy it, relative to home. Must sit inside a `root`. |
| `manual` | Instead of copying: what to tell the user to do themselves. |
| `detect` | `{"path": "…", "label": "installed"}`: a folder that, when not empty, means the file is there. Use with `manual`. |
| `sizes`, `lower_ext` | Byte sizes a valid file may have; lowercase the extension before matching. |

An imported definition may use **`dest`** or **`manual`**, and not the routes
that drive an emulator's own installer.

Some firmware can't be copied into place, such as a few hundred encrypted files
registered into a content cache under hashed names. For those, use `manual`
plus `detect`: report whether it's there and say where the menu is, without
claiming to install it. Report it even though it can't be installed, because a
missing file otherwise looks like a game failing to boot.

## Getting it right

Anchor your `asset` pattern. Releases carry `aarch64` builds next to `x86_64`
ones, and `.zsync` delta files next to the real ones. The wrong pick installs
without complaint and fails when it runs, with nothing naming the cause. Match the
whole filename with `^` and `$`, and leave room for the version to move.

Test `args` and the fullscreen switch together, because they interact. On more
than one emulator, `<emu> -f <rom>` opens the game list instead of the game,
because the flag swallows the path, while `<emu> -f -g <rom>` works. Several
emulators silently ignore arguments they don't understand, so a wrong recipe
looks like nothing happening, not like an error.

Get `root` and `dest` from a real run. Start the emulator once and look at what
it creates under `~/.config`, `~/.local/share` and `~/.cache`. Don't take paths
from its source code, because the build you have often writes somewhere else.

The **BIOS & firmware** section shows the destination it would use for each
file, so you can see a wrong one.

## What is refused

DeckyEmu carries out a definition as a list of actions, with your user's
privileges. One you import was written by whoever gave it to you, and DeckyEmu's
authors haven't reviewed it.

It may install the emulator it describes. Refusing that wouldn't make you safer:
you'd download the same build by hand and point at it again on every update,
trusting the same people.

Everything beyond installing that emulator is refused:

- Deleting. No `removes`, no `data`. Installing an emulator never needs to
  delete directory trees.
- A second binary. No `helper`, which would be arbitrary code beside the
  emulator that the definition didn't describe. A definition may still *ask for
  motion* with `"motion": {"dsu": true}`, which only says the emulator speaks
  the gyro protocol. DeckyEmu supplies the server itself, and a definition that
  names one (a repository, a download) is refused for the same reason as
  `helper`.
- Editing the emulator. A definition may carry *fixes*, switchable corrections
  for bugs in the emulator that each name the upstream fix that will retire
  them, but not one that patches the emulator's own files. That would give the
  same power as `helper`, by rewriting a binary instead of fetching one.
- Downloading firmware. No `fetch`. Firmware is your own dump, and a definition
  shouldn't offer to fetch it.
- Writing outside its `root`. "Somewhere under your home" isn't enough, because
  your home also holds Steam's data and your ssh keys.
- Replacing a built-in emulator. If the `id` matches one DeckyEmu ships, the
  built-in entry wins and the import is refused.

> These limits control what a definition can *reach*, not whether its author
> meant well. Read the file before importing it. It's a few lines of plain
> text.

## Updating and removing

Importing a definition whose `id` is already in use asks before replacing it,
because you may not be able to get the old one again.

The **eraser** button removes a definition and uninstalls whatever it installed.
It does both, in that order, because once the definition is gone there's no row
left to uninstall from, and the emulator would sit on disk with nothing able to
reach it.

Games already added to Steam keep their launcher scripts, and re-importing
brings everything back.

Definitions live in DeckyEmu's settings directory, one file per emulator, and
survive a reset that clears emulators.

## When it does not work

| Symptom | Likely cause |
|---|---|
| No **Import** button on the sent file | The name must end `.deckyemu.json` |
| The import is refused with a list | Each line names one rule; the importer says which field and why |
| The emulator never appears | The definition failed to load. The Emulators tab lists refusals |
| No ROM matches it | `databases` or `platform` names a system with no known extensions |
| A game opens the emulator but no game | `args` is wrong. See [getting it right](#getting-it-right) |
| It starts in a window | `fullscreen_args` is wrong, or the emulator uses a setting instead of a flag |
| Installed but dies immediately | The `asset` pattern took the wrong architecture |
| Refused: does not match the checksum | The download arrived damaged. Where the release publishes a checksum, it's verified before anything is unpacked. Try again |
| Nothing in the download is named like… | The `extract` pattern matched no file. The message lists what the archive held. Take the name from there, not from the project's readme |
| Firmware row says missing when it is not | `detect.path` or `dest` doesn't match where the emulator really keeps it |
