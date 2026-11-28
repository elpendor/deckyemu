"""Small blocking HTTP helpers, meant to be run through an executor.

Deliberately stdlib-only: the plugin sandbox's third-party packages vary
between Python builds, and none of this needs more than urllib.
"""

import base64
import http.client
import json
import os
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request

import appenv

USER_AGENT = "DeckyEmu/1.0 (+https://github.com/elpendor/deckyemu)"
DEFAULT_TIMEOUT = 20

# A JSON reply that is not small is a reply from something that is not the API
# we asked, so it is capped rather than read into memory unbounded.
_MAX_JSON_BYTES = 64 * 1024

# A Python can carry its own CA store, and one that ships frozen can be
# older than the operating system's. That is not academic: thumbnails.libretro.com
# is served under a recent Let's Encrypt root which the bundled store may not
# know, so artwork lookups fail with CERTIFICATE_VERIFY_FAILED while other hosts
# on newer chains keep working. The OS trust store is the more current of the
# two, so fall back to it rather than turning verification off.
_SYSTEM_CA_FILES = (
    "/etc/ssl/cert.pem",
    "/etc/ssl/certs/ca-certificates.crt",
    "/etc/pki/tls/certs/ca-bundle.crt",
)

# Set once we discover the default context cannot verify a host we need.
_fallback_context = None
_fallback_checked = False

# Held while that discovery is made. Artwork probes several candidate names at
# once, so without it the threads race: `_fallback_checked` went up before
# `_fallback_context` was assigned, every thread already inside a cert failure
# read "somebody has dealt with this" while the context was still None, and gave
# up instead of retrying. Five thumbnail probes died that way on the first
# lookup of every session, in every log, reported as "no artwork found".
_fallback_lock = threading.Lock()


def _ensure_fallback_context():
    """The OS trust store context, discovered once. None if there is none.

    Callers arriving during the discovery wait for it and get the answer, rather
    than concluding from `_fallback_checked` alone that there is nothing to wait
    for.
    """
    global _fallback_context, _fallback_checked
    with _fallback_lock:
        if not _fallback_checked:
            _fallback_checked = True
            _fallback_context = _system_ca_context()
        return _fallback_context


def _system_ca_context():
    for path in _SYSTEM_CA_FILES:
        if not os.path.isfile(path):
            continue
        try:
            context = ssl.create_default_context(cafile=path)
        except (OSError, ssl.SSLError) as error:
            appenv.logger.warning("Could not load CA bundle %s: %s", path, error)
            continue
        appenv.logger.info("Using system CA bundle %s for TLS verification", path)
        return context
    appenv.logger.error(
        "No usable system CA bundle found; HTTPS requests to some hosts may fail"
    )
    return None


def _is_cert_error(error):
    if isinstance(error, ssl.SSLCertVerificationError):
        return True
    return isinstance(getattr(error, "reason", None), ssl.SSLCertVerificationError)


def _urlopen(request, timeout=DEFAULT_TIMEOUT):
    """urlopen that retries against the OS trust store on a cert failure."""
    if _fallback_context is not None:
        return urllib.request.urlopen(request, timeout=timeout, context=_fallback_context)

    try:
        return urllib.request.urlopen(request, timeout=timeout)
    except (urllib.error.URLError, ssl.SSLError) as error:
        if not _is_cert_error(error):
            raise
        context = _ensure_fallback_context()
        if context is None:
            raise
        return urllib.request.urlopen(request, timeout=timeout, context=context)


def is_web_url(url):
    """Whether `url` is something to fetch over the network at all.

    urllib understands `file:` and `ftp:` as well as HTTP, so a URL that did not
    come from us decides which handler runs. Every URL here that is not a
    constant arrives from a release API -- ours, a self-hosted forge named by an
    imported definition, or SteamGridDB -- and `file:///etc/passwd` in an asset's
    download field would otherwise be honoured as a download. `_once` has
    refused non-HTTP since it was written; the two readers below did not.
    """
    parsed = urllib.parse.urlsplit(url or "")
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _request(url, headers=None, method="GET"):
    request = urllib.request.Request(url, method=method)
    request.add_header("User-Agent", USER_AGENT)
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    return request


