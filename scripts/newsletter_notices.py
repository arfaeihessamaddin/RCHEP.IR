"""Broadcast seminar notices and deliver the queued announcements."""

import os
import re
from datetime import datetime, timezone

import newsletter_state as storage
from mail_delivery import MAIL_PASSWORD, _load_send_guard, mask_email, send_smtp_email
from newsletter_state import load_json, save_json
from newsletter_templates import NOTICE_POSTER_CID, build_notice_html, clean_field, has_placeholder, weekday_name

def resolve_poster_path(poster):
    """\u0646\u0634\u0627\u0646\u06cc \u06a9\u0627\u0645\u0644 \u067e\u0648\u0633\u062a\u0631 \u062f\u0631 \u0645\u062e\u0632\u0646 \u0631\u0627 \u0628\u0631\u0645\u06cc\u200c\u06af\u0631\u062f\u0627\u0646\u062f (\u0627\u06af\u0631 \u0648\u062c\u0648\u062f \u062f\u0627\u0634\u062a\u0647 \u0628\u0627\u0634\u062f)."""
    if not poster:
        return None
    candidate = poster if os.path.isabs(poster) else os.path.join(storage.EVENTS_IMG_DIR, os.path.basename(poster))
    return candidate if os.path.exists(candidate) else None


# متن یادداشت/عذرخواهی برای بازفرست عمدی (اصلاح پوستر یا تأخیر).
APOLOGY_NOTE_FA = (
    "با پوزش از شما: "
    "پیام پیشین این رویداد با پوستر نادرست "
    "یا بدون پوستر فرستاده شده بود؛ "
    "این نسخه با پوستر درست ارسال می‌شود. "
    "دوباره‌فرست دیگری در کار نخواهد بود."
)


def notice_note(default=None):
    """متن یادداشت بالای اطلاعیه: از RCHEP_NOTICE_NOTE، یا عذرخواهی استاندارد."""
    text = (os.environ.get("RCHEP_NOTICE_NOTE") or "").strip()
    if text:
        return text
    return default


