"""Regression: explicit online-only announcement updates format and room."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from seminar_text import explicit_meeting_mode, parse_seminar_text, VIRTUAL_ROOM
from seminar_updates import update_seminar_in_site
from email_fetcher import card_agrees

body = "عنوان: Symmetry-resolved entanglement in Lifshitz field theories\nسخنران: محمدرضا محمدی مظفر\nسمینار به صورت  مجازی  برگزار می‌شود.\nلینک اتاق مجازی:\n" + VIRTUAL_ROOM
details = parse_seminar_text(body, "سمینار 14 دی 1405")
assert details["meeting_mode"] == "online" and details["virtual_url"] == VIRTUAL_ROOM
assert "صرفاً مجازی" in details["location"]
assert explicit_meeting_mode("حضوری و مجازی " + VIRTUAL_ROOM)[0] == "hybrid"
assert explicit_meeting_mode("لینک " + VIRTUAL_ROOM) == ("", "")
assert explicit_meeting_mode("به صورت مجازی برگزار می‌شود. " + VIRTUAL_ROOM + "-fake")[1] == ""
assert explicit_meeting_mode("فقط حضوری")[0] == "in_person"
with tempfile.TemporaryDirectory() as temp:
    card = Path(temp) / "card.html"
    marker = "<!-- 14 Dey 1405 -->"
    card.write_text(marker + '\n<div class="event-item"><div class="event-info"><h5>Old title</h5><div class="event-meta"><span data-fa="👤 Test" data-en="👤 Test">Test</span><span data-fa="🕒 دوشنبه ۱۳:۳۰ | حضوری" data-en="🕒 Monday 13:30 | In person">Old location</span></div></div></div>', encoding="utf-8")
    with patch("seminar_updates.card_for_date", return_value=(card, marker)):
        assert update_seminar_in_site(details, {})
        markup = card.read_text(encoding="utf-8")
        assert "Online only" in markup and VIRTUAL_ROOM in markup and "In person" not in markup
        assert card_agrees(markup, details)
        assert not update_seminar_in_site(details, {})
        assert card.read_text(encoding="utf-8").count("seminar-room-link") == 1
print("PASS: explicit online format and link propagate, without duplicate links.")
