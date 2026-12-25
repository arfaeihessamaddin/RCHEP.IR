#!/usr/bin/env python3
"""Fetch approved RCHEP seminar announcements and update their event cards."""

import email
import email.utils
import imaplib
import os

from build_site import build
from mail_text import decode_mime, normalize_text
from seminar_posters import save_posters
from seminar_text import extract_body, is_own_notice, parse_seminar_text, plausible_title
from seminar_updates import update_seminar_in_site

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


def fetch_and_update():
    sharif_host = os.environ.get("SHARIF_MAIL_HOST", "physics.sharif.ir")
    sharif_user = os.environ.get("SHARIF_MAIL_USER")
    sharif_pass = os.environ.get("SHARIF_MAIL_PASSWORD")
    gmail_user = os.environ.get("GMAIL_USER")
    gmail_pass = os.environ.get("GMAIL_APP_PASSWORD")

    accounts = []
    if sharif_user and sharif_pass:
        accounts.append(("Sharif", sharif_host, 993, sharif_user, sharif_pass))
    if gmail_user and gmail_pass:
        accounts.append(("Gmail", "imap.gmail.com", 993, gmail_user, gmail_pass))

    if not accounts:
        print("Missing mail credentials (neither Sharif nor Gmail found).")
        return False

    updated = False
    for label, host, port, user, password in accounts:
        mail = None
        try:
            print(f"Checking {label} inbox for seminar announcements...")
            mail = imaplib.IMAP4_SSL(host, port)
            mail.login(user, password)
            mail.select("inbox")

            status, search_data = mail.search(None, "ALL")
            if status != "OK":
                print(f"{label} search failed.")
                continue

            message_ids = search_data[0].split()[-25:]
            print(f"{label} recent messages examined: {len(message_ids)}")

            for message_id in message_ids:
                status, data = mail.fetch(message_id, "(RFC822)")
                if status != "OK" or not data or not isinstance(data[0], tuple):
                    continue

                message = email.message_from_bytes(data[0][1])
                sender = decode_mime(message.get("From", "")).lower()

                # Accept from approved senders or official rchep email
                is_approved = any(s in sender for s in APPROVED_SENDERS) or "rchep@physics.sharif.ir" in sender
                if not is_approved:
                    continue

                subject = decode_mime(message.get("Subject"))
                # AI series has a separate calendar; do not route by date into a HEP card
                # (two series can meet on the same day, and their poster names can collide).
                if "ai seminar series" in normalize_text(subject).casefold() or "سمینارهای هوش مصنوعی" in normalize_text(subject):
                    print("Review required: AI seminar series uses a separate calendar; no HEP card or poster changed.")
                    continue

                if not any(term in normalize_text(subject) for term in ("سمینار", "هوشواره", "seminar")):
                    continue

                # اطلاعیه‌های خودِ مرکز نباید دوباره به‌عنوان سمینار خوانده شوند
                # (وگرنه کارت رویداد و فهرست مخاطبین آلوده می‌شود).
                if is_own_notice(subject):
                    print("Own seminar notice detected; skipping.")
                    continue

                body = extract_body(message)
                parsed = parse_seminar_text(body, subject)
                if not parsed:
                    continue

                posters = save_posters(message, parsed["day"], parsed["month"])

                # ۱) فهرست مخاطبین برگزارکنندگان سمینار (استادان وردیان و سیری) را
                #    بدون تکرار و با وضعیت «تأییدشده» به فهرست مشترکان تارنما می‌افزاید.
                try:
                    import newsletter_manager
                    contacts = extract_contact_addresses(message)
                    if contacts:
                        added, promoted = newsletter_manager.add_confirmed_contacts(
                            contacts, source=f"seminar-list:{sender}"
                        )
                        print(
                            f"Contact list of {sender}: {len(contacts)} address(es) seen, "
                            f"{len(added)} added as confirmed, {len(promoted)} promoted to confirmed."
                        )
                except Exception as ex:
                    print(f"Contact list import skipped: {ex}")

                # پیش از به‌روزرسانی تارنما و ارسال اطلاعیه، از خوانا بودن عنوان مطمئن می‌شویم
                # تا کارت رویداد با نام پرونده یا سطر پیوست خراب نشود.
                if not plausible_title(parsed.get("title", "")):
                    print("Seminar title could not be recognized; site and recipients left untouched.")
                    continue

                print(
                    "Recognized seminar:"
                    f" title={parsed.get('title', '')!r}"
                    f" speaker={parsed.get('speaker', '')!r}"
                    f" date={parsed.get('day', '')} {parsed.get('month', '')}"
                )

                # ۲) تارنما را به‌روزرسانی می‌کند
                if update_seminar_in_site(parsed, posters):
                    updated = True

                # ۳) اطلاعیه هر سمینار را در یک ایمیل جداگانه به همه مخاطبین می‌فرستد
                #    (نشانه یکتا در data/sent_seminars.json از ارسال تکراری جلوگیری می‌کند)
                try:
                    import newsletter_manager
                    chosen_poster = (
                        (posters or {}).get("fa")
                        or (posters or {}).get("en")
                        or (posters or {}).get("unclassified")
                    )
                    newsletter_manager.broadcast_seminar(parsed, chosen_poster)
                except Exception as ex:
                    print(f"Newsletter broadcast notice skipped: {ex}")
        except Exception as e:
            print(f"Error checking {label} mail: {e}")
        finally:
            if mail is not None:
                try:
                    mail.close()
                except Exception:
                    pass
                try:
                    mail.logout()
                except Exception:
                    pass

    return updated


if __name__ == "__main__":
    changed = fetch_and_update()
    build()
    print("Email synchronization finished. Changes made:", changed)
