"""Process subscription mailbox messages and maintain confirmed contacts."""

import email
import imaplib
import re
import uuid
from datetime import datetime, timezone

import newsletter_state as storage
from mail_delivery import MAIL_HOST, MAIL_PASSWORD, MAIL_USER, mask_email, send_smtp_email
from mail_text import decode_mime
from newsletter_state import load_json, save_json
from newsletter_templates import build_verification_email
from newsletter_welcome import send_welcome_email

# نشانی‌هایی که هرگز نباید به فهرست مشترکان افزوده شوند
INTERNAL_ADDRESSES = {
    MAIL_USER.lower(),
    "rchep@physics.sharif.ir",
    "rchep@physics.sharif.edu",
    "rchep@sharif.edu",
    "rchep.ir@gmail.com",
}

def send_verification_email(name, to_email, token):
    subject, html = build_verification_email(name, token)
    send_smtp_email(to_email, subject, html, kind="verify", key="verify")


def message_ledger_key(msg):
    """\u0634\u0646\u0627\u0633\u0647\u0654 \u06cc\u06a9\u062a\u0627\u06cc \u067e\u06cc\u0627\u0645 \u0628\u0631\u0627\u06cc \u062f\u0641\u062a\u0631 \u067e\u06cc\u0627\u0645\u200c\u0647\u0627\u06cc \u067e\u0631\u062f\u0627\u0632\u0634\u200c\u0634\u062f\u0647."""
    message_id = (msg.get("Message-ID") or "").strip()
    if message_id:
        return message_id
    return "|".join([
        decode_mime(msg.get("From", "")).strip().lower(),
        decode_mime(msg.get("Subject", "")).strip(),
        (msg.get("Date") or "").strip(),
    ])


def load_processed_emails():
    state = load_json(storage.PROCESSED_EMAILS_FILE, {"processed": []})
    state.setdefault("processed", [])
    return state, list(state["processed"])


def mark_email_processed(state, key):
    if not key:
        return
    processed = state.setdefault("processed", [])
    if key in processed:
        return
    processed.append(key)
    state["processed"] = processed[-500:]
    save_json(storage.PROCESSED_EMAILS_FILE, state)