# Probing artwork means a dozen to two dozen requests to the same host in a row,
# and urllib opens a new connection -- and so a new TLS handshake -- for every one
# of them. Measured against thumbnails.libretro.com that is 838ms per probe
# against 330ms when the connection is reused, and it is most of the wait behind
# "Looking up name and artwork".
#
# Per thread, because http.client connections cannot be shared and the probe pool
# runs several at once. Keyed by host so a redirect elsewhere does not reuse the
# wrong socket.
_connections = threading.local()


def close_connections():
    """Drop this thread's kept-alive connections."""
    pool = getattr(_connections, "pool", None)
    if not pool:
        return
    for connection in pool.values():
        try:
            connection.close()
        except OSError:
            pass
    pool.clear()


def _open_connection(scheme, host, timeout):
    if scheme == "https":
        # None means urllib's default context, which is what _urlopen would use
        # until a cert failure teaches it otherwise.
        return http.client.HTTPSConnection(host, timeout=timeout, context=_fallback_context)
    return http.client.HTTPConnection(host, timeout=timeout)


def _connection(key, timeout):
    pool = getattr(_connections, "pool", None)
    if pool is None:
        pool = _connections.pool = {}
    connection = pool.get(key)
    if connection is None:
        connection = pool[key] = _open_connection(key[0], key[1], timeout)
    return connection


def _discard(key):
    """Close and forget a connection, so the next attempt opens a new one."""
    pool = getattr(_connections, "pool", None)
    if not pool:
        return
    connection = pool.pop(key, None)
    if connection is not None:
        try:
            connection.close()
        except OSError:
            pass


def _once(method, url, headers=None, timeout=DEFAULT_TIMEOUT):
    """One request. Returns (status, redirect target, length), or (None, None, 0).

    A status -- any status, including 404 -- means the server answered and the
    caller can decide what it means. None means the request failed outright, which
    is the case worth logging.

    The length is `Content-Length` where the server sent one, so a caller
    asking whether a file is there learns what it weighs from the same request.
    It is here rather than in a second helper because everything that makes
    this work -- the CA fallback for a stale bundle, the retry on a
    kept-alive connection the server closed -- would have to be repeated there,
    and the copy that skipped the fallback reported every build on a working
    server as unpublished.
    """
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        appenv.logger.warning("Refusing to probe non-HTTP url %s", url)
        return None, None, 0

    key = (parsed.scheme, parsed.netloc)
    target = parsed.path or "/"
    if parsed.query:
        target += "?" + parsed.query

    sent = dict(headers or {})
    sent.setdefault("User-Agent", USER_AGENT)

    # Two attempts, because a kept-alive connection can be closed by the server
    # between requests and that only shows up as a failure on the next one. The
    # retry is on a fresh connection, so a genuinely broken host still fails fast.
    for attempt in range(2):
        connection = _connection(key, timeout)
        try:
            connection.request(method, target, headers=sent)
            response = connection.getresponse()
            location = response.getheader("Location") or ""
            length = response.getheader("Content-Length") or ""
            # Drained even for HEAD: an unread response leaves the connection
            # unusable for the next request, which would defeat the whole point.
            response.read()
            try:
                size = int(length)
            except (TypeError, ValueError):
                size = 0
            return (response.status,
                    urllib.parse.urljoin(url, location) if location else "",
                    size)
        except (ssl.SSLError, OSError) as error:
            _discard(key)
            if _is_cert_error(error) and not attempt:
                # The frozen interpreter's CA bundle is too old for this host. Same
                # fallback _urlopen makes, and it has to be made here too or the
                # pooled path would fail where the urllib one recovers. Only on
                # the first attempt: a cert error on the retry is one the OS
                # store could not fix either, and it has to be logged rather
                # than looked up again and swallowed.
                if _ensure_fallback_context() is not None:
                    continue
            if attempt:
                appenv.logger.warning("%s failed for %s: %s", method, url, error)
                return None, None, 0
        except http.client.HTTPException as error:
            _discard(key)
            if attempt:
                appenv.logger.warning("%s failed for %s: %s", method, url, error)
                return None, None, 0
    return None, None, 0


# Redirects are followed by hand because http.client, unlike urlopen, does not do
# it. Dropping that would quietly turn a moved thumbnail into "no artwork found".
_MAX_REDIRECTS = 4