def broadcast_notice(kind, details, poster_name=None, recipients=None, notice_key=None, force=False, note=None):
    """\u06cc\u06a9 \u0627\u0637\u0644\u0627\u0639\u06cc\u0647 \u0631\u0627 \u0628\u0631\u0627\u06cc \u0647\u0645\u0647\u0654 \u0645\u0634\u062a\u0631\u06a9\u0627\u0646 \u062a\u0623\u06cc\u06cc\u062f\u0634\u062f\u0647 \u0645\u06cc\u200c\u0641\u0631\u0633\u062a\u062f. \u0628\u0627\u0632\u06af\u0634\u062a: \u0634\u0645\u0627\u0631 \u06af\u06cc\u0631\u0646\u062f\u06af\u0627\u0646."""
    details = dict(details or {})
    for field in ("title", "speaker", "affiliation", "time", "month", "location"):
        if details.get(field):
            details[field] = clean_field(details[field])

    if not details.get("title"):
        print("Notice aborted: title is empty.")
        return 0
    if has_placeholder(details.get("title", ""), details.get("speaker", "")):
        print("Notice aborted: image reference or file name left in title/speaker.")
        return 0

    poster_path = resolve_poster_path(poster_name or details.get("poster"))
    inline_images = [(NOTICE_POSTER_CID, poster_path)] if poster_path else []
    if note is None:
        # بازفرست عمدی همیشه با یادداشت/عذرخواهی همراه است.
        note = notice_note(APOLOGY_NOTE_FA if force else None)
    html_content = build_notice_html(kind, details, inline_poster=bool(poster_path), note=note)

    if recipients is None:
        subscribers = load_json(storage.SUBSCRIBERS_FILE, {"list": []})
        recipients = [s["email"] for s in subscribers.get("list", []) if s.get("status") == "confirmed"]
    recipients = [r for r in recipients if r]

    # گاردریل «یک رونوشت برای هر شخص»: نشانی‌های هم‌هویت پیش از ارسال یکی می‌شوند.
    guard = _load_send_guard()
    if guard:
        unique, removed, groups = guard.collapse(recipients)
        shared = {identity: members for identity, members in groups.items() if len(members) > 1}
        if removed:
            print(f"Identity guardrail: {removed} duplicate address(es) collapsed.")
            for identity, members in shared.items():
                print(f"  same-person group: {', '.join(mask_email(m) for m in members)}")
        recipients = unique
    if not recipients:
        print("No confirmed subscribers to notify.")
        return 0

    speaker = details.get("speaker", "")
    if kind == "seminar":
        subject = f"[\u0633\u0645\u06cc\u0646\u0627\u0631 RCHEP] {details['title']}" + (f" \u2014 {speaker}" if speaker else "")
    else:
        subject = f"[\u0646\u0634\u0633\u062a RCHEP] {details['title']}" + (f" \u2014 {speaker}" if speaker else "")
    date_display = clean_field(details.get("date_display", "")) or " ".join(
        part for part in [clean_field(details.get("weekday", "")) or weekday_name(str(details.get("day", "")), details.get("month", "")),
                          str(details.get("day", "") or "").strip(), details.get("month", "")] if part
    )
    if date_display:
        subject += f" ({date_display})"
    subject = " ".join(clean_field(subject).split())

    dry_run = os.environ.get("RCHEP_DRY_RUN") == "1"
    print(f"Sending notice ({kind}) to {len(recipients)} confirmed subscriber(s)...")
    if poster_path:
        print(f"Inline poster: {os.path.basename(poster_path)} (cid:{NOTICE_POSTER_CID})")
    else:
        print("No poster found for this notice; sending without image.")
    print(f"Subject: {subject}")

    # نشانهٔ یکتای همین اطلاعیه؛ در دفتر ارسال با نشانی هر شخص سنجیده می‌شود
    # تا حتی اگر اطلاعیه دوباره صف شود، به یک شخص دوباره نرود.
    guard_kind = "notice"
    if not notice_key:
        notice_key = "_".join(
            str(details.get(part, "") or "") for part in ("year", "month", "day")
        ).strip("_")
        notice_key = (notice_key + "_" + clean_field(details.get("title", ""))[:40]).strip("_")

    sent = 0
    blocked = 0
    for recipient in recipients:
        if dry_run:
            sent += 1
            continue
        try:
            delivered = send_smtp_email(
                recipient, subject, html_content, inline_images=inline_images,
                kind=guard_kind, key=notice_key, force=force,
            )
            if delivered:
                print(f"Sent notice to: {mask_email(recipient)}")
                sent += 1
            else:
                blocked += 1
        except Exception as e:
            print(f"Failed to send to {mask_email(recipient)}: {e}")

    if blocked:
        print(f"Guardrail blocked {blocked} duplicate notice send(s) to the same address.")

    if dry_run:
        preview_path = os.path.join(storage.DATA_DIR, "notice_preview.html")
        with open(preview_path, "w", encoding="utf-8") as handle:
            handle.write(html_content)
        print(f"[dry-run] nothing sent; preview written to {preview_path}")
    return sent


