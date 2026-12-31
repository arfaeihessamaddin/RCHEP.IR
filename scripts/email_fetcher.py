#!/usr/bin/env python3
"""Fetch approved RCHEP seminar announcements and update their event cards."""

import email
import email.utils
import imaplib
import os
import argparse
import html
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from build_site import build
from mail_text import decode_mime, normalize_text
from seminar_posters import save_posters
from seminar_text import extract_body, is_own_notice, parse_seminar_text, plausible_title
from seminar_updates import update_seminar_in_site
from seminar_calendar import to_gregorian
from seminar_sources import ROOT, card_for_date

APPROVED_SENDERS = ("niloofarvardian@gmail.com", "pouya.si74@gmail.com")


def extract_contact_addresses(message):
    """
    نشانی‌های موجود در سرصفحه‌های گیرندگان (To / Cc) یک ایمیل اعلام سمینار را
    استخراج می‌کند؛ بدون تکرار و بدون نشانی‌های داخلی خود مرکز.
    """
    found = []
    for header in ("To", "Cc", "Resent-To", "Resent-Cc"):
        for value in message.get_all(header, []):
            for _name, addr in email.utils.getaddresses([decode_mime(value)]):
                addr = (addr or "").strip().lower()
                if "@" in addr:
                    found.append(addr)

    seen, unique = set(), []
    for addr in found:
        if addr not in seen:
            seen.add(addr)
            unique.append(addr)
    return unique


# Only the explicitly approved seminar organizers may supply public content.
OFFICIAL_SENDERS = frozenset((*APPROVED_SENDERS, "rchep@physics.sharif.edu", "rchep@physics.sharif.ir"))
TEHRAN = ZoneInfo("Asia/Tehran")
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def event_date(details):
    if str(details.get("year")) != "1405":
        return None  # current schedule covers only 1405; never infer dates in another year
    try:
        return to_gregorian(int(details["day"]), details["month"])
    except (KeyError, ValueError, TypeError):
        return None


def notice_is_future(details, now=None):
    now = now or datetime.now(TEHRAN)
    day = event_date(details)
    if day is None:
        return False
    if day != now.date():
        return day > now.date()
    match = re.search(r"(?<!\d)(\d{1,2})\s*[:：]\s*(\d{2})(?!\d)", str(details.get("time", "")).translate(DIGITS))
    if not match:
        return False
    hour, minute = map(int, match.groups())
    return hour < 24 and minute < 60 and (now.hour, now.minute) < (hour, minute)


def account_configs():
    return [
        ("Sharif", os.environ.get("SHARIF_MAIL_HOST") or "physics.sharif.edu",
         os.environ.get("SHARIF_MAIL_USER"), os.environ.get("SHARIF_MAIL_PASSWORD")),
        ("Gmail", "imap.gmail.com", os.environ.get("GMAIL_USER"), os.environ.get("GMAIL_APP_PASSWORD")),
    ]