def _status_for(method, url, headers=None, timeout=DEFAULT_TIMEOUT):
    """The HTTP status for a request, following redirects as urlopen would."""
    seen = set()
    for _hop in range(_MAX_REDIRECTS):
        status, location, _length = _once(method, url, headers, timeout)
        if status is None:
            return None
        if status not in (301, 302, 303, 307, 308) or not location:
            return status
        if location in seen:
            appenv.logger.warning("Redirect loop probing %s", url)
            return status
        seen.add(location)
        url = location
    appenv.logger.warning("Too many redirects probing %s", url)
    return None


def head_size(url, headers=None, timeout=DEFAULT_TIMEOUT):
    """How big `url` is, or 0 when it is not there or cannot be read.

    One HEAD, following redirects, through the same request path as every other
    probe -- which is the point: a frozen interpreter carries a CA bundle
    too old for some hosts, and only that path knows to retry against the
    system trust store.
    """
    seen = set()
    target = url
    for _hop in range(_MAX_REDIRECTS + 1):
        status, location, length = _once("HEAD", target, headers, timeout)
        if status is None:
            return 0
        if status in (301, 302, 303, 307, 308) and location:
            if location in seen:
                appenv.logger.warning("Redirect loop sizing %s", url)
                return 0
            seen.add(location)
            target = location
            continue
        return length if 200 <= status < 300 else 0
    appenv.logger.warning("Too many redirects sizing %s", url)
    return 0


def head_location(url, headers=None, timeout=DEFAULT_TIMEOUT):
    """Where `url` ends up after its redirects, or "".

    One HEAD, no body. For a server that answers a question by redirecting:
    GitHub's `/releases/latest` lands on `/releases/tag/<tag>`.
    """
    seen = set()
    target = url
    for _hop in range(_MAX_REDIRECTS + 1):
        status, location, _length = _once("HEAD", target, headers, timeout)
        if status is None:
            return ""
        if status in (301, 302, 303, 307, 308) and location:
            if location in seen:
                appenv.logger.warning("Redirect loop following %s", url)
                return ""
            seen.add(location)
            target = location
            continue
        return target if 200 <= status < 300 else ""
    appenv.logger.warning("Too many redirects following %s", url)
    return ""


def head_ok(url, headers=None):
    """True if `url` exists. Falls back to a ranged GET for servers that 405 HEAD."""
    status = _status_for("HEAD", url, headers)
    if status is None:
        # A 404 is the normal "no artwork under this name" answer and says nothing
        # worth logging; a request that got no answer at all is different, and
        # _status_for has already logged it. That distinction is why this is not
        # silent -- a TLS failure once went unnoticed as "no artwork found".
        return False
    if 200 <= status < 300:
        return True
    if status in (403, 405, 501):
        ranged = dict(headers or {})
        ranged["Range"] = "bytes=0-0"
        status = _status_for("GET", url, ranged)
        return status is not None and 200 <= status < 300
    return False


#: What an image may weigh before it is refused.
#:
#: Its own number because artwork is the one thing here fetched at a size
#: somebody else chose. SteamGridDB serves the asset as uploaded, and a hero is
#: a wide lossless PNG -- big enough that the general 12MB ceiling refused real
#: artwork a user had picked. Seen twice in one diagnostic report: the hero slot
#: came back empty with three of four slots filled and nothing said about why.
#:
#: This is a bound on what the pipeline can carry, not a claim about what
#: SteamGridDB will serve -- the bytes are base64'd into a data URI (a third
#: larger again) and handed across the websocket to the frontend, so an
#: unbounded image is a real cost on a Deck. Their published limit could not be
#: read from their docs, which are a script shell, so no number here is the
#: "correct" one and something will eventually exceed it. That is why a refusal
#: now says the size it refused rather than disappearing into an empty slot.
MAX_IMAGE_BYTES = 32 * 1024 * 1024


#: Hosts whose answers are rationed, so a request to one is worth writing down.
#:
#: GitHub allows 60 unauthenticated requests an hour **per address**, shared by
#: everything on it -- the update check, every non-Flatpak emulator's release
#: listing, the xemu disk image, each firmware fetch, and a second Deck or a
#: developer's machine on the same network.
_RATIONED = ("api.github.com",)


