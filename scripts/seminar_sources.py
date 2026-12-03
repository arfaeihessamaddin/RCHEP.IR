"""Small editable seminar cards and the list that places them on the site."""

import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
STATES = ("upcoming", "archive")
MONTH_COMMENTS = {
    "فروردین": "Farvardin", "اردیبهشت": "Ordibehesht", "خرداد": "Khordad",
    "تیر": "Tir", "مرداد": "Mordad", "شهریور": "Shahrivar",
    "مهر": "Mehr", "آبان": "Aban", "آذر": "Azar",
    "دی": "Dey", "بهمن": "Bahman", "اسفند": "Esfand",
}


def schedule_path(root):
    return root / "site/seminars/schedule.json"


def read_schedule(root):
    schedule = json.loads(schedule_path(root).read_text(encoding="utf-8"))
    identifiers = [key for state in STATES for key in schedule[state]]
    if any(not re.fullmatch(r"\d{4}-\d{2}-\d{2}", key) for key in identifiers):
        raise ValueError("Seminar IDs must use YYYY-MM-DD")
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("A seminar appears more than once in the schedule")
    return schedule


def save_schedule(root, schedule):
    write_source(schedule_path(root), json.dumps(schedule, indent=2) + "\n")


def write_source(path, content):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
            handle.close()
            temp.chmod(path.stat().st_mode & 0o777)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def card_path(root, identifier):
    return root / "site/seminars" / f"{identifier}.html"


def card_for_date(root, details):
    month = MONTH_COMMENTS.get(details["month"], details["month"])
    marker = f"<!-- {details['day']} {month} {details['year']} -->"
    schedule = read_schedule(root)
    for state in STATES:
        for identifier in schedule[state]:
            path = card_path(root, identifier)
            if marker in path.read_text(encoding="utf-8"):
                return path, marker
    return None, marker


def seminar_sections(root):
    schedule = read_schedule(root)
    sections = {}
    for state in STATES:
        cards = [card_path(root, identifier).read_text(encoding="utf-8").strip() for identifier in schedule[state]]
        if state == "archive":
            cards = [archive_card(card) for card in cards]
        sections[f"seminars-{state}"] = "\n\n".join(cards)
    return sections


def archive_card(card):
    if not re.search(r"<h5\b", card):
        return card
    card = re.sub(r'style="[^"]*border-right:[^"]*"', '', card)
    card = re.sub(r'<span class="badge badge-green"[^>]*>.*?</span>', '', card)
    return card.replace("<h5", "<h4").replace("</h5>", "</h4>")