def collect_announcements(now=None):
    """Read each mailbox independently. No SMTP, subscription changes, or read flags."""
    now = now or datetime.now(TEHRAN)
    candidates, health, blocked_dates = {}, {}, set()
    for label, host, user, password in account_configs():
        if not user or not password:
            health[label] = "not configured"
            print(f"::warning::{label} mailbox not configured.")
            continue
        try:
            with imaplib.IMAP4_SSL(host, 993, timeout=15) as mail:
                mail.login(user, password)
                status, _ = mail.select("INBOX", readonly=True)
                if status != "OK":
                    raise RuntimeError("Inbox select failed")
                # Look back by date rather than the last 25 messages; high-volume
                # personal Gmail must not crowd out approved seminar notices.
                since = (now - timedelta(days=14)).strftime("%d-%b-%Y")
                status, data = mail.search(None, "SINCE", since, "OR", "FROM", "niloofarvardian@gmail.com",
                                           "OR", "FROM", "pouya.si74@gmail.com", "OR",
                                           "FROM", "rchep@physics.sharif.edu", "FROM", "rchep@physics.sharif.ir")
                if status != "OK":
                    raise RuntimeError("Inbox search failed")
                ids = data[0].split() if data and data[0] else []
                # Search by sender before obtaining message bodies.
                for mid in reversed(ids):
                    status, data = mail.fetch(mid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                    if status != "OK" or not data or not isinstance(data[0], tuple):
                        continue
                    header = email.message_from_bytes(data[0][1])
                    sender = email.utils.parseaddr(decode_mime(header.get("From", "")))[1].lower()
                    subject = decode_mime(header.get("Subject", ""))
                    normalized = normalize_text(subject).casefold()
                    if sender not in OFFICIAL_SENDERS or is_own_notice(subject):
                        continue
                    if not any(term in normalized for term in ("سمینار", "هوشواره", "seminar")):
                        continue
                    if any(term in normalized for term in ("ai seminar", "هوش مصنوعی", "هوشواره")) or sender == "pouya.si74@gmail.com":
                        print("Review required: AI series has a separate calendar; skipped HEP update.")
                        continue
                    change_subject = any(term in normalized for term in ("لغو", "تعویق", "موکول", "cancel", "postpon", "reschedul"))
                    status, data = mail.fetch(mid, "(BODY.PEEK[])")
                    if status != "OK" or not data or not isinstance(data[0], tuple):
                        continue
                    message = email.message_from_bytes(data[0][1])
                    body = extract_body(message)
                    if change_subject or any(term in normalize_text(body).casefold() for term in ("لغو می", "لغو شد", "موکول", "cancelled", "canceled", "postponed")):
                        # Never send an older invitation when a cancellation/change is present.
                        for number, month in re.findall(r"(\d{1,2})\s*(مهر|آبان|آذر|دی|بهمن|اسفند)", (subject + "\n" + body).translate(DIGITS)):
                            blocked_dates.add(to_gregorian(int(number), month))
                        print("Review required: possible schedule change; affected dates withheld.")
                        continue
                    details = parse_seminar_text(body, subject)
                    if not details or not plausible_title(details.get("title", "")):
                        continue
                    day = event_date(details)
                    if day is None or day < now.date() - timedelta(days=7):
                        continue
                    try:
                        stamp = email.utils.parsedate_to_datetime(message.get("Date", ""))
                        if stamp.tzinfo is None:
                            stamp = stamp.replace(tzinfo=timezone.utc)
                    except (TypeError, ValueError, AttributeError):
                        continue
                    # Newest valid announcement wins across both mailboxes.
                    if day not in candidates or stamp > candidates[day][0]:
                        candidates[day] = (stamp, details, message)
                health[label] = "ok"
                print(f"{label} inbox successfully examined.")
        except Exception as exc:
            health[label] = "failed"
            print(f"::warning::{label} inbox unavailable ({type(exc).__name__}); continuing independently.")
    return {day: item for day, item in candidates.items() if day not in blocked_dates}, health


def card_agrees(markup, details):
    if not all(html.escape(details[field], quote=True) in markup for field in ("title", "speaker")):
        return False
    expected = {"online": "Online only", "hybrid": "Hybrid", "in_person": "In person only"}.get(details.get("meeting_mode"))
    if expected and expected not in markup:
        return False
    if details.get("virtual_url") and details["virtual_url"] not in markup:
        return False
    return True


def stage_website_updates(stage_path, now=None):
    now = now or datetime.now(TEHRAN)
    candidates, health = collect_announcements(now)
    staged = []
    for day, (_, details, message) in sorted(candidates.items()):
        source, _ = card_for_date(ROOT, details)
        if source is None:
            print("Review required: announcement has no matching HEP card.")
            continue
        posters = save_posters(message, details["day"], details["month"])
        update_seminar_in_site(details, posters)
        # Do not queue a newsletter unless the website card now agrees.
        markup = source.read_text(encoding="utf-8")
        if not card_agrees(markup, details):
            print("Review required: card and announcement differ; not queued.")
            continue
        if notice_is_future(details, now):
            staged.append({
                "details": details,
                "contacts": extract_contact_addresses(message),
                "poster": posters.get("fa") or posters.get("en") or posters.get("unclassified"),
            })
    build()
    # Stage only in runner temporary storage; never publish message metadata.
    path = Path(stage_path)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as handle:
        json.dump({"health": health, "notices": staged}, handle, ensure_ascii=False)
    return any(state == "ok" for state in health.values())


def send_staged_notices(stage_path, now=None):
    import newsletter_manager
    now = now or datetime.now(TEHRAN)
    state = json.loads(Path(stage_path).read_text(encoding="utf-8"))
    for candidate in state["notices"]:
        details = candidate["details"]
        if not notice_is_future(details, now):
            print("Skipped elapsed seminar; no retrospective mailing.")
            continue
        # Recheck the committed card immediately before sending.
        source, _ = card_for_date(ROOT, details)
        if source is None or not card_agrees(source.read_text(encoding="utf-8"), details):
            print("Review required: current card differs from staged announcement.")
            continue
        newsletter_manager.add_confirmed_contacts(candidate["contacts"], source="approved-seminar-list")
        newsletter_manager.broadcast_seminar(details, candidate["poster"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("stage", "send-staged", "check-health"))
    parser.add_argument("stage_path")
    args = parser.parse_args()
    if args.mode == "stage":
        return 0 if stage_website_updates(args.stage_path) else 1
    if args.mode == "send-staged":
        send_staged_notices(args.stage_path)
        return 0
    health = json.loads(Path(args.stage_path).read_text(encoding="utf-8"))["health"]
    return 0 if health and all(value == "ok" for value in health.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
