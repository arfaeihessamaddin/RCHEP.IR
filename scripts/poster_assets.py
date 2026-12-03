"""Shared poster paths and HTML preload markup."""

import os
import re
from html import escape
from pathlib import Path

MAX_PREVIEW_BYTES = 160 * 1024
MIN_SHRINK = 1.5
POSTER_SRC = re.compile(r'data-poster="([^"]+)"')


def preview_path(src):
    base, _ = os.path.splitext(src)
    return f"{base}-preview.jpg"


def expected_preload(html):
    """Prefer the first upcoming seminar poster, then the first poster on the page."""
    upcoming = re.search(r'id="hep-upcoming"(.*?)(?:</section>|$)', html, re.S)
    first_poster = POSTER_SRC.search(upcoming[1]) if upcoming else None
    first_poster = first_poster or POSTER_SRC.search(html)
    return preview_path(first_poster[1]) if first_poster else None


def preload_link(html, root, override=None):
    preview = override or expected_preload(html)
    if preview and (Path(root) / preview).is_file():
        return f'  <link rel="preload" as="image" href="/{escape(preview)}">\n'
    return ""