def process_mailbox():
    """
    Checks incoming emails in rchep@physics.sharif.ir for subscription requests or confirmations.
    """
    if not MAIL_PASSWORD:
        raise RuntimeError("Official mailbox password is not configured.")

    subscribers = load_json(storage.SUBSCRIBERS_FILE, {"list": []})
    # \u0645\u0647\u0627\u062c\u0631\u062a \u06cc\u06a9\u200c\u0628\u0627\u0631\u0647: \u0647\u0631 \u0639\u0636\u0648 \u062a\u0623\u06cc\u06cc\u062f\u0634\u062f\u0647\u0654 \u06a9\u0646\u0648\u0646\u06cc \u0627\u06cc\u0645\u06cc\u0644 \u062e\u0648\u0634\u200c\u0622\u0645\u062f\u0634 \u0631\u0627 \u06af\u0631\u0641\u062a\u0647 \u0627\u0633\u062a.
    migrated = False
    for entry in subscribers.get("list", []):
        if entry.get("status") == "confirmed" and "welcome_sent" not in entry:
            entry["welcome_sent"] = True
            migrated = True
    if migrated:
        save_json(storage.SUBSCRIBERS_FILE, subscribers)
        print("Marked existing confirmed subscribers: welcome email never repeats.")
    email_map = {s["email"].lower(): s for s in subscribers["list"]}
    processed_state, processed_keys = load_processed_emails()
    processed_set = set(processed_keys)

    with imaplib.IMAP4_SSL(MAIL_HOST, 993, timeout=15) as mail:
        mail.login(MAIL_USER, MAIL_PASSWORD)
        status, _ = mail.select("INBOX")
        if status != "OK":
            raise RuntimeError("Official mailbox select failed")

        # Check both UNSEEN and recent messages to avoid missing messages already marked read
        status, data = mail.search(None, "UNSEEN")
        if status != "OK":
            raise RuntimeError("Official mailbox unread search failed")
        unread_ids = data[0].split() if (status == "OK" and data[0]) else []

        # Also grab the latest 20 messages in case an email client or webmail marked it read
        status_all, data_all = mail.search(None, "ALL")
        if status_all != "OK":
            raise RuntimeError("Official mailbox recent search failed")
        all_ids = data_all[0].split()[-25:] if (status_all == "OK" and data_all[0]) else []

        # Combine preserving order and uniqueness
        combined_ids = []
        for mid in unread_ids + all_ids:
            if mid not in combined_ids:
                combined_ids.append(mid)

        if not combined_ids:
            print("No messages found to process.")
            return

        print(f"Examining {len(combined_ids)} messages for subscription actions...")

        for mid in combined_ids:
            status, res = mail.fetch(mid, "(RFC822)")
            if status != "OK" or not res:
                continue

            if not isinstance(res[0], tuple) or len(res[0]) < 2 or not isinstance(res[0][1], bytes):
                continue

            raw_msg = res[0][1]
            msg = email.message_from_bytes(raw_msg)
            from_hdr = decode_mime(msg.get("From", ""))
            subject = decode_mime(msg.get("Subject", "")).strip()

            from_addr_match = re.search(r"[\w\.-]+@[\w\.-]+", from_hdr)
            if not from_addr_match:
                continue
            sender_email = from_addr_match.group(0).lower()

            ledger_key = message_ledger_key(msg)
            if ledger_key in processed_set:
                print(f"Message already processed earlier; skipping ({mask_email(sender_email)}).")
                continue

            # Case 1: Confirmation
            confirm_match = re.search(r"CONFIRM_([0-9a-fA-F-]+)", subject)
            if not confirm_match:
                # also check in body
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        payload = part.get_payload(decode=True)
                        if isinstance(payload, bytes):
                            body_text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
                            confirm_match = re.search(r"CONFIRM_([0-9a-fA-F-]+)", body_text)
                            if confirm_match:
                                break

            if confirm_match:
                token = confirm_match.group(1).lower()
                for s in subscribers["list"]:
                    if s.get("token", "").lower() == token:
                        s["status"] = "confirmed"
                        s["confirmed_at"] = datetime.now(timezone.utc).isoformat()
                        print(f"Confirmed subscription: {mask_email(s['email'])}")
                        # \u0627\u06cc\u0645\u06cc\u0644 \u062e\u0648\u0634\u200c\u0622\u0645\u062f \u0641\u0642\u0637 \u06cc\u06a9\u200c\u0628\u0627\u0631 \u0628\u0631\u0627\u06cc \u0647\u0631 \u0639\u0636\u0648 \u0641\u0631\u0633\u062a\u0627\u062f\u0647 \u0645\u06cc\u200c\u0634\u0648\u062f (\u062c\u0644\u0648\u06af\u06cc\u0631\u06cc \u0627\u0632 \u0627\u06cc\u0645\u06cc\u0644 \u062a\u06a9\u0631\u0627\u0631\u06cc).
                        # ایمیل خوشآمد فقط یکبار برای هر عضو فرستاده میشود
                        # (سیاست یکباره + چتر محافظ نشانیهای ممنوع).
                        send_welcome_email(s, subscribers)
                        break
                save_json(storage.SUBSCRIBERS_FILE, subscribers)
                mark_email_processed(processed_state, ledger_key)
                continue

            # Case 1.5: Unsubscribe request
            is_unsub = any(k in subject.lower() for k in ["unsubscribe", "لغو عضویت", "لغو اشتراک", "انصراف", "unsub"])
            if not is_unsub:
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        payload = part.get_payload(decode=True)
                        if isinstance(payload, bytes):
                            body_text = payload.decode(part.get_content_charset() or "utf-8", errors="replace").lower()
                            if any(k in body_text for k in ["unsubscribe", "لغو عضویت", "لغو اشتراک"]):
                                is_unsub = True
                                break

            if is_unsub:
                unsub_found = False
                for s in subscribers["list"]:
                    if s.get("email", "").lower() == sender_email:
                        s["status"] = "unsubscribed"
                        s["unsubscribed_at"] = datetime.now(timezone.utc).isoformat()
                        unsub_found = True
                        print(f"Unsubscribed: {mask_email(sender_email)}")
                        break
                mark_email_processed(processed_state, ledger_key)
                if unsub_found:
                    save_json(storage.SUBSCRIBERS_FILE, subscribers)
                    unsub_subject = "لغو دریافت آگهی سمینارهای RCHEP"
                    unsub_html = f"""
                    <div dir="rtl" style="font-family: -apple-system, BlinkMacSystemFont, Tahoma, sans-serif; line-height: 1.8; color: #1e293b; max-width: 600px; margin: auto; padding: 25px; border: 1px solid #e2e8f0; border-radius: 12px; background: #ffffff;">
                      <h3 style="color: #0369a1;">مرکز پژوهشی فیزیک انرژی بالا (دانشگاه صنعتی شریف)</h3>
                      <p>درخواست شما انجام شد و دریافت آگهی سمینارها برای نشانی <b>{sender_email}</b> لغو گردید. دیگر پیامی برای شما ارسال نخواهد شد.</p>
                      <p style="font-size: 0.85rem; color: #64748b;">در صورت تمایل، هر زمان می‌توانید مجدداً از طریق تارنمای rchep.ir عضویت خود را فعال نمایید.</p>
                    </div>
                    """
                    try:
                        send_smtp_email(sender_email, unsub_subject, unsub_html,
                                        kind="unsub-ack", key="unsub-ack")
                    except Exception as e:
                        print(f"Error sending unsub email to {mask_email(sender_email)}: {e}")
                else:
                    print(f"Unsubscribe requested for {mask_email(sender_email)}, but address not found in subscribers.")
                continue

            # Case 2: New subscription request via email (subject contains subscribe or عضویت, or body contains it)
            is_sub_req = any(k in subject.lower() for k in ["subscribe", "عضویت", "ثبت نام", "اشتراک"])
            if not is_sub_req:
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        payload = part.get_payload(decode=True)
                        if isinstance(payload, bytes):
                            body_text = payload.decode(part.get_content_charset() or "utf-8", errors="replace").lower()
                            if any(k in body_text for k in ["subscribe", "عضویت", "ثبت نام", "اشتراک"]):
                                is_sub_req = True
                                break

            if is_sub_req:
                if sender_email in email_map:
                    if email_map[sender_email].get("status") == "confirmed":
                        print(f"Already confirmed: {mask_email(sender_email)}")
                        continue
                    if email_map[sender_email].get("status") == "pending":
                        print(f"Already pending verification: {mask_email(sender_email)}")
                        continue
                token = str(uuid.uuid4())
                entry = {
                    "email": sender_email,
                    "name": from_hdr.split("<")[0].replace('"', '').strip() if "<" in from_hdr else "",
                    "token": token,
                    "status": "pending",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "confirmed_at": None
                }
                subscribers["list"] = [s for s in subscribers["list"] if s["email"].lower() != sender_email]
                subscribers["list"].append(entry)
                email_map[sender_email] = entry
                save_json(storage.SUBSCRIBERS_FILE, subscribers)
                mark_email_processed(processed_state, ledger_key)
                print(f"Registered pending subscription for: {mask_email(sender_email)}")
                try:
                    send_verification_email(entry["name"], sender_email, token)
                except Exception as e:
                    print(f"Failed to send verification to {mask_email(sender_email)}: {e}")

        mail.logout()

