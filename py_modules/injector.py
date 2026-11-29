"""Keeping DeckyEmu inside Steam's UI for as long as the service runs.

One thread. It polls Steam's page list hard while it holds no UI page -- a new
one is listed only tens of milliseconds before it starts loading -- and as soon
as one appears it connects to that page alone and, in one burst:

  - registers the preload for every document the page will load, which also
    covers Steam reloading its own UI;
  - evaluates the preload in the document already loading, whose 16 MB main
    bundle is still ahead of it, so even attaching late usually wins;
  - gives the page `__deckyemuHost`, the binding the panel calls the service
    through.

Then it waits for Steam to render our Quick Access placeholder, which is when
Steam's React is on hand, and evaluates the panel's bundle. A reload of Steam's
UI starts a new document; the preload runs in it by itself and the bundle is
evaluated again once our tab renders.

Two things are never done, because each left Steam stuck on its boot screen:
a browser-level debugger session, and reloading Steam's UI. A boot that is
missed is reported, not forced.
"""

import json
import http.client
import os
import threading
import time

import appenv
import cdp

POLL_SECONDS = 0.015

#: How long our tab may take to render before that is reported. Waiting goes on
#: after it, more slowly: a Steam that is slow to start still gets the panel.
RENDER_WAIT_SECONDS = 120
LATE_RENDER_POLL_SECONDS = 5

#: Pause before attaching again to a page we lost while Steam kept it,
#: doubling while attaching keeps failing.
RETRY_SECONDS = 2
RETRY_MAX_SECONDS = 60

BINDING = "__deckyemuHost"

#: A Steam UI page that goes away this soon after we attach, before our tab has
#: rendered, and is replaced by a new one, may be a boot we broke.
EARLY_LOSS_SECONDS = 60
#: That many in a row on one Steam UI build with one DeckyEmu version, and the
#: injector stands aside until either changes or the rescue page restarts it.
GUARD_AFTER = 3

RUN_DIR = os.path.join(appenv.ROOT, "run")
BOOT_LOSSES = "boot-losses.json"
RENDERED_ON = "rendered-on.json"
#: Rewritten by every Steam client update, so its size and time name the UI
#: build before a page exists to ask.
STEAMUI_LIBRARY = os.path.join(appenv.USER_HOME, ".local", "share", "Steam", "steamui", "library.js")


def _js(value):
    return json.dumps(value, default=str)


def steam_ui_build():
    """The installed Steam UI build, as "size-mtime", or "" if unknown."""
    try:
        stat = os.stat(STEAMUI_LIBRARY)
    except OSError:
        return ""
    return "%d-%d" % (stat.st_size, int(stat.st_mtime))


