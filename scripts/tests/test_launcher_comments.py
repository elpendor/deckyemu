#!/usr/bin/env python3
"""Nothing in a generated launcher can be made to run by naming a file.

    python scripts/tests/test_launcher_comments.py

The `exec` line quotes every argument, so the arguments were never the way in.
The header comments were: they are built with `%`, and a value carrying a
newline closes the comment and leaves the rest of the line as the next command
in a script Steam runs. A title is whatever was typed and a ROM filename may
contain a newline on Linux, so neither is ours to trust.

Checked by tokenising the script the way a shell reads it rather than by
looking at lines. A line-based check cannot tell a second command apart from
the middle of a correctly quoted argument -- `shlex.quote` of a path with a
newline in it is a single-quoted string spanning two lines, which is safe and
looks exactly like the bug.
"""

import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import check, section, summary  # noqa: E402

import launchers  # noqa: E402

section("a launcher's header comments cannot become commands")

_rom = "/roms/rom\nrm -rf ~\n.sfc"
_core = "/cores/snes9x_libretro.so"
_path = launchers.write_launcher(
    {"kind": "native", "exe": "/usr/bin/retroarch"},
    "Game\ntouch /tmp/pwned\n",
    _core,
    _rom,
    hide_osd="keep",
)
_body = open(_path, encoding="utf-8").read()

# comments=True is the whole point: it strips `#` to end of line exactly as sh
# does, so anything a value pushed past a newline survives as a word here.
_words = shlex.split(_body, comments=True)

check("nothing the title carried survives as a word",
      [w for w in _words if w in ("touch", "/tmp/pwned")], [])


def _runs(*words):
    """Whether `words` appear next to each other, in order, as commands would."""
    return any(
        _words[at:at + len(words)] == list(words)
        for at in range(len(_words) - len(words) + 1)
    )


# The sequence rather than the words. A launcher legitimately contains `rm` --
# the launch gate takes its own approval token with one -- so asking whether the
# word appears anywhere answers "yes" for a script that is perfectly safe, which
# is a check that fails without anything being wrong. What was injected is
# `rm -rf ~`, adjacent and in that order, and that is what must not be there.
check("and nothing the ROM path carried does either", _runs("rm", "-rf", "~"), False)
check("the one rm in it is the gate's own, taking its token",
      _runs("rm", "-f"), True)
# The emulator is no longer `exec`ed (format 62): it runs between the start
# time and `_dke_status=$?`, which takes how it ended. Every `exec` left only
# redirects this shell's descriptors: `exec >>log 2>&1` for the launch log, and
# `exec 3<>pipe` (or `3</dev/null`) for the in-game page's command pipe. The
# check that matters is unchanged: one command runs, and it is the emulator.
_execs = [at for at, word in enumerate(_words) if word == "exec"]
_redirect = re.compile(r"^\d*[<>]")
check("no exec runs a command",
      [_words[at + 1] for at in _execs if not _redirect.match(_words[at + 1])], [])
check("the emulator runs once", _words.count("_dke_status=$?"), 1)
_status = _words.index("_dke_status=$?")
# `_dke_t0=$(date +%s)` splits into two words, the second ending the timing.
_started = max(at for at, word in enumerate(_words[:_status]) if word == "+%s)")
_argv = _words[_started + 1:_status]
check("which is the emulator", _argv[:1], ["/usr/bin/retroarch"])
# The command ends with `<&3`, its stdin, which is a redirection and no word.
_argv = _argv[:-1] if _argv[-1:] == ["<&3"] else _argv
check("with the whole ROM path as one argument, newlines and all",
      _argv[-1], _rom)
check("and the core it was asked for", _argv[-2:], [_core, _rom][-2:])

# Flattened rather than dropped: the header is what someone reads to find out
# which ROM a launcher points at, so the value still has to be shown.
_lines = _body.splitlines()
check("the title is still readable in the header",
      any(line.startswith("# Game: Game touch /tmp/pwned") for line in _lines), True)
check("and so is the ROM path",
      any("rom rm -rf ~ .sfc" in line for line in _lines if line.startswith("# ROM:")),
      True)

section("the same for the launcher that opens an emulator's own window")

_gui = launchers.write_gui_launcher(
    {"id": "example", "kind": "appimage", "target": "/emus/example.AppImage"},
    "Example\necho no\n",
)
_gui_words = shlex.split(open(_gui, encoding="utf-8").read(), comments=True)
check("an emulator's name cannot add a command either",
      [w for w in _gui_words if w in ("echo", "no")], [])
check("and that launcher runs one command too", _gui_words.count("exec"), 1)


if __name__ == "__main__":
    summary()
