"""Find complete event-card DIVs without depending on their indentation."""

import re

DIV_TAG = re.compile(r'''<!--.*?-->|</?div\b(?:[^>"']|"[^"]*"|'[^']*')*>''', re.S | re.I)


def div_end(html, start):
    """Return the index after the closing tag of the DIV at start."""
    opening = DIV_TAG.match(html, start)
    if not opening or not opening[0].lower().startswith("<div"):
        return None

    depth = 1
    for tag in DIV_TAG.finditer(html, opening.end()):
        if tag[0].startswith("<!--"):
            continue
        depth += -1 if tag[0].startswith("</") else 1
        if depth == 0:
            return tag.end()
    return None