def _read_run(name):
    try:
        with open(os.path.join(RUN_DIR, name), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_run(name, data):
    try:
        os.makedirs(RUN_DIR, exist_ok=True)
        path = os.path.join(RUN_DIR, name)
        with open(path + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        os.replace(path + ".tmp", path)
    except OSError:
        appenv.logger.exception("Could not write %s", name)


def _this_boot():
    return {"build": steam_ui_build(), "version": appenv.VERSION}


def standing_aside():
    """Whether early losses on this Steam build and version reached GUARD_AFTER."""
    losses = _read_run(BOOT_LOSSES)
    same = all(losses.get(key) == value for key, value in _this_boot().items())
    return same and int(losses.get("losses") or 0) >= GUARD_AFTER


def clear_boot_losses():
    """Forget the early losses, so the next page is attached again."""
    try:
        os.remove(os.path.join(RUN_DIR, BOOT_LOSSES))
    except OSError:
        pass


def last_rendered():
    """{"build", "version"} of the last boot our tab rendered in, or {}."""
    return _read_run(RENDERED_ON)


class Injector:
    def __init__(self, app_dir, dispatch, ready=None):
        """`dispatch(method, args, done)` runs a call and invokes
        `done(ok, value)` when it finishes, from any thread. The panel's bundle
        waits for `ready`, an Event set once the backend has started."""
        self._app_dir = app_dir
        self._dispatch = dispatch
        if ready is None:
            ready = threading.Event()
            ready.set()
        self._ready = ready
        self._page = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        # Counts asks to load the bundle; one that comes mid-load loads again.
        self._bundle_lock = threading.Lock()
        self._bundle_asked = 0
        # The Steam UI page (target id) last reloaded for the preload.
        self._vite_reloaded = None
        self.state = {
            "steam": "not running",
            "page": None,
            "patches": {},
            "rendered": False,
            "bundle": "not loaded",
            "attached_at": None,
            "late": None,
        }
        self.on_bundle_started = None
        #: Called when the wait for our tab runs out with the preload in.
        self.on_tab_missing = None
        self._rendered_here = False

    # --- the outside world
    # -----------------------------------------------------

    def start(self):
        threading.Thread(target=self._run, name="injector", daemon=True).start()

    def stop(self):
        self._stop.set()
        with self._lock:
            page = self._page
        if page:
            page.close()

    def emit(self, event, args):
        """Deliver a backend event to the panel, if a page is attached."""
        with self._lock:
            page = self._page
        if page is None or page.closed.is_set():
            return
        try:
            page.send("Runtime.evaluate", expression="window.__deckyemu&&window.__deckyemu.event&&"
                      "window.__deckyemu.event(%s,%s)" % (_js(event), _js(list(args))))
        except OSError:
            pass

    def _read(self, name):
        with open(os.path.join(self._app_dir, "dist", name), encoding="utf-8") as handle:
            return handle.read()

    # --- the loop
    # -----------------------------------------------------------------

    def _run(self):
        lost, again_at, retry = None, 0.0, RETRY_SECONDS
        # A page lost early, counted once Steam lists a new one: our connection
        # dropping while the page stays is not a lost boot.
        early = None
        while not self._stop.is_set():
            try:
                target = cdp.ui_page(cdp.targets())
            # HTTPException: Steam exiting mid-reply cuts the listing short.
            except (OSError, ValueError, http.client.HTTPException):
                target = None
                self.state["steam"] = "not running"
            if target and early and target.get("id") != early:
                self._note_early_loss()
            if target and early:
                early = None
            # A new page is attached at once: its boot is the race to win. The
            # page we just lost is still listed only when our connection went
            # and the page did not; it is attached again, as a service restart
            # would, after a pause that doubles while attaching keeps failing.
            if target and (target.get("id") != lost or time.monotonic() >= again_at):
                if standing_aside():
                    if self.state.get("steam") != "standing aside":
                        appenv.logger.error(
                            "Standing aside: Steam's UI closed soon after we attached %d times in a"
                            " row on this Steam build. A Steam or DeckyEmu update, or Restart on the"
                            " rescue page, tries again.", GUARD_AFTER)
                    self.state["steam"] = "standing aside"
                    lost, again_at = target.get("id"), time.monotonic() + 5
                    self._stop.wait(POLL_SECONDS)
                    continue
                try:
                    self._tend(target)
                except Exception:  # noqa: BLE001 - the loop must outlive any one page
                    appenv.logger.exception("Lost Steam's UI page")
                finally:
                    with self._lock:
                        self._page = None
                    self.state["page"] = None
                    self.state["bundle"] = "not loaded"
                attached = self.state.get("attached_at")
                if attached and not self._rendered_here and time.time() - attached < EARLY_LOSS_SECONDS:
                    early = target.get("id")
                retry = RETRY_SECONDS if attached or target.get("id") != lost else min(retry * 2, RETRY_MAX_SECONDS)
                lost, again_at = target.get("id"), time.monotonic() + retry
                self.state["attached_at"] = None
            self._stop.wait(POLL_SECONDS)

    def _note_early_loss(self):
        boot = _this_boot()
        losses = _read_run(BOOT_LOSSES)
        same = all(losses.get(key) == value for key, value in boot.items())
        count = (int(losses.get("losses") or 0) if same else 0) + 1
        _write_run(BOOT_LOSSES, dict(boot, losses=count, at=time.time()))
        appenv.logger.warning("Steam's UI closed within %ds of our attaching, before our tab showed"
                              " (%d of %d)", EARLY_LOSS_SECONDS, count, GUARD_AFTER)

    def _note_rendered(self):
        self._rendered_here = True
        clear_boot_losses()
        _write_run(RENDERED_ON, _this_boot())

    def _tend(self, target):
        self._rendered_here = False
        page = cdp.Page(target["webSocketDebuggerUrl"])
        try:
            self._tend_page(page, target)
        finally:
            page.close()

    def _tend_page(self, page, target):
        preload = self._read("preload.js")
        # Registration first: the navigation it has to beat is imminent.
        registered = page.send("Page.addScriptToEvaluateOnNewDocument", source=preload)
        now = page.send("Runtime.evaluate", expression=preload)
        # Without the Page domain enabled the registration is accepted and never
        # runs: measured on a Deck, a boot attached before navigation and no
        # preload in the document that followed.
        page.send("Page.enable")
        bound = page.send("Runtime.addBinding", name=BINDING)
        page.send("Runtime.enable")
        for label, slot in (("register the preload", registered), ("run the preload", now),
                            ("add the binding", bound)):
            reply = page.wait(slot)
            if "error" in reply:
                # A navigation interrupting the first run is ordinary; the loop
                # below runs it again.
                quiet = "navigated" in str(reply["error"].get("message", ""))
                (appenv.logger.info if quiet else appenv.logger.error)(
                    "Steam did not %s: %s", label, reply["error"])
        self._ensure_preload(page, preload)
        with self._lock:
            self._page = page
        self.state.update({
            "steam": "running",
            "page": target["id"],
            "attached_at": time.time(),
            "late": bool(target.get("url")),
        })
        appenv.logger.info("Attached to Steam's UI (%s)", target.get("url") or "not navigated yet")
        # Calls in flight to a previous service will never be answered.
        page.send("Runtime.evaluate", expression="window.__deckyemu&&window.__deckyemu.reconnected&&"
                  "window.__deckyemu.reconnected()")

        loading = threading.Event()
        self._load_bundle_soon(page, loading)
        while True:
            event = page.next_event(timeout=1.0)
            if event is None:
                if page.closed.is_set():
                    break
                continue
            method = event.get("method")
            if method == "deckyemu.closed":
                break
            params = event.get("params") or {}
            if method == "Runtime.bindingCalled" and params.get("name") == BINDING:
                self._call(page, params.get("payload") or "")
            elif method == "Runtime.executionContextsCleared":
                # Steam reloaded its UI. The preload runs in the new document by
                # itself; the bundle has to be evaluated there again.
                self.state["bundle"] = "not loaded"
                self.state["rendered"] = False
                self._load_bundle_soon(page, loading)
        appenv.logger.info("Steam's UI page went away")

    def _ensure_preload(self, page, preload, seconds=5.0):
        """Run the preload again until it is in a Steam UI document.

        The registration only covers documents created after Steam processes
        it, and the first evaluate runs in whatever document is there when it
        arrives. A navigation committing between the two leaves neither in the
        new document -- seen on the Deck, two boots in four. The preload is
        idempotent and Steam's main bundle takes hundreds of milliseconds to
        load after the commit, so running it again straight away still wins.
        """
        probe = preload + ';location.host==="steamloopback.host"&&!!window.__deckyemu'
        deadline = time.time() + seconds
        while time.time() < deadline and not page.closed.is_set():
            try:
                if page.evaluate(probe, timeout=5):
                    return True
            except (RuntimeError, TimeoutError, cdp.Closed):
                pass
            time.sleep(0.025)
        appenv.logger.error("The preload is not in Steam's UI document after %.0fs", seconds)
        return False

    def _load_bundle_soon(self, page, loading):
        with self._bundle_lock:
            self._bundle_asked += 1
            if loading.is_set():
                return
            loading.set()

        def load():
            while True:
                with self._bundle_lock:
                    seen = self._bundle_asked
                try:
                    self._load_bundle(page, lambda: self._bundle_asked != seen)
                except Exception:  # noqa: BLE001 - `loading` must be cleared
                    appenv.logger.exception("Loading the panel failed")
                with self._bundle_lock:
                    # Steam reloaded its UI meanwhile: load into the new page.
                    if self._bundle_asked == seen or page.closed.is_set():
                        loading.clear()
                        return

        threading.Thread(target=load, name="bundle", daemon=True).start()

    def _expose_vite_scopes(self, page):
        """Hand the page every loaded Vite chunk's module scope and source.

        A chunk's exports are the few names other chunks import; what our
        lookups need (a store class, a page component) is private to it. V8
        keeps a function's module scope in its `[[Scopes]]`, which only the
        debugging protocol can read: one function exported by a chunk leads to
        that chunk's every top-level name. The page keeps them, with each
        chunk's source for the needles, at `__deckyemu.vite`.
        """
        group = "deckyemu-vite"
        files = page.evaluate(
            "(()=>{const o=location.origin+'/';const v=(window.__deckyemu.vite??={scopes:{},sources:{},modules:{}});"
            "return JSON.stringify([...new Set(performance.getEntriesByType('resource').map(e=>e.name)"
            ".filter(n=>n.startsWith(o)&&/\\/(chunk~[^/]+|library)\\.js\\?/.test(n)))]"
            ".map(n=>n.slice(o.length)).filter(f=>!(f in v.scopes)))})()")
        found = 0
        for name in json.loads(files or "[]"):
            try:
                keys = page.evaluate(
                    "(async()=>{const f=%s,v=window.__deckyemu.vite,m=await import(location.origin+'/'+f);"
                    "v.modules[f]=m;v.sources[f]=await (await fetch(location.origin+'/'+f)).text();"
                    "return JSON.stringify(Object.keys(m).filter(k=>typeof m[k]==='function'"
                    "&&Function.prototype.toString.call(m[k]).length>15).slice(0,6))})()" % _js(name),
                    timeout=30, await_promise=True)
                for key in json.loads(keys or "[]"):
                    if self._scope_of(page, group, name, key):
                        found += 1
                        break
            except (RuntimeError, TimeoutError, ValueError, KeyError, StopIteration) as error:
                appenv.logger.info("No scope for %s: %s", name, error)
        try:
            page.call("Runtime.releaseObjectGroup", objectGroup=group)
        except (RuntimeError, TimeoutError, cdp.Closed):
            pass
        appenv.logger.info("Vite: %d chunk scopes exposed", found)

    @staticmethod
    def _scope_of(page, group, name, key):
        """Keep `name`'s module scope, reached through its export `key`, if
        that export is the chunk's own rather than one it re-exports."""
        fn = page.call("Runtime.evaluate", objectGroup=group, expression=(
            "window.__deckyemu.vite.modules[%s][%s]" % (_js(name), _js(key))))["result"]["result"]["objectId"]
        internal = page.call("Runtime.getProperties", objectId=fn, objectGroup=group)["result"]
        scopes = next(p for p in internal.get("internalProperties", []) if p["name"] == "[[Scopes]]")
        listed = page.call("Runtime.getProperties", objectId=scopes["value"]["objectId"],
                           objectGroup=group)["result"]["result"]
        module = next((s for s in listed if s["value"].get("description") == "Module"), None)
        if not module:
            return False
        kept = page.call("Runtime.callFunctionOn", objectId=fn, returnByValue=True, functionDeclaration=(
            "function(w,f){const s=w&&w.object;if(!s)return false;const v=window.__deckyemu.vite;"
            "const own=Object.values(v.modules[f]).filter(x=>x&&(typeof x==='function'||typeof x==='object'));"
            "const vals=new Set(Object.values(s));"
            "if(own.filter(x=>vals.has(x)).length*2<own.length)return false;v.scopes[f]=s;return true}"),
            arguments=[{"objectId": module["value"]["objectId"]}, {"value": name}])
        return bool(kept["result"]["result"].get("value"))

    def _load_bundle(self, page, stale=lambda: False):
        deadline = time.time() + RENDER_WAIT_SECONDS
        late = False
        while not page.closed.is_set():
            try:
                raw = page.evaluate("JSON.stringify((window.__deckyemu||{}).status||null)")
                status = json.loads(raw) if raw else None
                # Vite's build loads ES modules; "mapped" once our import map
                # is in ahead of them.
                build = page.evaluate(
                    "document.querySelector('script[type=module]')?"
                    "(document.querySelector('script[type=importmap]')?'mapped':'unmapped'):''")
            except (RuntimeError, TimeoutError, cdp.Closed, ValueError):
                status, build = None, ""
            self.state["vite"] = build in ("mapped", "unmapped")
            if status:
                self.state["patches"] = status.get("patches", {})
                if status.get("rendered"):
                    break
            target = self.state.get("page")
            if build == "unmapped" and self._vite_reloaded != target:
                # Steam's modules loaded without our preload ahead of them
                # (we attached late, or an older preload ran), and an ES
                # module can't be patched once loaded: load them again.
                # Once per page: a reload keeps the page, so a preload that
                # patches nothing can't loop; a Steam restart is a new page.
                self._vite_reloaded = target
                appenv.logger.info("Reloading Steam's UI so the preload runs first")
                page.send("Runtime.evaluate", expression="location.reload()")
                return
            if not late and time.time() >= deadline:
                late = True
                self.state["bundle"] = "waiting for Steam to show our tab"
                appenv.logger.error("Our Quick Access tab has not rendered after %ds: %s",
                                    RENDER_WAIT_SECONDS, json.dumps(status))
                # Only with the preload in the page: without it, nothing here
                # says whether Steam or this version is at fault.
                if status and self.on_tab_missing:
                    try:
                        self.on_tab_missing()
                    except Exception:  # noqa: BLE001
                        appenv.logger.exception("on_tab_missing failed")
            time.sleep(LATE_RENDER_POLL_SECONDS if late else 0.5)
        if page.closed.is_set():
            return
        if late:
            appenv.logger.info("Our Quick Access tab rendered after all")
        self.state["rendered"] = True
        if not self._rendered_here:
            self._note_rendered()
        # The panel calls the backend as soon as it starts.
        while not self._ready.wait(0.5):
            if page.closed.is_set():
                return
        if stale():
            # The document that rendered is gone; the caller starts over.
            self.state["rendered"] = False
            return
        if self.state.get("vite"):
            self._expose_vite_scopes(page)
        try:
            bundle = self._read("deckyemu.js")
            page.evaluate("window.__deckyemu.service=%s;true" % _js({"version": appenv.VERSION}))
            page.evaluate(bundle, timeout=60)
            failed = page.evaluate("(window.__deckyemu.status||{}).failed||''")
        except Exception as error:  # noqa: BLE001 - reported where it is seen
            self.state["bundle"] = "failed: %s" % error
            appenv.logger.exception("The panel bundle did not load")
            return
        if failed:
            self.state["bundle"] = "failed: %s" % failed
            appenv.logger.error("The panel could not start: %s", failed)
            return
        self.state["bundle"] = "loaded"
        appenv.logger.info("Panel loaded in Steam (patches: %s)", json.dumps(self.state["patches"]))
        if self.on_bundle_started:
            try:
                self.on_bundle_started()
            except Exception:  # noqa: BLE001
                appenv.logger.exception("on_bundle_started failed")

    def _call(self, page, payload):
        try:
            request = json.loads(payload)
            ident = int(request["id"])
            method = str(request["method"])
            args = list(request.get("args") or [])
        except (ValueError, KeyError, TypeError):
            appenv.logger.error("Unreadable call from the panel: %.200s", payload)
            return

        def done(ok, value):
            if page.closed.is_set():
                return
            try:
                page.send("Runtime.evaluate", expression="window.__deckyemu&&window.__deckyemu.reply&&"
                          "window.__deckyemu.reply(%d,%s,%s)" % (ident, _js(bool(ok)), _js(value)))
            except OSError:
                pass

        self._dispatch(method, args, done)
