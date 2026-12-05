#!/usr/bin/env python3
"""Write the README into docs/index.md as the site's home page.

    python scripts/readme_as_index.py

The site needs a page at `/` and the README is already the project's front
page, so it is generated rather than written twice. `docs/index.md` is ignored
by git and rebuilt on every run.

Only the links move. The README's paths are relative to the repository root,
which is right when GitHub renders it and wrong one directory down: `docs/x.md`
becomes `x.md`, and anything outside `docs/` becomes a URL, since the site
carries no copy of it.

The site's home page also opens with a hero: the README's first sentence, the
install command and the installer link beside the first screenshot. GitHub would show
its button markup as text, so it is added here rather than written in the
README. The command and the link are read from the README's install section, so
the two cannot disagree.
"""

import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOB = "https://github.com/elpendor/deckyemu/blob/main/"

#: Files the README links that the site does not carry. Anything else outside
#: `docs/` is a failure rather than a guess -- see `_rewrite`.
OUTSIDE = ("CONTRIBUTING.md", "LICENSE")

HEADER = (
    "---\n"
    "hide:\n"
    "  - navigation\n"
    "  - toc\n"
    "---\n\n"
    "<!-- Generated from README.md by scripts/readme_as_index.py. "
    "Edit the README, not this file. -->\n\n"
)

#: The title, the opening paragraph and the first screenshot.
_INTRO = re.compile(r"\A(# .+\n\n)((?:.+\n)+)\n(!\[(?:[^\]]|\n)+?\]\([^)]+\))\n")
_COMMAND = re.compile(r"^(curl -fsSL \S+ \| sh)$", re.M)
_INSTALLER = re.compile(r"\((https://\S+/DeckyEmu-install\.desktop)\)")


def _rewrite(text):
    """(markdown, problems) with every relative link made right for docs/."""
    problems = []

    for name in OUTSIDE:
        text = text.replace("](%s)" % name, "](%s%s)" % (BLOB, name))

    # `docs/` is where this file is going, so the prefix comes off.
    text = re.sub(r"\]\(docs/", "](", text)

    for link in re.findall(r"\]\((?!https?:|#)([^)]+)\)", text):
        target = link.split("#", 1)[0]
        if target and not os.path.exists(os.path.join(REPO, "docs", target)):
            problems.append("index.md would link %r, which is not in docs/" % link)

    return text, problems


def _hero(text):
    """(markdown, problems) with the intro turned into the home page hero."""
    intro, command, installer = (
        _INTRO.search(text), _COMMAND.search(text), _INSTALLER.search(text))
    if not (intro and command and installer):
        return text, ["the README's intro, install command or installer link "
                      "has moved; update _hero in readme_as_index.py"]
    title, opening, shot = intro.groups()
    pitch, _, rest = " ".join(opening.split()).partition(". ")
    hero = (
        '<div class="hero" markdown>\n<div class="hero__text" markdown>\n\n'
        "%s\n\nInstall it once from Desktop Mode. Everything after that happens "
        "in Game Mode.\n\n```\n%s\n```\n\n"
        "[Download the installer](%s){ .md-button .md-button--primary }\n"
        "[Getting started](getting-started.md){ .md-button }\n\n"
        "</div>\n\n%s\n\n</div>\n\n%s"
    ) % (pitch + ".", command.group(1), installer.group(1), shot, rest + "\n")
    return title + hero + text[intro.end():], []


def main():
    with open(os.path.join(REPO, "README.md"), encoding="utf-8") as handle:
        text = handle.read()

    text, problems = _rewrite(text)
    if not problems:
        text, problems = _hero(text)
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1

    out = os.path.join(REPO, "docs", "index.md")
    with open(out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(HEADER + text)
    print("wrote docs/index.md from README.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