def _note_request(url, headers_out=None):
    """Log a request against a rationed host, and what is left of the budget.

    **Successes were invisible before this.** Only failures were logged, so the
    plugin could spend its whole hourly budget without leaving any record, and
    "why am I rate-limited when I pressed the button twice" had no answer but
    inference. It took a storm of 23 requests in fifteen seconds to notice the
    spending at all, and even then the count came from what happened to fail.

    Cheap and quiet: one line per rationed request, nothing at all for the rest
    of the web. The remaining count comes from the response's own header, so it
    is GitHub's number rather than one kept here and drifting.
    """
    try:
        host = urllib.parse.urlsplit(url).hostname or ""
        if not any(host == rationed for rationed in _RATIONED):
            return
        remaining = (headers_out or {}).get("X-RateLimit-Remaining")
        if remaining is None:
            appenv.logger.info("GitHub request: %s", url)
        else:
            appenv.logger.info(
                "GitHub request: %s (%s of the hourly budget left)", url, remaining
            )
    except Exception:  # noqa: BLE001 - a log line may never break a request
        pass


def get_bytes(url, headers=None, max_bytes=12 * 1024 * 1024, failure=None):
    """Returns (bytes, content_type) or (None, None).

    `failure`, when a dict is passed, is filled in on an HTTP error with the
    `status` and the rate-limit headers that came with it. Without it a caller
    gets None for every kind of failure and can only guess which one it was --
    which is how a refusal from the server came to be reported as no answer at
    all. Only callers that will say something different per status need it.
    """
    if not is_web_url(url):
        appenv.logger.warning("Refusing to fetch non-HTTP url %s", url)
        return None, None
    try:
        with _urlopen(_request(url, headers)) as response:
            _note_request(url, response.headers)
            payload = response.read(max_bytes + 1)
            if len(payload) > max_bytes:
                # The size and the ceiling both, because "oversized" alone
                # cannot be acted on: it does not say whether the cap is a
                # little too low or the file is absurd. This line is what a
                # diagnostic report has to explain an empty artwork slot with.
                appenv.logger.warning(
                    "Refusing download over %d bytes (read at least %d): %s",
                    max_bytes, len(payload), url,
                )
                if failure is not None:
                    failure["oversized"] = True
                return None, None
            return payload, response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        # Before URLError, which this subclasses: caught together, an answered
        # request carrying a status is indistinguishable from one that never
        # arrived. The body is deliberately not read -- GitHub's rate-limit
        # message names the caller's public address, and this text reaches the
        # log and the diagnostic report a user is asked to share.
        appenv.logger.warning("GET failed for %s: %s", url, error)
        # A refused or failed answer is still a request that was charged for --
        # the 504s that started this were counted like any other.
        _note_request(url, error.headers or {})
        if failure is not None:
            headers_out = error.headers or {}
            failure["status"] = error.code
            failure["retry_after"] = headers_out.get("Retry-After", "")
            failure["rate_remaining"] = headers_out.get("X-RateLimit-Remaining", "")
            # When the budget comes back, as a unix timestamp. GitHub sends it
            # with every rate-limited answer, and it is the only thing that
            # makes waiting the right length rather than a guess -- see
            # `rate_limit_reset`.
            failure["rate_reset"] = headers_out.get("X-RateLimit-Reset", "")
        return None, None
    except (urllib.error.URLError, OSError) as error:
        appenv.logger.warning("GET failed for %s: %s", url, error)
        return None, None


