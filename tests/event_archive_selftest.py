#!/usr/bin/env python3
"""Verify calendar edits and archive moves operate on seminar sources."""

import json
import re
import sys
import tempfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from archive_manager import archive_hep_seminar  # noqa: E402
from event_cards import div_end  # noqa: E402
from seminar_sources import card_path, homepage_recent_seminars, read_schedule, save_schedule, schedule_path, seminar_sections  # noqa: E402
from seminar_updates import update_seminar_in_site  # noqa: E402

FIRST = '''<!-- 16 Azar 1405 -->
<div class="event-item" title="Title with > and < characters">
  <div class="event-date-box"><div class="day">16</div><div class="month">آذر ۱۴۰۵</div></div>
  <div class="event-info"><h5>First seminar</h5><div class="event-meta"><span>Speaker</span></div></div>
  <span class="badge badge-blue">Research topic</span>
</div>
'''
SECOND = FIRST.replace("16", "23").replace("First seminar", "Second seminar")
SCHEDULE = {"upcoming": ["1405-09-16", "1405-09-23"], "archive": []}


def main():
    live_markup = (ROOT / "events.html").read_text(encoding="utf-8")
    card_end = 0
    for card in re.finditer(r'<div class="event-item"', live_markup):
        assert card.start() >= card_end, "Event cards must not be nested"
        card_end = div_end(live_markup, card.start())
        assert card_end is not None, "Event card is missing its closing tag"

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        schedule_path(root).parent.mkdir(parents=True)
        schedule_path(root).write_text(json.dumps(SCHEDULE), encoding="utf-8")
        first = card_path(root, SCHEDULE["upcoming"][0])
        second = card_path(root, SCHEDULE["upcoming"][1])
        first.write_text(FIRST, encoding="utf-8")
        second.write_text(SECOND, encoding="utf-8")

        with patch("archive_manager.to_gregorian", return_value=date.max):
            assert not archive_hep_seminar(root)
        assert read_schedule(root) == SCHEDULE
        with patch("archive_manager.to_gregorian", return_value=date.min):
            assert archive_hep_seminar(root)
        assert read_schedule(root) == {"upcoming": ["1405-09-23"], "archive": ["1405-09-16"]}
        assert first.read_text(encoding="utf-8") == FIRST

        sections = seminar_sections(root)
        archived = sections["seminars-archive"]
        assert "Speaker" in archived and "Research topic" in archived
        assert "<h4>First seminar</h4>" in archived
        assert "<!-- 16 Azar 1405 -->" in archived
        assert sections["seminars-upcoming"] == SECOND.strip()

        details = {"day": 16, "month": "آذر", "year": 1405, "title": "Updated seminar title"}
        assert update_seminar_in_site(details, {}, root)
        assert second.read_text(encoding="utf-8") == SECOND
        assert "Updated seminar title" in seminar_sections(root)["seminars-archive"]

        # The homepage considers actual dates, including past talks not yet moved to archive.
        archive_ids = ["1405-09-02", "1405-08-25", "1405-09-09", "1405-08-18"]
        cards = {
            "1405-09-16": ("16", "آذر ۱۴۰۵", "Recent but unarchived"),
            "1405-09-09": ("09", "آذر ۱۴۰۵", "Newest archived"),
            "1405-09-02": ("02", "آذر ۱۴۰۵", "Second newest"),
            "1405-08-25": ("25", "آبان ۱۴۰۵", "Older"),
            "1405-08-18": ("18", "آبان ۱۴۰۵", "Oldest"),
            "1405-09-23": ("23", "آذر ۱۴۰۵", "Future seminar"),
        }
        for identifier, (day, month, title) in cards.items():
            card = FIRST.replace('<div class="day">16</div>', f'<div class="day">{day}</div>')
            card = card.replace("آذر ۱۴۰۵", month).replace("First seminar", title)
            card_path(root, identifier).write_text(card, encoding="utf-8")
        schedule = read_schedule(root)
        schedule["archive"] = archive_ids
        schedule["upcoming"] = ["1405-09-16", "1405-09-23"]
        save_schedule(root, schedule)
        homepage = homepage_recent_seminars(root, today=date(2026, 12, 9))
        assert homepage.index("Recent but unarchived") < homepage.index("Newest archived") < homepage.index("Second newest")
        assert "Older" not in homepage and "Oldest" not in homepage
        assert "Future seminar" not in homepage
        assert homepage.count('class="event-item"') == 3
        assert r"\n" not in homepage

    print("Archive moves preserve source cards; homepage selects the latest three completed talks automatically.")


if __name__ == "__main__":
    main()
