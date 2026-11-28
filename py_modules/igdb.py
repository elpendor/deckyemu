"""Game details from IGDB, for a shortcut's Game Info tab.

IGDB is Twitch's, and signs in with a Twitch application's client id and
secret, traded here for an app token that lasts about two months. The token is
kept in settings with its expiry and replaced when IGDB answers 401.
"""

import time

import appenv
import net
import sgdb
import vendored_difflib as difflib

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
GAMES_URL = "https://api.igdb.com/v4/games"

# IGDB game_modes ids to Steam store category ids: single-player, multi-player,
# co-op. Full controller support is true of everything launched from here.
_MODE_CATEGORIES = {1: 2, 2: 1, 3: 9}
CONTROLLER_CATEGORY = 28

# Before a platform name is compared, drop the maker in front of it.
_MAKERS = ("nintendo", "sega", "sony", "atari", "nec", "snk", "bandai", "microsoft")

# IGDB's game_type: 0 is a main game, 5 a mod (a ROM hack, usually).
MAIN_GAME, MOD = 0, 5

#: Bumped when matching changes, so games matched the old way are asked again.
MATCH_VERSION = 2

_FIELDS = (
    "name,summary,first_release_date,game_modes,platforms.name,game_type,total_rating_count,"
    "involved_companies.developer,involved_companies.publisher,"
    "involved_companies.company.name,franchises.name"
)


def fetch_token(client_id, client_secret):
    """(token, expires_at, error). The error is a sentence for the user."""
    reply = net.post_json(TOKEN_URL, {
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "client_credentials",
    })
    if reply is None:
        return "", 0, "Twitch could not be reached."
    token = reply.get("access_token") or ""
    if not token:
        message = reply.get("message") or "Twitch refused that client ID and secret."
        return "", 0, message[:1].upper() + message[1:]
    # A minute early, so a token is never used in its last seconds.
    return token, int(time.time()) + int(reply.get("expires_in") or 0) - 60, ""


def query(client_id, token, body):
    """(results or None, status). Status 401 means the token is no good."""
    headers = {"Client-ID": client_id, "Authorization": "Bearer " + token,
               "Accept": "application/json"}
    payload, status = net.post_text(GAMES_URL, body, headers)
    return (payload if isinstance(payload, list) else None), status


def _platform_key(name):
    words = (name or "").lower().split()
    if len(words) > 1 and words[0] in _MAKERS:
        words = words[1:]
    return sgdb._normalize_title(" ".join(words))


def _system_keys(system):
    """`Sega - Mega Drive - Genesis` -> {megadrive, genesis}."""
    parts = (system or "").split(" - ")[1:] or [system or ""]
    return {_platform_key(part) for part in parts if part}


def _on_system(candidate, keys):
    for platform in candidate.get("platforms") or []:
        for part in (platform.get("name") or "").split("/"):
            if _platform_key(part) in keys:
                return True
    return False


def search_body(title):
    term = sgdb._TAG_RE.sub("", title or "").replace('"', " ").strip()
    return 'search "%s"; fields %s; limit 20;' % (term, _FIELDS)


def by_id_body(igdb_id):
    return "fields %s; where id = %d;" % (_FIELDS, int(igdb_id))


def ranked(candidates, title, system):
    """[(score, candidate)], the likeliest first.

    The title decides; being on the game's system breaks ties, and being only
    on other systems counts against it, so a port isn't preferred.
    """
    target = sgdb._normalize_title(title)
    keys = _system_keys(system)
    rows = []
    for candidate in candidates or []:
        name = sgdb._normalize_title(candidate.get("name") or "")
        if not name or not target:
            continue
        exact = name == target
        score = 1.0 if exact else difflib.SequenceMatcher(None, target, name).ratio()
        if keys and candidate.get("platforms"):
            score += 0.05 if _on_system(candidate, keys) else -0.1
        # An exact title beats a near one wherever it came out: a sequel on
        # the right system is the wrong game. Then a hack loses to what it
        # hacks, which normalizing can make it share a name with, and the
        # original beats its remakes and the obscure beats nothing.
        kind = candidate.get("game_type")
        rank = (exact, kind != MOD, score, kind == MAIN_GAME,
                candidate.get("total_rating_count") or 0)
        rows.append((rank, score, candidate))
    rows.sort(key=lambda row: row[0], reverse=True)
    return [(score, candidate) for _rank, score, candidate in rows]


def best_match(candidates, title, system):
    """The candidate this game is, or None when none is close enough."""
    rows = ranked(candidates, title, system)
    if not rows or rows[0][0] < sgdb._MIN_SCORE:
        appenv.logger.info("IGDB: no match for %r (best %.2f)", title, rows[0][0] if rows else 0.0)
        return None
    return rows[0][1]


# IGDB's game_type, for telling apart entries that share a name.
_KINDS = {1: "DLC", 2: "expansion", 3: "bundle", 4: "expansion", 5: "mod",
          6: "episode", 7: "season", 8: "remake", 9: "remaster",
          10: "expanded edition", 11: "port", 12: "fork", 13: "pack", 14: "update"}


def _year(candidate):
    stamp = candidate.get("first_release_date")
    return time.gmtime(int(stamp)).tm_year if stamp else 0


def describe(candidate, system=""):
    """One row of the picker: what tells this entry from its namesakes.

    The game's own system leads its list of platforms, where IGDB has it.
    """
    keys = _system_keys(system) if system else set()
    names = [p.get("name") for p in candidate.get("platforms") or [] if p.get("name")]
    own = [n for n in names if any(_platform_key(part) in keys for part in n.split("/"))]
    return {
        "id": candidate.get("id") or 0,
        "name": candidate.get("name") or "",
        "year": _year(candidate),
        "platforms": own + [n for n in names if n not in own],
        "kind": _KINDS.get(candidate.get("game_type"), ""),
    }


def details(candidate):
    """What the Game Info tab shows, from one IGDB game."""
    developers, publishers = [], []
    for involved in candidate.get("involved_companies") or []:
        name = ((involved.get("company") or {}).get("name") or "").strip()
        if not name:
            continue
        if involved.get("developer") and name not in developers:
            developers.append(name)
        if involved.get("publisher") and name not in publishers:
            publishers.append(name)
    categories = [_MODE_CATEGORIES[m] for m in candidate.get("game_modes") or []
                  if m in _MODE_CATEGORIES]
    categories.append(CONTROLLER_CATEGORY)
    return {
        "version": MATCH_VERSION,
        "igdb_id": candidate.get("id") or 0,
        "name": candidate.get("name") or "",
        "summary": (candidate.get("summary") or "").strip(),
        "developers": developers,
        "publishers": publishers,
        "franchises": [f.get("name") for f in candidate.get("franchises") or [] if f.get("name")],
        "release": int(candidate.get("first_release_date") or 0),
        "categories": categories,
        # For saying which game the details are from.
        "platforms": describe(candidate)["platforms"],
        "kind": describe(candidate)["kind"],
    }
