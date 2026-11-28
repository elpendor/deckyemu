"""The RetroAchievements sign-in form, served by the transfer server.

    python scripts/tests/test_cheevos_setup_page.py

Against a real socket, like the cloud form's test: what matters is what the
server will and will not do while the form is offered, and after.
"""

import json
import os
import sys
import tempfile
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402  -- points appenv at scratch

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "py_modules"))

import fileserver  # noqa: E402

posted = []


def handler(username, password, key):
    posted.append((username, password, key))
    if password == "wrong":
        return False, "Invalid user/password combination"
    if password == "explode":
        raise RuntimeError("the network fell over")
    return True, ""


started = fileserver.start(tempfile.mkdtemp(), uploads=False)
BASE = started["url"].rstrip("/")


def _ask(request):
    """One request, retried past a loopback that drops it (see the cloud test)."""
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode("utf-8", "replace")
        except OSError:
            if attempt == 3:
                raise
    raise AssertionError("unreachable")


def get(path):
    return _ask(urllib.request.Request(BASE + path))


def post(payload, raw=None):
    body = raw if raw is not None else json.dumps(payload).encode()
    return _ask(urllib.request.Request(
        BASE + "/cheevos", data=body, method="POST",
        headers={"Content-Type": "application/json"}))


try:
    section("before it is offered, nothing answers")
    check("a sign-in posted to a server not collecting one is refused",
          post({"username": "someone", "password": "p"})[0], 404)

    section("offered: the form is the page")
    fileserver.offer_cheevos_setup(handler)
    status, page = get("/")
    check("the page is served", status, 200)
    check("it asks for the password as a password",
          'id="password" type="password"' in page, True)
    check("and links to where the key is", "retroachievements.org/settings?tab=applications" in page, True)

    section("a filled-in form reaches the handler")
    status, body = post({"username": "someone", "password": "p", "key": "K"})
    check("answered, and it worked", (status, json.loads(body)["ok"]), (200, True))
    check("the handler got all three", posted, [("someone", "p", "K")])
    check("a refusal is said back",
          json.loads(post({"username": "someone", "password": "wrong"})[1]),
          {"ok": False, "error": "Invalid user/password combination"})
    check("and a failure inside the Deck is a sentence, not a hang",
          json.loads(post({"username": "someone", "password": "explode"})[1])["ok"], False)
    check("a body that is not a form is refused", post(None, raw=b"not json")[0], 400)
    check("and an oversized one", post(None, raw=b"x" * 5000)[0], 400)

    section("withdrawn")
    fileserver.offer_cheevos_setup(None)
    check("nothing answers once it is withdrawn",
          post({"username": "someone", "password": "p"})[0], 404)
    check("and uploads stay off throughout", fileserver.status()["accepts_uploads"], False)
finally:
    fileserver.stop()

check("stopping the server forgets the handler", fileserver._account_form, None)


section("the IGDB form is the same slot")
started = fileserver.start(tempfile.mkdtemp(), uploads=False)
BASE = started["url"].rstrip("/")
pairs = []
try:
    fileserver.offer_account_form("igdb", lambda cid, secret: (pairs.append((cid, secret)), (True, ""))[1])
    status, page = get("/")
    check("its page asks for the secret as a password",
          'id="client_secret" type="password"' in page, True)
    check("the RetroAchievements address does not take it",
          post({"username": "someone", "password": "p"})[0], 404)
    status, body = _ask(urllib.request.Request(
        BASE + "/igdb", data=json.dumps({"client_id": "id", "client_secret": "s"}).encode(),
        method="POST", headers={"Content-Type": "application/json"}))
    check("its own address hands both fields over", (status, pairs), (200, [("id", "s")]))
finally:
    fileserver.stop()
check("and stopping forgets it too", fileserver._account_form, None)
summary()
