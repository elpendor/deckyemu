"""The override file RetroArch reads over its own config for our launches.

Passed with --appendconfig, so the user's retroarch.cfg is never written:
on-screen message modes, the Steam pad's controller profile, the menu
shortcut, a fix for exit bindings on the same buttons, achievements, and how
often save RAM reaches disk. PS1 cores get a core remap: see `write_core_remap`.
"""

import json
import os
import shutil
import stat

import appenv

import cheevos
import hardware
import ra_detect


# One file per OSD mode, as games can override it individually. The menu
# shortcut also lands in these but is global; if it ever becomes per game,
# key these by both.
OVERRIDE_CONFIGS = {
    "startup": os.path.join(appenv.DATA_DIR, "retroarch-overrides-startup.cfg"),
    "all": os.path.join(appenv.DATA_DIR, "retroarch-overrides-all.cfg"),
    # Suppresses nothing; written only when another setting must reach
    # RetroArch.
    "keep": os.path.join(appenv.DATA_DIR, "retroarch-overrides-keep.cfg"),
}

# Named by launchers older than per-game OSD settings; no longer written.
OVERRIDE_CONFIG = os.path.join(appenv.DATA_DIR, "retroarch-overrides.cfg")

# A controller profile for the pad Steam hands a game, and the directory
# RetroArch is pointed at to find it. Steam's virtual pad calls itself an Xbox
# 360 pad but carries Valve's ids (0x28de/0x11ff), so RetroArch's own Xbox 360
# profile never matches and, under the udev joypad driver, the pad has no
# bindings at all. These are that profile's bindings under Valve's ids.
#
# **And a copy of RetroArch's own set beside it.** Pointing RetroArch here
# replaces the folder it would have read, so a pad Steam Input does not wrap
# found nothing: on a desktop, where Steam Input is off for most pads by
# default, an 8BitDo Ultimate logged "not configured" and did nothing, while
# RetroArch's own folder had its profile all along (Dec 2026). A Deck with a
# second pad plugged in is the same case.
#
# The `udev` folder is right for a Deck, and must not be "fixed" there by naming
# a joypad driver. RetroArch looks in `<dir>/<driver>`, so with `sdl2` (a setup
# tool's choice) it finds nothing here, which is fine: SDL recognises the
# virtual pad and needs no profile. Forcing udev would make every controller
# depend on this file. A desktop does name `sdl2`, for another reason: see
# `_DESKTOP_JOYPAD_DRIVER`.
AUTOCONFIG_DIR = os.path.join(appenv.DATA_DIR, "autoconfig")

# On a desktop, RetroArch reads pads through SDL2, because only SDL honours
# the list Steam hands every game of pads Steam Input is already wrapping
# (SDL_GAMECONTROLLER_IGNORE_DEVICES). Under udev RetroArch took the raw pad
# as player 1 beside Steam's virtual one as player 2: one 8BitDo Ultimate was
# two players, Steam Input's layout did not reach player 1, and its stock
# profile opened RetroArch's menu on Home as Steam opened its own (Fedora, Dec
# 2026; with the list, SDL skipped that 8BitDo). A Deck's own controls are
# never a raw pad, so it keeps RetroArch's choice.
_DESKTOP_JOYPAD_DRIVER = "sdl2"

_STEAM_PAD_PROFILE = """\
input_driver = "udev"
input_device = "Microsoft X-Box 360 pad"
input_vendor_id = "10462"
input_product_id = "4607"

input_b_btn = "0"
input_a_btn = "1"
input_y_btn = "2"
input_x_btn = "3"
input_l_btn = "4"
input_r_btn = "5"
input_select_btn = "6"
input_start_btn = "7"
input_l3_btn = "9"
input_r3_btn = "10"
input_up_btn = "h0up"
input_down_btn = "h0down"
input_left_btn = "h0left"
input_right_btn = "h0right"
input_l2_axis = "+2"
input_r2_axis = "+5"
input_l_x_plus_axis = "+0"
input_l_x_minus_axis = "-0"
input_l_y_plus_axis = "+1"
input_l_y_minus_axis = "-1"
input_r_x_plus_axis = "+3"
input_r_x_minus_axis = "-3"
input_r_y_plus_axis = "+4"
input_r_y_minus_axis = "-4"
"""


