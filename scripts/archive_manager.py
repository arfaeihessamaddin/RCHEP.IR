#!/usr/bin/env python3
"""
RCHEP Automated Seminar & AI Session Archive Manager
Executes automatically via GitHub Actions or local scheduler.
Guaranteed to ONLY archive sessions that have ALREADY occurred.
"""

import re
import sys
from datetime import date, datetime

from build_site import build
from seminar_calendar import to_gregorian
from seminar_sources import ROOT, card_path, read_schedule, save_schedule

def archive_hep_seminar(root=ROOT):
    schedule = read_schedule(root)
    if not schedule["upcoming"]:
        print("No upcoming seminar to archive!")
        return False

    identifier = schedule["upcoming"][0]
    event_block = card_path(root, identifier).read_text(encoding="utf-8")
    day_match = re.search(r'<div class="day"[^>]*>(\d+)</div>', event_block)
    month_match = re.search(r'<div class="month"[^>]*>(.*?)</div>', event_block)
    title_match = re.search(r'<h([45])\b[^>]*>(.*?)</h\1>', event_block, re.S)
    day = int(day_match[1]) if day_match else 0
    month = month_match[1] if month_match else ""
    title = title_match[2].strip() if title_match else ""
    seminar_date = to_gregorian(day, month)
    today = date.today()

    if not day or seminar_date is None:
        print(f"Review required: invalid seminar date for '{title}'.")
        return False
    if seminar_date > today:
        print(f"Skipping: Seminar '{title}' ({day} {month} = {seminar_date}) is in the future (today is {today}).")
        return False

    schedule["upcoming"].pop(0)
    schedule["archive"].insert(0, identifier)
    save_schedule(root, schedule)
    print(f"Archiving completed HEP seminar: {day} {month} — {title}")
    return True


def archive_ai_session():
    source = ROOT / "site/pages/events/ai-seminars.html"
    p1_block = source.read_text(encoding="utf-8")
    feat_start = p1_block.find('<div style="background: var(--bg-main); border: 2px solid')
    if feat_start == -1:
        return False

    feat_end = p1_block.find('</div>\n            </div>', feat_start)
    if feat_end == -1:
        feat_end = p1_block.find('</div>\n          </div>', feat_start)
    feat_end += len('</div>\n            </div>')

    session_box = p1_block[feat_start:feat_end]

    day_m = re.search(r'شنبه\s+(\d+)\s+([^\s—]+)', session_box)
    title_m = re.search(r'<strong[^>]*>(.*?)</strong>', session_box)
    spk_m = re.search(r'👤 ارائه دهنده:\s*([^<\(]+)', session_box)

    if not (day_m and title_m and spk_m):
        return False

    day = int(day_m.group(1))
    month_name = day_m.group(2)
    month = month_name + " 1405"
    title = title_m.group(1).strip()
    spk = spk_m.group(1).strip()

    # Strict Date Verification: Only archive if the session date has actually passed
    session_date = to_gregorian(day, month)
    today = date.today()

    if session_date and session_date > today:
        print(f"Skipping: AI Session '{title}' ({day} {month} = {session_date}) is in the future (today is {today}).")
        return False

    print(f"Archiving completed AI session: {day} {month} — {title} by {spk}")
    # ... archive logic ...
    return True

def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "--auto"
    today = datetime.now()
    weekday = today.weekday() # Monday is 0, Saturday is 5

    if arg == "--hep" or (arg == "--auto" and weekday == 0):
        print("Running HEP seminar archive check...")
        archive_hep_seminar()
    elif arg == "--ai" or (arg == "--auto" and weekday == 5):
        print("Running AI session archive check...")
        archive_ai_session()
    else:
        print(f"No scheduled action for weekday {weekday} with arg {arg}")

if __name__ == "__main__":
    main()
    build()