def broadcast_seminar(seminar_details, poster_filename=None):
    """
    Broadcasts newly added seminar announcement to all confirmed subscribers.
    \u067e\u0648\u0633\u062a\u0631 \u062f\u0631 \u062e\u0648\u062f \u0627\u06cc\u0645\u06cc\u0644 (inline) \u062f\u0631\u062c \u0645\u06cc\u200c\u0634\u0648\u062f \u0648 \u062f\u0631 \u0645\u062a\u0646 \u0647\u06cc\u0686 \u0627\u0631\u062c\u0627\u0639 \u062e\u0627\u0645 \u062a\u0635\u0648\u06cc\u0631\u06cc \u0646\u0645\u06cc\u200c\u0622\u06cc\u062f.
    """
    if not MAIL_PASSWORD:
        print("Mail password missing; cannot broadcast.")
        return False

    day = seminar_details.get("day", "")
    month = seminar_details.get("month", "")
    year = seminar_details.get("year", "1405")
    title = seminar_details.get("title", "")
    date_key = f"{year}_{month}_{day}"
    # \u0646\u0634\u0627\u0646\u0647 \u06cc\u06a9\u062a\u0627\u06cc \u0647\u0631 \u0633\u0645\u06cc\u0646\u0627\u0631: \u062a\u0627\u0631\u06cc\u062e + \u0639\u0646\u0648\u0627\u0646\u060c \u062a\u0627 \u062f\u0648 \u0633\u0645\u06cc\u0646\u0627\u0631 \u0647\u0645\u200c\u0631\u0648\u0632 \u0647\u0645 \u0647\u0631 \u06a9\u062f\u0627\u0645 \u0627\u06cc\u0645\u06cc\u0644 \u062c\u062f\u0627 \u06af\u06cc\u0631\u0646\u062f
    slug = re.sub(r"[^\w\u0600-\u06FF]+", "-", title, flags=re.UNICODE).strip("-")[:40]
    seminar_id = f"{date_key}_{slug}" if slug else date_key

    sent_data = load_json(storage.SENT_SEMINARS_FILE, {"broadcasted": []})
    broadcasted = sent_data.get("broadcasted", [])
    # \u0627\u0645\u06a9\u0627\u0646 \u0641\u0631\u0633\u062a\u0627\u062f\u0646 \u062f\u0648\u0628\u0627\u0631\u0647\u0654 \u0627\u0637\u0644\u0627\u0639\u06cc\u0647\u0654 \u06cc\u06a9 \u062a\u0627\u0631\u06cc\u062e \u0627\u0632 \u0631\u0627\u0647 \u0645\u062a\u063a\u06cc\u0631 \u0645\u062d\u06cc\u0637\u06cc RCHEP_RESEND_DATES
    resend_dates = {d.strip() for d in os.environ.get("RCHEP_RESEND_DATES", "").split(",") if d.strip()}
    force_resend = date_key in resend_dates
    if force_resend:
        print(f"Resend requested for {date_key}; previous send marker will be ignored.")
        broadcasted = [k for k in broadcasted if k != date_key and not str(k).startswith(date_key + "_")]
        sent_data["broadcasted"] = broadcasted
    # \u0646\u06af\u0647\u0628\u0627\u0646 \u0645\u0647\u0627\u062c\u0631\u062a: \u0646\u0634\u0627\u0646\u0647\u200c\u0647\u0627\u06cc \u0642\u062f\u06cc\u0645\u06cc \u06a9\u0647 \u0639\u0646\u0648\u0627\u0646\u0634\u0627\u0646 \u0646\u0627\u062e\u0648\u0627\u0646\u0627 (\u0646\u0627\u0645 \u067e\u06cc\u0648\u0633\u062a) \u062b\u0628\u062a \u0634\u062f\u0647 \u0628\u0648\u062f\u060c
    # \u06a9\u0644 \u0622\u0646 \u062a\u0627\u0631\u06cc\u062e \u0631\u0627 \u0627\u0631\u0633\u0627\u0644\u200c\u0634\u062f\u0647 \u062a\u0644\u0642\u06cc \u0645\u06cc\u200c\u06a9\u0646\u0646\u062f \u062a\u0627 \u0627\u0635\u0644\u0627\u062d \u0639\u0646\u0648\u0627\u0646 \u0628\u0627\u0639\u062b \u0627\u06cc\u0645\u06cc\u0644 \u062a\u06a9\u0631\u0627\u0631\u06cc \u0646\u0634\u0648\u062f.
    legacy_covered_dates = set()
    for key in broadcasted:
        match = re.match(r"^(\d{4}_[^_]+_\d{1,2})_(.+)$", key or "")
        if match and re.match(r"^(?:image|attachment|cid)[-_]", match.group(2)):
            legacy_covered_dates.add(match.group(1))
    if force_resend:
        legacy_covered_dates.discard(date_key)
    if not force_resend and (seminar_id and (seminar_id in broadcasted or date_key in broadcasted or date_key in legacy_covered_dates)):
        print(f"Seminar {seminar_id} already broadcasted. Skipping.")
        return False

    subscribers = load_json(storage.SUBSCRIBERS_FILE, {"list": []})
    confirmed_emails = [s["email"] for s in subscribers.get("list", []) if s.get("status") == "confirmed"]
    if not confirmed_emails:
        print("No confirmed subscribers to notify.")
        return False

    sent = broadcast_notice("seminar", seminar_details, poster_name=poster_filename,
                            recipients=confirmed_emails, notice_key=seminar_id, force=force_resend,
                            note=APOLOGY_NOTE_FA if force_resend else None)
    if not sent:
        return False

    if os.environ.get("RCHEP_DRY_RUN") == "1":
        return True
    if seminar_id:
        sent_data.setdefault("broadcasted", []).append(seminar_id)
        save_json(storage.SENT_SEMINARS_FILE, sent_data)

    return True


