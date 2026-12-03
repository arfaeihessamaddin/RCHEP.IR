"""Render verification, welcome, and seminar announcement emails."""

import re
from pathlib import Path
from string import Template

from mail_delivery import MAIL_USER
from seminar_calendar import to_gregorian

TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates/mail"


def render_email(template_name, **fields):
    template = Template((TEMPLATE_DIR / f"{template_name}.html").read_text(encoding="utf-8"))
    return template.substitute(**fields)


NOTICE_POSTER_CID = "rchep-notice-poster"
DEFAULT_LOCATION = "\u0627\u062a\u0627\u0642 \u0633\u0645\u06cc\u0646\u0627\u0631 RCHEP (\u062f\u0627\u0646\u0634\u06a9\u062f\u0647 \u0641\u06cc\u0632\u06cc\u06a9) + \u0645\u062c\u0627\u0632\u06cc (vc.sharif.edu/ch/physics-high-energy)"

PLACEHOLDER_PATTERN = re.compile(
    r"\[\s*(?:image|cid|attachment|inline)\s*:[^\]]*\]"
    r"|(?:i?mage|cid|attachment|inline)\s*:\s*\S*"
    r"|\b[\w\-]{6,}\.(?:jpe?g|png|gif|bmp|webp|tiff?|svg|heic|pdf)\b",
    re.IGNORECASE,
)


def has_placeholder(*values):
    """\u0622\u06cc\u0627 \u0645\u062a\u0646 \u0627\u0631\u062c\u0627\u0639 \u062e\u0627\u0645 \u062a\u0635\u0648\u06cc\u0631 \u06cc\u0627 \u0646\u0627\u0645 \u067e\u0631\u0648\u0646\u062f\u0647 \u062f\u0627\u0631\u062f\u061f (\u0647\u0645\u0627\u0646 \u0627\u0634\u062a\u0628\u0627\u0647\u06cc \u06a9\u0647 \u062f\u0631 \u0627\u0637\u0644\u0627\u0639\u06cc\u0647\u0654 25 \u0622\u0628\u0627\u0646 \u0631\u062e \u062f\u0627\u062f)"""
    return any(value and PLACEHOLDER_PATTERN.search(str(value)) for value in values)


def clean_field(value):
    """\u062d\u0630\u0641 \u0627\u0631\u062c\u0627\u0639\u200c\u0647\u0627\u06cc \u062a\u0635\u0648\u06cc\u0631\u06cc \u0648 \u0646\u0627\u0645 \u067e\u0631\u0648\u0646\u062f\u0647\u200c\u0647\u0627 \u0627\u0632 \u06cc\u06a9 \u0641\u06cc\u0644\u062f."""
    return PLACEHOLDER_PATTERN.sub(" ", str(value or "")).strip(" -\u2014:\u060c,")


def weekday_name(day, month):
    """\u0646\u0627\u0645 \u0631\u0648\u0632 \u0647\u0641\u062a\u0647 \u0627\u0632 \u062a\u0627\u0631\u06cc\u062e \u0634\u0645\u0633\u06cc."""
    try:
        gregorian = to_gregorian(int(day), str(month))
        if gregorian:
            names = ["\u062f\u0648\u0634\u0646\u0628\u0647", "\u0633\u0647\u200c\u0634\u0646\u0628\u0647", "\u0686\u0647\u0627\u0631\u0634\u0646\u0628\u0647", "\u067e\u0646\u062c\u0634\u0646\u0628\u0647", "\u062c\u0645\u0639\u0647", "\u0634\u0646\u0628\u0647", "\u06cc\u06a9\u0634\u0646\u0628\u0647"]
            return names[gregorian.weekday()]
    except Exception:
        pass
    return ""


def build_verification_email(name, token):
    subject = f"تأیید عضویت در فهرست سمینارهای مرکز فیزیک انرژی بالا (کد: {token[:8]})"
    html = render_email("verification", name=name or "گرامی", address=MAIL_USER, token=token)
    return subject, html


def build_welcome_email():
    """متن و سرصفحهٔ ایمیل خوشآمد (یک متن مشترک برای همهٔ مسیرها)."""
    subject = "عضویت شما در فهرست سمینارهای RCHEP تأیید شد"
    html = render_email("welcome")
    return subject, html


def build_notice_html(kind, details, inline_poster=False, note=None):
    """\u0642\u0627\u0644\u0628 \u0622\u0631\u0627\u0633\u062a\u0647\u060c \u0631\u0627\u0633\u062a\u200c\u0686\u06cc\u0646 \u0648 \u0628\u06cc\u200c\u062d\u0627\u0634\u06cc\u0647\u0654 \u0627\u0637\u0644\u0627\u0639\u06cc\u0647 (\u0633\u0645\u06cc\u0646\u0627\u0631 \u06cc\u0627 \u0646\u0634\u0633\u062a)."""
    title = clean_field(details.get("title", ""))
    speaker = clean_field(details.get("speaker", ""))
    affiliation = clean_field(details.get("affiliation", ""))
    day = str(details.get("day", "") or "").strip()
    month = clean_field(details.get("month", ""))
    year = clean_field(details.get("year", ""))
    time_text = clean_field(details.get("time", ""))
    location = clean_field(details.get("location", ""))
    if not location or "\u062c\u0646\u0627\u0628" in location:
        location = DEFAULT_LOCATION

    date_display = clean_field(details.get("date_display", "")) or " ".join(
        part for part in [clean_field(details.get("weekday", "")) or weekday_name(day, month), day, month, year] if part
    )

    if kind == "seminar":
        pill = "\u0633\u0645\u06cc\u0646\u0627\u0631 \u0641\u06cc\u0632\u06cc\u06a9 \u0627\u0646\u0631\u0698\u06cc \u0628\u0627\u0644\u0627"
    else:
        pill = "\u0646\u0634\u0633\u062a \u0639\u0644\u0645\u06cc \u0645\u0631\u06a9\u0632"

    rows = []
    if speaker:
        rows.append(("\u0633\u062e\u0646\u0631\u0627\u0646", f"{speaker} ({affiliation})" if affiliation else speaker))
    if date_display:
        rows.append(("\u0632\u0645\u0627\u0646", f"{date_display}" + (f" \u2014 \u0633\u0627\u0639\u062a {time_text}" if time_text else "")))
    if location:
        rows.append(("\u0645\u06a9\u0627\u0646", location))

    rows_html = "".join(
        '<tr><td style="padding:7px 0;color:#64748b;width:90px;vertical-align:top;">' + label + ":"
        + '</td><td style="padding:7px 0;color:#0f172a;font-weight:600;">' + value + "</td></tr>"
        for label, value in rows
    )

    note_text = clean_field(note or "") if note else ""
    note_html = (
        '<div style="background: #fffbeb; border: 1px solid #fcd34d; color: #92400e; '
        'border-radius: 10px; padding: 10px 14px; margin: 14px 0 0; font-size: 0.9rem; '
        'line-height: 1.8;">' + note_text + "</div>"
    ) if note_text else ""

    poster_html = ""
    if inline_poster:
        poster_html = (
            '<img src="cid:' + NOTICE_POSTER_CID + '" alt="\u067e\u0648\u0633\u062a\u0631" '
            'style="width:100%;max-width:640px;border:1px solid #e2e8f0;border-radius:10px;margin:20px 0 2px;display:block;">'
        )

    return render_email(
        "notice", pill=pill, title=title, note_html=note_html,
        rows_html=rows_html, poster_html=poster_html, address=MAIL_USER,
    )
