"""The copy of the NVIDIA driver that flatpak programs draw through.

A flatpak cannot use the system's NVIDIA libraries. It uses an extension,
org.freedesktop.Platform.GL.nvidia-<version>, whose version must match the
loaded kernel driver exactly. A system update moves the driver, the extension
stays behind until somebody runs `flatpak update`, and until then every
flatpak emulator draws without the card (Fedora, Dec 2026: 580.196.07 left
behind by 620.73.04, and RetroArch died on software rendering).

The launcher checks this before each launch (`launch_gate._DRIVER_TEST`);
this is the same check for the panel, and the install that fixes it, so a
player in Game Mode never needs a terminal.
"""

import os
import re

import installer
import sysenv

_PREFIX = "org.freedesktop.Platform.GL."

#: The branch to ask for when no GL extension is installed to copy it from:
#: the one the 24.08 and 25.08 runtimes use.
DEFAULT_BRANCH = "1.4"


def version(sys_root="/sys"):
    """The loaded NVIDIA driver's version, "620.73.04", or "" without one."""
    try:
        with open(os.path.join(sys_root, "module", "nvidia", "version"),
                  encoding="utf-8") as handle:
            text = handle.read().strip()
    except OSError:
        return ""
    return text if re.match(r"^\d+(\.\d+)+$", text) else ""


def extension_id(driver):
    return _PREFIX + "nvidia-" + driver.replace(".", "-")


def _runtimes():
    return [os.path.join(root, "runtime") for root in sysenv.flatpak_roots()]


def installed(driver):
    """Whether the extension for this driver is in any flatpak installation."""
    name = extension_id(driver)
    return any(os.path.isdir(os.path.join(runtimes, name))
               for runtimes in _runtimes())


def out_of_step(sys_root="/sys"):
    """The system's driver version when flatpak's copy lags it, else ""."""
    driver = version(sys_root)
    return driver if driver and not installed(driver) else ""


def _branch():
    """The branch the installed NVIDIA extensions use, so the new one matches.

    Only NVIDIA's: GL.default follows the runtime's version (25.08, 26.08),
    and asking Flathub for an NVIDIA driver on that branch finds nothing,
    which is how the first version of this failed on a Fedora desktop.
    """
    seen = set()
    for runtimes in _runtimes():
        try:
            names = os.listdir(runtimes)
        except OSError:
            continue
        for name in names:
            if not name.startswith(_PREFIX + "nvidia-"):
                continue
            arch = os.path.join(runtimes, name, installer.buildbot_arch())
            try:
                seen.update(os.listdir(arch))
            except OSError:
                pass
    numeric = [b for b in seen if re.match(r"^\d+(\.\d+)*$", b)]
    if not numeric:
        return DEFAULT_BRANCH
    return max(numeric, key=lambda b: [int(part) for part in b.split(".")])


def install_argv(driver):
    """The flatpak commands that install the extension for this driver.

    For the user, like RetroArch: no password prompt, which Game Mode has no
    way to show, and flatpak finds a user extension for system apps too.
    """
    flatpak = installer.flatpak_binary()
    if not flatpak or not driver:
        return []
    ref = "runtime/%s/%s/%s" % (extension_id(driver), installer.buildbot_arch(),
                                _branch())
    return [
        [flatpak, "remote-add", "--if-not-exists", "--user", "flathub",
         installer.FLATHUB_REPO],
        [flatpak, "install", "--user", "-y", "flathub", ref],
    ]
