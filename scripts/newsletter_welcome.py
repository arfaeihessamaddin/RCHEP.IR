"""Send welcome messages with the existing once-per-recipient policies."""

import os

import newsletter_state as storage
from mail_delivery import mask_email, send_smtp_email
from newsletter_state import load_json, save_json
from newsletter_templates import build_welcome_email

# ─────────────── ایمیل خوشآمد: سیاست «یکبار برای همیشه» ───────────────
# نشانیهایی که هرگز نباید ایمیل خوشآمد/تأیید عضویت بگیرند (مثلاً کسی که
# پیشتر چند بار گرفته است). این چتر محافظ بر همهٔ مسیرها حاکم است: هم مسیر
# تأیید عضویت (CONFIRM_…) و هم اجرای یکبارهٔ خوشآمد (welcome-once).
WELCOME_NEVER = {
    "niloofarvardian@gmail.com",
}

# مقصد اجرای یکبارهٔ خوشآمد. با متغیر محیطی RCHEP_WELCOME_TO (چند نشانی با
# کاما) قابل تغییر است. پیشفرض: نشانی ادغامشدهٔ مدیر مرکز.
WELCOME_ONCE_DEFAULT = "arfaeihessamaddin@gmail.com"


def send_welcome_email(entry, subscribers):
    """ایمیل خوشآمد را برای یک عضو میفرستد؛ هر عضو حداکثر یکبار.

    ادعا پیش از ارسال ثبت و ذخیره میشود تا اجرای همزمان یا ناتمام نتواند
    همان ایمیل را دوباره بفرستد؛ در شکست ارسال، ادعا آزاد میشود.
    """
    address = (entry.get("email") or "").strip()
    if not address:
        return False
    if address.lower() in WELCOME_NEVER:
        entry["welcome_sent"] = True
        print(f"Welcome email blocked by policy; never sending to {mask_email(address)}")
        return False
    if entry.get("welcome_sent"):
        print(f"Welcome email already sent earlier; not repeating for {mask_email(address)}")
        return False
    entry["welcome_sent"] = True
    save_json(storage.SUBSCRIBERS_FILE, subscribers)
    subject, html = build_welcome_email()
    try:
        if send_smtp_email(address, subject, html, kind="welcome", key="welcome"):
            print(f"Welcome email sent once to {mask_email(address)}")
            return True
        print(f"Welcome email already sent (guardrail); not repeating for {mask_email(address)}")
        return False
    except Exception as e:
        entry["welcome_sent"] = False
        print(f"Error sending welcome email: {e}")
        return False


def send_one_time_welcome():
    """اجرای یکبارهٔ ایمیل خوشآمد (CLI: welcome-once).

    تنها به نشانیهای مقصد (RCHEP_WELCOME_TO یا WELCOME_ONCE_DEFAULT) فرستاده
    میشود — هرگز به همهٔ اعضا — و نشانهٔ «فرستاده شد» ثبت میگردد تا تکرار نشود.
    """
    raw = os.environ.get("RCHEP_WELCOME_TO", "").strip() or WELCOME_ONCE_DEFAULT
    targets = [t.strip().lower() for t in raw.split(",") if t.strip()]
    subscribers = load_json(storage.SUBSCRIBERS_FILE, {"list": []})
    index = {s.get("email", "").lower(): s for s in subscribers.get("list", [])}
    sent = 0
    for address in targets:
        if address in WELCOME_NEVER:
            print(f"Welcome email blocked by policy; never sending to {mask_email(address)}")
            continue
        entry = index.get(address)
        if entry is None:
            print(f"Welcome email target not in subscribers list: {mask_email(address)}")
            continue
        if entry.get("status") != "confirmed":
            print(f"Welcome email target is not confirmed; skipping {mask_email(address)}")
            continue
        if send_welcome_email(entry, subscribers):
            sent += 1
    save_json(storage.SUBSCRIBERS_FILE, subscribers)
    print(f"One-time welcome run finished: {sent} sent of {len(targets)} target(s)")
    return sent