def download(url, dest, headers=None, max_bytes=512 * 1024 * 1024, on_progress=None):
    """Stream a URL to `dest`. Returns (ok, error).

    Separate from get_bytes because an emulator AppImage is a couple of hundred
    megabytes: holding that in memory on a device with 16GB shared between Steam,
    the compositor and the game is avoidable, and a download with no progress at
    all looks identical to one that has hung.

    `on_progress` is called with (bytes_so_far, total_or_zero). It is called at
    most once per chunk and must not raise.

    Writes to a `.part` file and renames, so an interrupted download can never be
    mistaken for a complete one -- which for an executable would mean a game that
    closes instantly with nothing to explain why.
    """
    if not is_web_url(url):
        return False, "That download link is not an HTTP address."

    tmp = dest + ".part"
    try:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
    except OSError as error:
        return False, "Cannot create %s: %s" % (os.path.dirname(dest), error)

    try:
        with _urlopen(_request(url, headers), timeout=60) as response:
            try:
                total = int(response.headers.get("Content-Length") or 0)
            except (TypeError, ValueError):
                total = 0
            if total > max_bytes:
                return False, "That download is %d MB, which is larger than expected." % (
                    total // (1024 * 1024)
                )

            done = 0
            with open(tmp, "wb") as handle:
                while True:
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    done += len(chunk)
                    if done > max_bytes:
                        raise OSError("download exceeded %d bytes" % max_bytes)
                    handle.write(chunk)
                    if on_progress is not None:
                        on_progress(done, total)
            # read() returns b"" on an early close rather than raising.
            if total and done < total:
                raise OSError("download stopped at %d of %d bytes" % (done, total))
    except (urllib.error.URLError, OSError) as error:
        appenv.logger.warning("Download failed for %s: %s", url, error)
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False, str(error)

    try:
        os.replace(tmp, dest)
    except OSError as error:
        return False, "Could not save %s: %s" % (dest, error)
    return True, ""


def post_json(url, fields, headers=None, timeout=DEFAULT_TIMEOUT):
    """POST a form body and decode the JSON reply, or None.

    A POST rather than a GET with a query string because the only caller sends a
    password: query strings reach proxy logs, browser history and `ps` output,
    request bodies do not.

    An HTTP error status is read rather than raised: this endpoint answers 401
    with a JSON body saying *why* the sign-in failed, and that message is worth
    far more to the user than "HTTP Error 401".
    """
    body = urllib.parse.urlencode(fields or {}).encode("utf-8")
    request = _request(url, headers, method="POST")
    request.data = body
    request.add_header("Content-Type", "application/x-www-form-urlencoded")

    try:
        with _urlopen(request, timeout=timeout) as response:
            payload = response.read(_MAX_JSON_BYTES)
    except urllib.error.HTTPError as error:
        try:
            payload = error.read(_MAX_JSON_BYTES)
        except OSError:
            appenv.logger.warning("POST failed for %s: %s", url, error)
            return None
    except (urllib.error.URLError, OSError) as error:
        # Never log `fields`: it holds the password.
        appenv.logger.warning("POST failed for %s: %s", url, error)
        return None

    try:
        return json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as error:
        appenv.logger.warning("Bad JSON from %s: %s", url, error)
        return None


def post_text(url, text, headers=None, timeout=DEFAULT_TIMEOUT):
    """POST a plain-text body: (decoded JSON or None, HTTP status, 0 if unreached).

    For IGDB, whose queries are text and whose 401 means "get a new token".
    """
    request = _request(url, headers, method="POST")
    request.data = text.encode("utf-8")
    request.add_header("Content-Type", "text/plain")
    try:
        with _urlopen(request, timeout=timeout) as response:
            status, payload = response.status, response.read(_MAX_JSON_BYTES)
    except urllib.error.HTTPError as error:
        return None, error.code
    except (urllib.error.URLError, OSError) as error:
        appenv.logger.warning("POST failed for %s: %s", url, error)
        return None, 0
    try:
        return json.loads(payload.decode("utf-8")), status
    except (ValueError, UnicodeDecodeError) as error:
        appenv.logger.warning("Bad JSON from %s: %s", url, error)
        return None, status


def post_for_json(url, body, headers=None, timeout=DEFAULT_TIMEOUT):
    """POST a JSON body and decode the JSON reply, or None on any failure.

    For APIs that take their arguments as JSON -- Dropbox's, which refuses a
    form body even for a call that takes none (`null`).
    """
    request = _request(url, headers, method="POST")
    request.data = json.dumps(body).encode("utf-8")
    request.add_header("Content-Type", "application/json")
    try:
        with _urlopen(request, timeout=timeout) as response:
            return json.loads(response.read(_MAX_JSON_BYTES).decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError, UnicodeDecodeError) as error:
        appenv.logger.warning("POST failed for %s: %s", url, error)
        return None