#: Which copy of RetroArch's own profiles is in AUTOCONFIG_DIR, so a launcher
#: rebuild of thirty games copies them once rather than thirty times.
_MIRROR_STAMP = os.path.join(AUTOCONFIG_DIR, ".mirrored-from")

#: Bumped when what the copy leaves out changes, so the next launch redoes it.
_MIRROR_VERSION = "2"

# **Home is Steam's, on every controller.** In Game Mode Steam opens its menu
# on Home (Guide, PS) whether or not Steam Input wraps the pad, and when it
# does not, the game reads that same press: RetroArch's stock profiles bind it
# to RetroArch's menu, so both menus opened at once (an 8BitDo on a Fedora
# desktop, Dec 2026). The bindings are left out of the copy, which covers
# every pad in every player slot; DeckyEmu's own ways in, the menu combo and
# the in-game page, are untouched. `_NO_HOME_MENU` does the same for a
# binding in the player's own retroarch.cfg.
_HOME_MENU_KEYS = ("input_menu_toggle_btn", "input_menu_toggle_axis")


def _without_home_menu(text):
    """A profile with its menu-toggle bindings left out."""
    return "".join(line for line in text.splitlines(True)
                   if not line.lstrip().startswith(_HOME_MENU_KEYS))


def _own_autoconfig_dir(config_dir):
    """Where this RetroArch keeps its own controller profiles, on this side, or ''.

    The flatpak names a path inside its sandbox (`/app/share/libretro/autoconfig`),
    which is the same files under the flatpak's deployed `files` directory here.
    """
    config = ra_detect.parse_cfg(os.path.join(config_dir, "retroarch.cfg")) if config_dir else {}
    value = config.get("joypad_autoconfig_dir", "")
    value = ra_detect._resolve_ra_path(value, config_dir) if value != "default" else ""
    deployed = [os.path.join(root, "app", ra_detect.FLATPAK_ID, "current", "active", "files")
                for root in ra_detect._flatpak_system_roots()]
    candidates = []
    if value.startswith("/app/"):
        candidates += [os.path.join(base, value[len("/app/"):]) for base in deployed]
    elif value:
        candidates.append(value)
    # RetroArch's own defaults, for a config that names none.
    if config_dir:
        candidates.append(os.path.join(config_dir, "autoconfig"))
    candidates += [os.path.join(base, "share", "libretro", "autoconfig") for base in deployed]
    candidates.append("/usr/share/libretro/autoconfig")
    ours = os.path.realpath(AUTOCONFIG_DIR)
    for candidate in candidates:
        if os.path.realpath(candidate) != ours and _holds_profiles(candidate):
            return candidate
    return ""


def _holds_profiles(folder):
    """Whether `folder` has a driver folder with a profile in it.

    Not merely whether it exists: Fedora's RetroArch makes an empty
    `~/.config/retroarch/autoconfig` on first run and keeps its profiles in
    /usr/share/libretro/autoconfig, and the empty one was taken (Dec 2026).
    """
    try:
        for driver in os.listdir(folder):
            path = os.path.join(folder, driver)
            if os.path.isdir(path) and any(n.endswith(".cfg") for n in os.listdir(path)):
                return True
    except OSError:
        pass
    return False


def _mirror_own_profiles(config_dir):
    """Copy RetroArch's own profiles into AUTOCONFIG_DIR, when they changed."""
    source = _own_autoconfig_dir(config_dir)
    if not source:
        return
    drivers = [name for name in os.listdir(source) if os.path.isdir(os.path.join(source, name))]
    # The resolved path moves with a flatpak update; the folders' times move
    # when RetroArch's own "Update Controller Profiles" rewrites them.
    key = "v%s %s %d" % (_MIRROR_VERSION, os.path.realpath(source), max(
        [os.stat(source).st_mtime_ns] + [os.stat(os.path.join(source, d)).st_mtime_ns for d in drivers]))
    try:
        with open(_MIRROR_STAMP, encoding="utf-8") as handle:
            if handle.read() == key:
                return
    except OSError:
        pass
    for driver in drivers:
        target = os.path.join(AUTOCONFIG_DIR, driver)
        # Replaced whole, so a profile RetroArch dropped does not linger; ours
        # is written after this.
        shutil.rmtree(target, ignore_errors=True)
        os.makedirs(target, exist_ok=True)
        for name in os.listdir(os.path.join(source, driver)):
            if not name.endswith(".cfg"):
                continue
            with open(os.path.join(source, driver, name), encoding="utf-8",
                      errors="surrogateescape") as handle:
                text = handle.read()
            with open(os.path.join(target, name), "w", encoding="utf-8",
                      errors="surrogateescape", newline="") as handle:
                handle.write(_without_home_menu(text))
    with open(_MIRROR_STAMP, "w", encoding="utf-8") as handle:
        handle.write(key)


