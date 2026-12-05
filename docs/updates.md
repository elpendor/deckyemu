# Updates and problems

Keeping DeckyEmu current, and what to send when something goes wrong.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

## Updates and what changed

The **Updates** tab shows which build you're running, checks GitHub for a newer
one, and installs it.

It also shows **what's new** in the release on offer, or in the build you're
running when there's nothing newer.

The notes come from commit subjects and are grouped under New, Fixed, Faster
and Under the hood. They ship inside the build as well as on the release,
so you can read your running version's changelog with no network at all.

The download is checked against the digest published with the release, then
installed beside the version you're running, which is kept so you can go back.
DeckyEmu restarts into the new version, and its tab is replaced in place. If
the new version fails to start three times, the one before comes back
automatically. The library tile can also go back by hand.

The plugin version hands the checked download to Decky instead, which installs
it with its own prompt.

### When it checks

A dot appears on DeckyEmu's Quick Access tab when a newer release exists.
DeckyEmu is distributed from its own GitHub releases, so nothing else will tell
you.

The panel then shows the new version at the top. Press **See what's new** and
you get its notes and an **Update** button in a dialog over the panel, so you
can install without going to the settings page. That works even when a Steam
update has left the settings page unable to open. If the tab itself is gone,
the **DeckyEmu** tile in your library can update too.

Opening the Quick Access panel runs the check that decides what you see. The
answer is cached for an hour, so opening the panel
twenty times in an evening asks GitHub once. The cache survives a restart, so it
doesn't start over every time DeckyEmu does.

There's also a background check every six hours, for a Deck left on the library
screen with the panel never opened.

> Don't rely on that one. It counts time your Deck is *awake*, and a Deck
> usually suspends instead of shutting down. An hour of play a night reaches the second
> check nearly a week later. It does run once immediately whenever DeckyEmu
> starts, which is why a reboot shows you a current answer straight away.

None of this downloads anything. The check only reads the releases page. Press **Check for updates** on that tab to force one past the cache
whenever you want a definite answer.

## Which build you are running

The **Diagnostics** tab shows two versions, which can differ:

| | |
| --- | --- |
| **Installed on this Deck** | The version installed |
| **Running in Steam** | The interface Steam is showing |

Steam keeps the interface it already loaded until it restarts, so after an
update these two can differ. The tab tells you when they do, and to restart Steam.

Check this first when anything misbehaves. It sits next to the report, not
under Updates, for that reason.

## A game that closes as soon as it starts

If a game closes within half a minute of starting, DeckyEmu opens a dialog
saying why. A game that crashes later, or on the way out of its own Quit,
says nothing; its launch log still has what happened. When it recognises the cause (a missing
core, missing BIOS, firmware or keys, a game file that won't open) it says
what to do. It always shows the exit code, the emulator's last messages and
where the full log is, and its Send a report button opens
**Report a problem**.

Quitting a game yourself never opens it, whether through Steam's Exit game
or the emulator's own menu.

On a PC with an NVIDIA card, flatpak programs use their own copy of the
driver, and it has to match the system's driver exactly. A system update can
leave that copy behind, and a game would then run without your graphics
card. DeckyEmu checks this before the game starts. **Update driver**
downloads the matching copy from Flathub, a few hundred megabytes, and then
starts the game. **Start anyway** lets the game try without it.

## Reporting a problem

Press **Diagnostics → Report a problem**. It gathers what a bug report needs and
shows it on another device:

1. Scan the QR code with your phone, or type the short address and six digits on
   anything with a keyboard.
2. Read it.
3. Copy the text and paste it into the issue.

It carries your plugin version and build, what RetroArch is and how it got
installed, which emulators you have registered, how many games are in your
library and under which systems, your settings, the last 200 lines of the log,
and **what the emulator said the last time you launched a game**.

That output explains a game that starts and then quits. Launching from DeckyEmu
hides the emulator's on-screen messages, including the one that would say a
BIOS had moved or a ROM was gone. So every launch keeps what the emulator wrote,
one file per game, overwritten each time the game starts, and the most recent
one goes with your report.

### What gets struck out

Your SteamGridDB key, your RetroAchievements token, the transfer token, your
RetroAchievements username, and the names and paths of your games.

They're removed by value across the whole text, because the log names games as
it works, so removing the library listing alone wouldn't be enough.

Settings are reported only if they're on a list of what *may* be reported, so a
setting added later stays out until somebody adds it to the list.

> Two things can't be caught, because neither is a value DeckyEmu knows: a game
> you tried but never added, and a title too short to strike without mangling
> the rest of the report. Read the report before you paste it.

Your report is kept in memory and deleted when the transfer server stops, after
half an hour idle or when you press **Done, and stop sharing now**.
