"""Shared poster paths and HTML preload markup."""

import os
import re
from pathlib import Path

POSTER_SRC = re.compile(r'data-poster="([^"]+)"')
POSTER_PRELOAD = re.compile(
    r'^  <link rel="preload" as="image" href="/assets/images/events/[^"]+-preview\.jpg">\n',
    re.M,
)


def preview_path(src):
    base, _ = os.path.splitext(src)
    return f"{base}-preview.jpg"


def expected_preload(html):
    """Prefer the first upcoming seminar poster, then the first poster on the page."""
    upcoming = re.search(r'id="hep-upcoming"(.*?)(?:</section>|$)', html, re.S)
    first_poster = POSTER_SRC.search(upcoming[1]) if upcoming else None
    first_poster = first_poster or POSTER_SRC.search(html)
    return preview_path(first_poster[1]) if first_poster else None


def sync_preview_preload(html, root):
    preview = expected_preload(html)
    if not preview:
        return POSTER_PRELOAD.sub('', html)
    if not (Path(root) / preview).is_file():
        return html

    link = f'  <link rel="preload" as="image" href="/{preview}">\n'
    updated, count = POSTER_PRELOAD.subn(lambda _: link, html, count=1)
    return updated if count else html.replace('</head>', f'{link}</head>', 1)