def write_pad_profile(config_dir=""):
    """Put the Steam pad's controller profile where RetroArch will look, beside
    a copy of RetroArch's own.

    Returns the directory to hand RetroArch, or '' if it could not be written,
    in which case the launcher leaves autoconfig alone.
    """
    folder = os.path.join(AUTOCONFIG_DIR, "udev")
    path = os.path.join(folder, "Steam Virtual Gamepad.cfg")
    try:
        os.makedirs(AUTOCONFIG_DIR, exist_ok=True)
        try:
            _mirror_own_profiles(config_dir)
        except OSError as error:
            # Not fatal: the Steam pad's profile still goes in.
            appenv.logger.warning("Could not copy RetroArch's controller profiles: %s", error)
        os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(_STEAM_PAD_PROFILE)
    except OSError as error:
        appenv.logger.warning("Could not write the pad profile: %s", error)
        return ""
    return AUTOCONFIG_DIR

# The banner and notices RetroArch shows when content loads, turned off for
# games launched from here without touching the user's retroarch.cfg.
_STARTUP_QUIET = (
    ("menu_show_load_content_animation", "false"),
    ("notification_show_autoconfig", "false"),
    ("notification_show_config_override_load", "false"),
    ("notification_show_refresh_rate", "false"),
    ("notification_show_set_initial_disk", "false"),
    ("notification_show_patch_applied", "false"),
    ("notification_show_remap_load", "false"),
    ("notification_show_cheats_applied", "false"),
)

# Kills every on-screen message, including save-state confirmations and errors.
_ALL_QUIET = _STARTUP_QUIET + (("video_font_enable", "false"),)

# The same quiet with RetroArch's unlock popups wanted. Turning the font off
# would take them with it, so each other message RetroArch can name is turned
# off instead, achievement ones included: what it shows unasked for then is
# unlocks, a mastered set, and its errors. Summary 2 is "Off".
_ALL_QUIET_BUT_UNLOCKS = _STARTUP_QUIET + (
    ("notification_show_save_state", "false"),
    ("notification_show_fast_forward", "false"),
    ("notification_show_disk_control", "false"),
    ("notification_show_screenshot", "false"),
    ("notification_show_netplay_extra", "false"),
    ("cheevos_visibility_account", "false"),
    ("cheevos_visibility_summary", "2"),
    ("cheevos_visibility_lboard_start", "false"),
    ("cheevos_visibility_lboard_submit", "false"),
    ("cheevos_visibility_lboard_cancel", "false"),
    ("cheevos_visibility_lboard_trackers", "false"),
    ("cheevos_visibility_progress_tracker", "false"),
    ("cheevos_challenge_indicators", "false"),
)

# How to reach RetroArch's menu from a controller. RetroArch has no combo by
# default, and the Guide button never reaches it on a Deck (Steam takes it).
# Values are RetroArch's `input_combo_type` enum (input/input_defines.h); "off"
# writes nothing, leaving the user's own setting.
#: Fast forward speed, as the setting stores it -> RetroArch's
#: `fastforward_ratio`. RetroArch reads it only at launch, and its own default,
#: 0, is unlimited: ten times and more on a Deck, too fast to play through.
FASTFORWARD_SPEEDS = {
    "2": "2.000000",
    "3": "3.000000",
    "4": "4.000000",
    "6": "6.000000",
    "unlimited": "0.000000",
}

