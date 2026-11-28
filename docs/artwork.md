# Artwork

Where your cover art comes from, how a wrong match gets avoided, getting a
SteamGridDB key in without a keyboard, and game details from IGDB.

Back to [the README](https://github.com/elpendor/deckyemu#readme).

## Where the art comes from

You have two sources, and the setting defaults to **Auto** — SteamGridDB first,
falling back to libretro.

**libretro thumbnails** need no setup and no API key. They're scans of the
physical box, so their shape varies by console while Steam's capsule slot is
600x900 portrait. A scan far off that shape gets redrawn to fit rather than
stretched: whole, centred, at its true proportions, on a blurred copy of itself.
Art already made for the slot is passed through untouched, whichever source it
came from.

libretro is also how a game gets recognised in the first place: a file named the
way libretro names it is an exact match, and that name is what SteamGridDB is
then searched for. The thumbnails come from thumbnails.libretro.com, or from the
libretro-thumbnails repositories on GitHub when that server doesn't answer.

**SteamGridDB** is optional and gives you purpose-made Steam art — capsule, wide
header, hero and logo.

Until you save a key, Auto amounts to libretro every time. So the default costs
you nothing and starts using the better source the moment there is one.

### Why a wrong cover gets thrown away

SteamGridDB's search is fuzzy and confidently wrong. Search it for a platformer
and it'll happily hand you a sequel on a different console.

So candidates get scored on title and release era, and a weak winner is
discarded in favour of libretro's thumbnail. Below the threshold you get nothing
at all, because no artwork beats the wrong artwork.

The title it chose is shown next to the preview, so a bad match is visible
rather than silent.

## Getting a SteamGridDB key in

Typing a long API key on a touchscreen is miserable, so this is three steps and
none of them need the keyboard:

1. **Sign in to SteamGridDB.** Use DeckyEmu's own sign-in button, not
   SteamGridDB's *Login via Steam* — Steam's in-app browser ignores that one.
   You'll end up on a blank page. That's the sign-in finishing, not an error.
2. **Open the API key page.** Hold on the key until Steam's context menu appears
   and choose Copy.
3. **Paste key and save.** Nothing else to press.

If you'd rather type it, **Or type the key** is a plain field, saved when you
tab away.

> **Note:** your key gets validated against SteamGridDB before it's saved, so a
> truncated paste is caught immediately. It's never sent back to the UI
> afterwards.

## Game details from IGDB

Steam leaves a non-Steam game's **Game Info** tab nearly empty. Sign in to IGDB
under **Settings → Metadata** and each game's tab shows its description,
developer, publisher, release date and features, the way a Steam game's does.

IGDB signs in through a Twitch application, which you make once on your phone or
PC. **Sign in to IGDB** shows a QR code. The page it opens walks you through
making the application and takes its client ID and secret. Twitch asks for
two-factor sign-in to be turned on first.

A game is looked up as soon as it's added, in the background, and kept after
that. Next to the details, the tab lists the game's features the way
Steam does, including **Achievements** once RetroAchievements has identified
the game, and **Cloud Saves** while DeckyEmu backs its saves up after play. Games added before you signed in are looked up when you open their page,
or all at once with **Fill in what's missing**.

If a game shows the wrong details, often from a remake or a fan mod with the
same name, open its editor (**DeckyEmu → Edit** on the game's page) and press
**Change** under **Game details**. Each entry in the list shows its year,
systems and kind, so the original is easy to find. The game you pick is kept,
and later lookups never replace it. **Show no details for this game** leaves
the tab empty.

Choosing a game's artwork with **Choose the right game** looks its details up
again by that game's name, so fixing a wrong match there fixes both. Details
you picked by hand stay as they are.

**Remove IGDB sign-in** clears the details that were looked up automatically.
Games whose details you chose in their editor keep them.

## Filling in what's missing

The **Missing** section under **Settings → Metadata** counts the games without
some of their artwork, and, once IGDB is signed in, the games without details.
**Fill in what's missing** goes through them one at a time. It only fills empty
artwork slots, so art you picked by hand stays. When it's done, it lists any
game nothing close enough was found for.
