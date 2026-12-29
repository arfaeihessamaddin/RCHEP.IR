"""Offline regression tests: independent sources, deadline and no SMTP for site phase."""
import email
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import email_fetcher as fetch
import mail_delivery

NOW = datetime(2026, 12, 28, 10, 0, tzinfo=ZoneInfo("Asia/Tehran"))
from email.message import EmailMessage
raw = EmailMessage()
raw["From"] = "Organizer <niloofarvardian@gmail.com>"
raw["To"] = "member@example.org"
raw["Subject"] = "سمینار هفتگی مرکز - ۷ دی ۱۴۰۵"
raw["Date"] = "Sun, 27 Dec 2026 12:00:00 +0000"
raw.set_content("عنوان: An original physics seminar\nسخنران: Test Speaker\nزمان: ۱۳:۳۰")
details = {"title": "An original physics seminar", "speaker": "Test Speaker", "year": "1405", "day": "07", "month": "دی", "time": "۱۳:۳۰"}
calls = []

class FakeIMAP:
    def __init__(self, host, port, timeout):
        calls.append(host)
        assert timeout == 15
        if host == "sharif.test":
            raise TimeoutError("simulated Sharif outage")
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def login(self, user, password):
        pass
    def select(self, mailbox, readonly=False):
        assert readonly
        return "OK", []
    def search(self, *args):
        return "OK", [b"1"]
    def fetch(self, mid, query):
        assert "BODY.PEEK" in query
        return "OK", [(b"1", raw.as_bytes())]

configs = [("Sharif", "sharif.test", "test", "test"), ("Gmail", "gmail.test", "test", "test")]
with tempfile.TemporaryDirectory() as temp:
    path = Path(temp) / "stage.json"
    card = Path(temp) / "card.html"
    card.write_text("An original physics seminar Test Speaker", encoding="utf-8")
    with patch.object(fetch, "account_configs", return_value=configs), \
         patch.object(fetch.imaplib, "IMAP4_SSL", FakeIMAP), \
         patch.object(fetch, "parse_seminar_text", return_value=details), \
         patch.object(fetch, "card_for_date", return_value=(card, "marker")), \
         patch.object(fetch, "save_posters", return_value={}), \
         patch.object(fetch, "update_seminar_in_site"), \
         patch.object(fetch, "build"), \
         patch.object(mail_delivery.smtplib, "SMTP", side_effect=AssertionError("SMTP must not be used")):
        assert fetch.stage_website_updates(path, NOW)
        import json
        stage = json.loads(path.read_text())
        assert stage["health"] == {"Sharif": "failed", "Gmail": "ok"}
        assert len(stage["notices"]) == 1
        assert calls == ["sharif.test", "gmail.test"]
        with patch.dict(os.environ, {"RCHEP_DRY_RUN": "1"}):
            assert mail_delivery.send_smtp_email("member@example.org", "test", "<p>test</p>") is False

assert fetch.notice_is_future(details, NOW)
assert not fetch.notice_is_future(details, NOW.replace(hour=14))
assert not fetch.notice_is_future(dict(details, day="06"), NOW)
assert not fetch.notice_is_future(dict(details, year="1404"), NOW)
print("PASS: Sharif failure does not block Gmail; site-only phase and dry-run never send; elapsed notices refused.")