def get_json(url, headers=None, failure=None):
    payload, _ = get_bytes(url, headers, failure=failure)
    if payload is None:
        return None
    try:
        return json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as error:
        appenv.logger.warning("Bad JSON from %s: %s", url, error)
        return None


def is_rate_limited(failure):
    """Whether this failure is GitHub refusing on the budget rather than at all.

    A 403 is not enough on its own -- it is also what a bad token answers -- so
    the exhausted counter is what tells them apart. Here rather than at each
    caller because two callers reading this dict independently is exactly how
    the same 403 was once reported as a rate limit in one place and as the
    project having moved off GitHub in another.
    """
    failure = failure or {}
    return (failure.get("status") in (403, 429)
            and str(failure.get("rate_remaining")) == "0")


def rate_limit_reset(failure, now):
    """When it is worth asking again, as a timestamp, or 0.0 if not rate limited.

    `X-RateLimit-Reset` is GitHub's own answer and is preferred; `Retry-After`
    is the fallback for anything that sends one instead. Without either, an
    hour: that is the window the budget is measured over, so it is the longest
    the wait could be and the safest thing to assume when nobody said.
    """
    if not is_rate_limited(failure):
        return 0.0
    reset = str((failure or {}).get("rate_reset") or "").strip()
    if reset.isdigit():
        return float(reset)
    after = str((failure or {}).get("retry_after") or "").strip()
    if after.isdigit():
        return now + float(after)
    return now + 3600.0


def failure_message(failure, subject, not_found=""):
    """What to tell the user about a filled-in `failure` dict.

    The dict's shape is this module's, so reading it is too. Every caller that
    passes `failure` was otherwise going to invent its own reading of the same
    three keys, and the first two that did disagreed: the update check told
    people GitHub was rate-limiting them while the emulator downloads told
    people, for the identical status, that the project had moved off GitHub.

    `subject` names what was being fetched, so the sentence can be about the
    thing the user pressed. `not_found` replaces the 404 line where the caller
    has something more useful to say than that it was not there.

    The status is all that is used. GitHub's own rate-limit text names the
    caller's public address, and this string is shown in the panel and travels
    in the diagnostic report.
    """
    status = failure.get("status")
    if is_rate_limited(dict(failure or {}, status=status)):
        # Nothing here authenticates, so the budget is 60 requests an hour for
        # the whole address -- which a household, or a Deck beside the machine
        # its developer is working on, can reach without anybody doing anything
        # wrong. Worth saying plainly, because the state is temporary and
        # nothing the user does will speed it up.
        return ("GitHub is rate-limiting this network, so %s could not be "
                "looked up. Unauthenticated requests share a budget of 60 an "
                "hour per address; it clears on its own within the hour."
                % subject)
    if status == 404:
        if not_found:
            return not_found
        return "%s was not found." % (subject[:1].upper() + subject[1:])
    if status:
        return "GitHub answered with an error (HTTP %s) for %s. Try again later." % (
            status, subject,
        )
    return ""


def get_data_uri(url, headers=None, max_bytes=None):
    """Fetch an image and return (data_uri, 'png'|'jpg') for the Steam client."""
    payload, content_type = get_bytes(
        url, headers, MAX_IMAGE_BYTES if max_bytes is None else max_bytes
    )
    if not payload:
        return None, None

    lowered = (content_type or "").lower()
    if "jpeg" in lowered or "jpg" in lowered:
        kind = "jpg"
    elif "png" in lowered:
        kind = "png"
    elif payload[:3] == b"\xff\xd8\xff":
        kind = "jpg"
    elif payload[:8] == b"\x89PNG\r\n\x1a\n":
        kind = "png"
    # An icon, which only the icon slot ever asks for and which never reaches
    # Steam's artwork API -- it is written to a file, where the name has to say
    # what the bytes are. Labelled PNG, as everything unrecognised used to be,
    # it arrived as a `.png` holding an `.ico`.
    elif payload[:4] == b"\x00\x00\x01\x00":
        kind = "ico"
    else:
        kind = "png"

    mime = {"jpg": "image/jpeg", "ico": "image/vnd.microsoft.icon"}.get(
        kind, "image/png")
    encoded = base64.b64encode(payload).decode("ascii")
    return "data:%s;base64,%s" % (mime, encoded), kind