def add_confirmed_contacts(addresses, source="seminar-contact-list"):
    """
    فهرست مخاطبین ارسالی از سوی برگزارکنندگان سمینار (استادان وردیان و سیری) را
    بدون تکرار و با وضعیت «تأییدشده» به فهرست مشترکان تارنما می‌افزاید.
    بازگشت: (افزوده‌شده‌ها، ارتقایافته‌ها)
    """
    subscribers = load_json(storage.SUBSCRIBERS_FILE, {"list": []})
    entries = subscribers.setdefault("list", [])
    index = {}
    for item in entries:
        addr = (item.get("email") or "").strip().lower()
        if addr:
            index[addr] = item

    added, promoted = [], []
    for raw in addresses:
        addr = (raw or "").strip().lower().strip(".,;<>")
        if "@" not in addr or addr in INTERNAL_ADDRESSES:
            continue
        existing = index.get(addr)
        if existing is not None:
            # عضویت لغوشده هرگز بازگردانده نمی‌شود (احترام به انتخاب کاربر)
            if existing.get("status") == "pending":
                existing["status"] = "confirmed"
                existing["confirmed_at"] = datetime.now(timezone.utc).isoformat()
                promoted.append(addr)
            continue
        now = datetime.now(timezone.utc).isoformat()
        entry = {
            "email": addr,
            "name": "",
            "token": str(uuid.uuid4()),
            "status": "confirmed",
            "created_at": now,
            "confirmed_at": now,
            "source": source,
        }
        entries.append(entry)
        index[addr] = entry
        added.append(addr)

    if added or promoted:
        save_json(storage.SUBSCRIBERS_FILE, subscribers)

    return added, promoted