def send_queued_notices():
    """\u0627\u0637\u0644\u0627\u0639\u06cc\u0647\u200c\u0647\u0627\u06cc \u0622\u0645\u0627\u062f\u0647\u0654 \u0628\u06cc\u0631\u0648\u0646 \u0627\u0632 \u0645\u0633\u06cc\u0631 \u0633\u0645\u06cc\u0646\u0627\u0631 (\u0645\u0627\u0646\u0646\u062f \u0646\u0634\u0633\u062a \u0647\u0648\u0634\u200c\u0648\u0627\u0631\u0647) \u0631\u0627 \u0627\u0632 data/notice_queue.json \u0645\u06cc\u200c\u0641\u0631\u0633\u062a\u062f."""
    queue = load_json(storage.NOTICE_QUEUE_FILE, {"notices": []})
    notices = queue.get("notices", [])
    if not notices:
        print("Notice queue is empty.")
        return False

    sent_any = False
    dry_run = os.environ.get("RCHEP_DRY_RUN") == "1"
    resend_dates = {d.strip() for d in os.environ.get("RCHEP_RESEND_DATES", "").split(",") if d.strip()}
    for notice in notices:
        queued_details = notice.get("details", {}) or {}
        queued_date = "_".join(
            str(queued_details.get(part, "") or "").strip() for part in ("year", "month", "day")
        ).strip("_")
        notice_label = notice.get("key") or ""
        force_this = bool(resend_dates) and (
            (queued_date and queued_date in resend_dates)
            or any(d in notice_label for d in resend_dates)
        )
        if notice.get("sent_at") and not force_this:
            print(f"Notice already sent at {notice['sent_at']}; skipping: {notice_label}")
            continue
        if force_this and notice.get("sent_at"):
            print(f"Resend requested for {notice_label}; previous send marker is ignored.")
        details = notice.get("details", {})
        if os.environ.get("RCHEP_REQUIRE_FUTURE") == "1":
            from email_fetcher import notice_is_future
            if not notice_is_future(details):
                print("Skipped elapsed or undated queued notice.")
                continue
        kinds = notice.get("kind") or "meeting"
        label = notice.get("key") or details.get("title", "")
        print(f"Queued notice: {label}")
        if dry_run:
            count = broadcast_notice(kinds, details, poster_name=notice.get("poster"),
                                     notice_key=notice.get("key") or label,
                                     force=force_this, note=APOLOGY_NOTE_FA if force_this else None)
            if count:
                print(f"[dry-run] notice stays queued, not marked as sent: {label}")
            continue
        # ادعا پیش از ارسال: نشانهٔ «فرستاده‌شده» پیش از تماس با SMTP ثبت می‌شود تا
        # اجرای ناتمام یا همزمان نتواند همان اطلاعیه را دوباره بفرستد.
        notice["sent_at"] = datetime.now(timezone.utc).isoformat()
        save_json(storage.NOTICE_QUEUE_FILE, queue)
        count = broadcast_notice(kinds, details, poster_name=notice.get("poster"),
                                 notice_key=notice.get("key") or label,
                                 force=force_this, note=APOLOGY_NOTE_FA if force_this else None)
        if count:
            notice["recipients"] = count
            sent_any = True
        else:
            notice["sent_at"] = None  # چیزی بیرون نرفت: ادعا آزاد می‌شود
            print(f"Notice not sent (no recipients or unreadable fields): {label}")
    if sent_any:
        save_json(storage.NOTICE_QUEUE_FILE, queue)
    return sent_any
