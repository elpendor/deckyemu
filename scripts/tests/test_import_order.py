#!/usr/bin/env python3
"""Inside Decky, every module name py_modules offers has to resolve to ours.

    python scripts/tests/test_import_order.py

Decky appends the system Python's `sys.path` to its own when it starts, and a
plugin's `py_modules` only after that (decky_loader/main.py and
plugin/sandboxed_plugin.py, 3.3.1). So any system package with a module of the
same name as one of ours wins the import. On Bazzite that was Fedora's
python3-audit: its `audit.py` loads a binding built for the system Python, and
importing it under Decky's bundled one raised SystemError and took the whole
backend down (#14). Where the two Pythons are the same version it is worse: the
import works, and the first `audit.record` fails, long after startup.

`_check_own_modules` cannot catch that: it runs after the imports, and that
import never returned. Decky also puts its own internals in `sys.modules` under
bare names -- `injector`, `helpers`, `updater` -- before it loads the plugin,
which no ordering of `sys.path` gets past.

So the plugin package is laid out as it ships and loaded the way Decky loads it,
in a process of its own, with a system site-packages ahead of it holding a decoy
for every name we have.
"""

import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import REPO_ROOT, check, section  # noqa: E402

sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import package  # noqa: E402

#: What Decky registers in a plugin's `sys.modules` under a bare name before
#: loading it, whatever `sys.path` says: every top-level module of
#: decky_loader, aliased by sandboxed_plugin.py. Read off 3.3.1 and 4.0.0-pre2.
DECKY_INTERNALS = frozenset({
    "browser", "enums", "helpers", "injector", "instrumentation", "loader",
    "locales", "localplatform", "main", "plugin", "settings", "updater",
    "utilities", "wsrouter", "decky", "decky_plugin", "decky_loader",
})

#: What Decky's bundle imports for itself, its dependencies' included. Once our
#: folder is first on `sys.path`, a module of ours with one of these names would
#: be the one Decky gets.
DECKY_BUNDLE = frozenset({
    "aiohttp", "aiohttp_jinja2", "aiohttp_cors", "jinja2", "markupsafe",
    "watchdog", "certifi", "packaging", "multidict", "setproctitle", "yarl",
    "propcache", "idna", "frozenlist", "aiosignal", "aiohappyeyeballs", "attr",
    "attrs", "async_timeout", "typing_extensions",
})

#: Run in the child: Decky's loading, step for step, against a hostile system.
_CHILD = r"""
import json, logging, os, sys, types
from importlib.util import module_from_spec, spec_from_file_location

target, system_site, internals = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])

# decky_loader/main.py: the system's paths, appended to the bundle's.
sys.path.append(system_site)
# What the sandbox aliases from decky_loader, all of it someone else's.
for name in internals:
    stand_in = types.ModuleType(name)
    stand_in.__file__ = os.path.join(os.sep, "decky_loader", name + ".py")
    sys.modules[name] = stand_in
decky = types.ModuleType("decky")
decky.DECKY_PLUGIN_DIR = target
decky.logger = logging.getLogger("decky")
sys.modules["decky"] = sys.modules["decky_plugin"] = decky
# sandboxed_plugin.py: py_modules last, then main.py by file.
sys.path.append(os.path.join(target, "py_modules"))
spec = spec_from_file_location("_", os.path.join(target, "main.py"))
module = module_from_spec(spec)
try:
    spec.loader.exec_module(module)
except BaseException as error:
    print(json.dumps({"error": "%s: %s" % (type(error).__name__, error)}))
    sys.exit(0)

own = module.own_module_names(target)
print(json.dumps({
    "elsewhere": sorted(name for name in own if name in sys.modules
                        and not os.path.abspath(getattr(sys.modules[name], "__file__", "") or "")
                        .startswith(target + os.sep)),
    "loaded": sorted(name for name in own if name in sys.modules),
}))
"""


def _names(folder):
    return {
        entry[:-3] if entry.endswith(".py") else entry
        for entry in os.listdir(folder)
        if not entry.startswith(("_", "."))
        and (entry.endswith(".py") or os.path.isfile(os.path.join(folder, entry, "__init__.py")))
    }


with tempfile.TemporaryDirectory(prefix="deckyemu-import-order-") as scratch:
    # The panel's bundle is rollup's, which the backend job does not run, and
    # nothing here reads it: only the Python has to be laid out as it ships.
    _required = package.REQUIRED["plugin"]
    package.REQUIRED["plugin"] = tuple(name for name in _required if not name.startswith("dist" + "/"))
    try:
        target = package.lay_out("plugin", os.path.join(scratch, "build"))
    finally:
        package.REQUIRED["plugin"] = _required
    shipped = _names(os.path.join(target, "py_modules"))

    # A system site-packages with a module of every name we ship, each failing
    # the way python3-audit's did, so no name can quietly resolve to it.
    system_site = os.path.join(scratch, "site-packages")
    os.makedirs(system_site)
    for name in shipped:
        with open(os.path.join(system_site, name + ".py"), "w") as decoy:
            decoy.write("raise SystemError('the system %s, not DeckyEmu\\'s')\n" % name)

    env = dict(os.environ)
    home = os.path.join(scratch, "home")
    env.update({
        "DECKYEMU_USER_HOME": home,
        "DECKYEMU_ROOT": os.path.join(scratch, "deckyemu"),
        "DECKYEMU_PREVIOUS_ROOT": os.path.join(scratch, "previous"),
        "HOME": home,
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    env.pop("PYTHONPATH", None)
    _ran = subprocess.run(
        [sys.executable, "-c", _CHILD, target, system_site,
         json.dumps(sorted(DECKY_INTERNALS - {"decky", "decky_plugin"}))],
        capture_output=True, text=True, env=env, cwd=scratch,
    )
    try:
        _result = json.loads(_ran.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        _result = {"error": "no result: " + (_ran.stderr or _ran.stdout)[-2000:]}


section("import order -- the plugin loads its own modules inside Decky")

# The bug itself: with a system module named like one of ours ahead of
# py_modules, main.py did not get past its imports.
check("main.py loads with a system module of every name we have ahead of it",
      _result.get("error"), None)
check("and every module of ours it imported is ours", _result.get("elsewhere"), [])
# Not vacuous: `audit` arrives through cloudsync, two imports away from main.py.
check("including audit, which collided on Bazzite",
      "audit" in _result.get("loaded", []), True)


section("import order -- no name of ours is one a plugin process already has")

# Being first on sys.path is what fixes the above, and it means our names now
# win against the bundle's too: a py_modules/json.py would break Decky itself.
_both = _names(os.path.join(REPO_ROOT, "py_modules")) | _names(os.path.join(REPO_ROOT, "plugin", "py_modules"))
check("no module of ours is named like a standard library one",
      sorted(_both & set(sys.stdlib_module_names)), [])
# Decky's own are in sys.modules before main.py runs; no path order gets past
# them. `injector` is one, and stays out of the plugin build for that reason.
check("no module the plugin ships is named like one of Decky's",
      sorted(shipped & DECKY_INTERNALS), [])
check("or like one of the libraries Decky bundles",
      sorted(shipped & DECKY_BUNDLE), [])
check("the service-only injector really is left out of the plugin",
      "injector" in shipped, False)


if __name__ == "__main__":
    from harness import summary

    summary()
