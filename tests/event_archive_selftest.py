#!/usr/bin/env python3
"""Verify that event automation preserves complete, independent cards."""

import re
import sys
import tempfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import archive_manager  # noqa: E402
import email_fetcher  # noqa: E402
from event_cards import div_end  # noqa: E402

FIXTURE = '''<html><head></head><body>
<!-- Column 1: High Energy Physics Seminars -->
<div id="hep-upcoming"><div class="events-list">
  <!-- 16 Azar 1405 -->
  <div class="event-item" title="Title with > and < characters">
    <div class="event-date-box"><div class="day">16</div><div class="month">آذر ۱۴۰۵</div></div>
    <div class="event-info"><h5>First seminar</h5><div class="event-meta"><span>Speaker</span></div></div>
    <span class="badge badge-blue">Research topic</span>
  </div>
  <!-- 23 Azar 1405 -->
  <div class="event-item">
    <div class="event-date-box"><div class="day">23</div><div class="month">آذر ۱۴۰۵</div></div>
    <div class="event-info"><h5>Second seminar</h5></div>
  </div>
</div></div>
<div id="hep-archive"><div class="events-list"></div></div>
</body></html>'''


def section(html, anchor):
    start = html.index(f'<div id="{anchor}"')
    return html[start:div_end(html, start)]


def main():
    live_markup = (ROOT / "events.html").read_text(encoding="utf-8")
    card_end = 0
    for card in re.finditer(r'<div class="event-item"', live_markup):
        assert card.start() >= card_end, "Event cards must not be nested"
        card_end = div_end(live_markup, card.start())
        assert card_end is not None, "Event card is missing its closing tag"

    with tempfile.TemporaryDirectory() as directory:
        page = Path(directory) / "events.html"
        page.write_text(FIXTURE, encoding="utf-8")
        with patch.object(archive_manager, "EVENTS_PATH", str(page)):
            with patch.object(archive_manager, "to_gregorian", return_value=date.max):
                assert not archive_manager.archive_hep_seminar()
            assert page.read_text(encoding="utf-8") == FIXTURE
            with patch.object(archive_manager, "to_gregorian", return_value=date.min):
                assert archive_manager.archive_hep_seminar()

        updated = page.read_text(encoding="utf-8")
        remaining = section(updated, "hep-upcoming")
        archived = section(updated, "hep-archive")
        assert "<!-- 16 Azar 1405 -->" not in remaining
        assert "<!-- 23 Azar 1405 -->" in remaining
        assert "<!-- 16 Azar 1405 -->" in archived
        start = archived.index('<div class="event-item"')
        card = archived[start:div_end(archived, start)]
        assert "Speaker" in card and "Research topic" in card
        assert card.count('<div class="event-item"') == 1

        details = {"day": 16, "month": "آذر", "year": 1405, "title": "Updated seminar title"}
        with patch.object(email_fetcher, "EVENTS_PATH", str(page)):
            assert email_fetcher.update_seminar_in_site(details, {})
        edited = page.read_text(encoding="utf-8")
        assert section(edited, "hep-upcoming") == remaining
        assert "Updated seminar title" in section(edited, "hep-archive")

    print("Event archive moves complete cards and email updates stay within the dated card.")


if __name__ == "__main__":
    main()