MENU_COMBOS = {
    "off": "",
    "down_y_l_r": "1",
    "l3_r3": "2",
    "l1_r1_start_select": "3",
    "start_select": "4",
    "l3_r": "5",
    "l1_r1": "6",
    "hold_start": "7",
    "hold_select": "8",
    "down_select": "9",
    "l2_r2": "10",
}


#: RetroArch's button numbers for Select and Start, from which a setup tool's
#: config builds its exit hotkey.
_SELECT_BTN = "4"
_START_BTN = "6"

#: Which of Start and Select each menu combo uses, by its combo value. Combos
#: using neither cannot collide with an exit hotkey and are absent.
_COMBO_BUTTONS = {
    "3": {_SELECT_BTN, _START_BTN},   # L1+R1+Start+Select
    "4": {_SELECT_BTN, _START_BTN},   # Start+Select
    "7": {_START_BTN},                # hold Start
    "8": {_SELECT_BTN},               # hold Select
    "9": {_SELECT_BTN},               # Down+Select
}


def _quit_bindings_that_collide(config_dir, combo):
    """Settings that neutralise a quit binding sharing buttons with `combo`.

    A setup tool's config binds Start+Select to quit, both as a combo and as a
    hotkey pair, which is our default menu shortcut: opening the menu would quit
    the game. Only in the per-launch override, so that binding still holds
    outside this plugin. Returns [] when nothing collides, the usual case.
    """
    wanted = _COMBO_BUTTONS.get(combo)
    if not wanted or not config_dir:
        return []

    config = ra_detect.parse_cfg(os.path.join(config_dir, "retroarch.cfg"))
    if not config:
        return []

    settings = []

    # The quit combo, compared by buttons: L1+R1+Start+Select includes
    # Start+Select.
    quit_combo = config.get("input_quit_gamepad_combo", "0")
    if _COMBO_BUTTONS.get(quit_combo, set()) & wanted:
        settings.append(("input_quit_gamepad_combo", "0"))

    # The hotkey pair: the exit key is unbound, not the modifier, which every
    # other hotkey shares.
    hotkey = config.get("input_enable_hotkey_btn", "nul")
    exit_btn = config.get("input_exit_emulator_btn", "nul")
    if hotkey in wanted and exit_btn in wanted and hotkey != exit_btn:
        settings.append(("input_exit_emulator_btn", "nul"))

    return settings


_NO_HOME_MENU = tuple((key, "nul") for key in _HOME_MENU_KEYS)


def write_override_config(hide_osd, menu_combo="off", cheevos_settings=None,
                          config_dir=""):
    """Write the --appendconfig file for these settings, or '' to pass nothing.

    `cheevos_settings` is the whole settings dict; RetroAchievements contributes
    nothing unless it is switched on and signed in (see cheevos.config_lines).
    """
    if hide_osd == "all":
        # Unlocks shown as Steam notifications need nothing from RetroArch.
        popups = bool(cheevos.config_lines(cheevos_settings or {})) and not (
            (cheevos_settings or {}).get("cheevos_steam_toasts")
        )
        settings = list(_ALL_QUIET_BUT_UNLOCKS if popups else _ALL_QUIET)
    elif hide_osd == "startup":
        settings = list(_STARTUP_QUIET)
    else:
        settings = []

    combo = MENU_COMBOS.get(menu_combo, "")
    if combo:
        settings.append(("input_menu_toggle_gamepad_combo", combo))
        # A menu shortcut that also quits is worse than no menu shortcut.
        settings.extend(_quit_bindings_that_collide(config_dir, combo))

    # Always: see AUTOCONFIG_DIR.
    autoconfig = write_pad_profile(config_dir)
    if autoconfig:
        settings.append(("joypad_autoconfig_dir", autoconfig))

    # Player 1's own binding, which would win over the profile's. See
    # `_HOME_MENU_KEYS`.
    settings.extend(_NO_HOME_MENU)

    # Global like the menu combo, so it rides in the same per-OSD-mode files.
    settings.extend(cheevos.config_lines(cheevos_settings or {}))

    speed = FASTFORWARD_SPEEDS.get((cheevos_settings or {}).get("fastforward_speed", "3"))
    if speed:
        settings.append(("fastforward_ratio", speed))

    # The in-game page's commands arrive on stdin, from a pipe only the
    # launcher made; see ingame.py.
    settings.append(("stdin_cmd_enable", "true"))

    # Fullscreen, which only a desktop notices: in Game Mode gamescope shows the
    # window fullscreen whatever RetroArch asked for, and RetroArch's own
    # default is a window.
    settings.append(("video_fullscreen", "true"))

    if not hardware.detect()["deck"]:
        settings.append(("input_joypad_driver", _DESKTOP_JOYPAD_DRIVER))

    # Nothing to add: no --appendconfig at all.
    if not settings:
        return ""

    # RetroArch saves its merged config on exit, which would make these
    # overrides permanent in the user's retroarch.cfg. The cost: menu changes
    # made during these sessions are not saved either.
    settings.append(("config_save_on_exit", "false"))

    # Save RAM reaches disk every second, not every ten: Steam's Stop kills
    # RetroArch without a flush, and a save interrupted mid-write is corrupt.
    settings.append(("autosave_interval", "1"))

    path = OVERRIDE_CONFIGS.get(hide_osd, OVERRIDE_CONFIGS["keep"])
    os.makedirs(appenv.DATA_DIR, exist_ok=True)
    lines = [
        "# Generated by %s -- appended over RetroArch's own config at launch."
        % appenv.NAME,
        "# Only affects games launched from this plugin.",
        "",
    ]
    lines.extend('%s = "%s"' % (key, value) for key, value in settings)
    lines.append("")

    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines))
    # 0600, always: it can hold the RetroAchievements token, a password.
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError as error:
        appenv.logger.warning("Could not restrict %s: %s", path, error)
    return path


