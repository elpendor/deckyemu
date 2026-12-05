"""MkDocs hooks for the docs site, loaded from mkdocs.yml.

Each page under docs/ opens with a "Back to the README" link for people reading
it on GitHub. On the site the README is the home page and the nav is always
there, so the link would only send readers off the site; it is dropped here.
"""

import re

_BACK = re.compile(r"^Back to \[the README\]\(https://github\.com/[^)]+\)\.\n\n?", re.M)


def on_page_markdown(markdown, **kwargs):
    return _BACK.sub("", markdown)
