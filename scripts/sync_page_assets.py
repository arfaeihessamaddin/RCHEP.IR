#!/usr/bin/env python3
"""Synchronize shared markup in the static pages published by GitHub Pages."""

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTROLS_BLOCK = re.compile(r'<script id="rchep-critical-controls">\n.*?</script>', re.S)
HEADER_BLOCK = re.compile(r'<header class="navbar">\n.*?</header>', re.S)


def replace_block(html, pattern, replacement, page, label):
    updated, count = pattern.subn(lambda _: replacement, html)
    if count != 1:
        raise ValueError(f"{page}: expected one {label} block")
    return updated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Report stale pages without writing")
    args = parser.parse_args()

    controls = (ROOT / "assets/js/critical-controls-inline.js").read_text(encoding="utf-8").rstrip()
    controls_block = f'<script id="rchep-critical-controls">\n{controls}\n  </script>'
    navigation = (ROOT / "templates/navigation.html").read_text(encoding="utf-8").strip()
    header = (ROOT / "templates/header.html").read_text(encoding="utf-8").strip()
    updates = {}

    for page in sorted(ROOT.glob("*.html")):
        html = page.read_text(encoding="utf-8")
        if 'assets/js/main.js' not in html:
            continue
        current_link = f'href="{page.name}" class="nav-link"'
        current_navigation = navigation.replace(
            current_link, f'href="{page.name}" class="nav-link active" aria-current="page"'
        )
        try:
            updated = replace_block(html, CONTROLS_BLOCK, controls_block, page.name, "critical controls")
            current_header = header.replace("<!-- SITE_NAVIGATION -->", current_navigation)
            updated = replace_block(updated, HEADER_BLOCK, current_header, page.name, "site header")
        except ValueError as error:
            parser.exit(1, f"{error}\n")
        if updated != html:
            updates[page] = updated

    if args.check and updates:
        for page in updates:
            print(f"{page.name}: shared markup is out of date")
        print("Run python3 scripts/sync_page_assets.py")
        return 1

    for page, html in updates.items():
        page.write_text(html, encoding="utf-8")
        print(f"Updated {page.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