# PS1 cores plug in a digital pad, which games that need analog refuse to
# start with. Each core's name (its remap folder) and DualShock device id, as
# each reported it on the Deck -- the ids differ: 517 is SwanStation's
# analog joystick. Beetle keeps its DualShock in analog mode by default.
DUALSHOCK_CORES = {
    "mednafen_psx_hw": ("Beetle PSX HW", 517),
    "mednafen_psx": ("Beetle PSX", 517),
    "pcsx_rearmed": ("PCSX-ReARMed", 517),
    "swanstation": ("SwanStation", 261),
}
_PORTS = 8
#: Remaps already written once, so one the user removed is not put back.
WRITTEN = os.path.join(appenv.DATA_DIR, "dualshock-remaps.json")


def _remap_root(config_dir):
    """Where this RetroArch keeps its remaps."""
    config = ra_detect.parse_cfg(os.path.join(config_dir, "retroarch.cfg"))
    value = config.get("input_remapping_directory", "")
    return (ra_detect._resolve_ra_path(value, config_dir) if value and value != "default"
            else os.path.join(config_dir, "config", "remaps"))


def _written():
    try:
        with open(WRITTEN, encoding="utf-8") as handle:
            found = json.load(handle)
        return found if isinstance(found, list) else []
    except (OSError, ValueError):
        return []


def write_core_remap(core_path, config_dir=""):
    """Give a PS1 core a DualShock through a core remap. The path, or ''.

    RetroArch ignores `input_libretro_device_pN` in a config and takes it from
    a remap. Written into RetroArch's own remap folder, once and only where the
    core has no remap: the user can then change or remove it from RetroArch's
    menu, and saving a remap there works, flatpak included.
    """
    core_id = os.path.basename(core_path or "").replace("_libretro.so", "")
    if core_id not in DUALSHOCK_CORES or not config_dir:
        return ""
    name, device = DUALSHOCK_CORES[core_id]
    path = os.path.join(_remap_root(config_dir), name, name + ".rmp")
    written = _written()
    if os.path.exists(path) or path in written:
        return ""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.writelines('input_libretro_device_p%d = "%d"\n' % (port, device)
                              for port in range(1, _PORTS + 1))
        os.makedirs(appenv.DATA_DIR, exist_ok=True)
        with open(WRITTEN, "w", encoding="utf-8") as handle:
            json.dump(written + [path], handle)
    except OSError as error:
        appenv.logger.warning("Could not give %s a DualShock: %s", name, error)
        return ""
    return path
