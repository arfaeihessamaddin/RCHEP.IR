"""Build and send messages using the existing delivery guard."""

import os
import smtplib
import sys
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

MAIL_HOST = os.environ.get("SHARIF_MAIL_HOST") or "physics.sharif.edu"
MAIL_PORT = int(os.environ.get("SHARIF_MAIL_PORT") or "587")
MAIL_USER = os.environ.get("SHARIF_MAIL_USER") or "rchep@physics.sharif.edu"
MAIL_PASSWORD = os.environ.get("SHARIF_MAIL_PASSWORD", "")


def build_email_message(to_email, subject, html_content, text_content=None, inline_images=None):
    """\u067e\u06cc\u0627\u0645 \u0631\u0627 \u0645\u06cc\u200c\u0633\u0627\u0632\u062f \u062c\u062f\u0627 \u0627\u0632 \u0627\u0631\u0633\u0627\u0644\u060c \u062a\u0627 \u0628\u062a\u0648\u0627\u0646 \u0628\u062f\u0648\u0646 SMTP \u0622\u0632\u0645\u0648\u062f."""
    inline_images = inline_images or []
    root = MIMEMultipart("related") if inline_images else MIMEMultipart("alternative")
    body = MIMEMultipart("alternative") if inline_images else root
    if text_content:
        body.attach(MIMEText(text_content, "plain", "utf-8"))
    body.attach(MIMEText(html_content, "html", "utf-8"))
    if body is not root:
        root.attach(body)

    subtype_map = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "gif": "gif", "webp": "webp"}
    for cid, path in inline_images:
        try:
            with open(path, "rb") as handle:
                payload = handle.read()
        except OSError as exc:
            print(f"Inline image skipped ({path}): {exc}")
            continue
        extension = os.path.splitext(path)[1].lower().lstrip(".")
        image = MIMEImage(payload, _subtype=subtype_map.get(extension, "jpeg"))
        image.add_header("Content-ID", f"<{cid}>")
        image.add_header("Content-Disposition", "inline", filename=os.path.basename(path))
        root.attach(image)

    root["Subject"] = subject
    root["From"] = f"RCHEP Center <{MAIL_USER}>"
    root["To"] = to_email
    return root


def _load_send_guard():
    """
    گاردریل‌های ارسال را بار می‌کند. اگر ماژول در دسترس نباشد، با هشدار بلند
    ادامه می‌دهد مگر RCHEP_GUARD_STRICT=1 که در آن صورت ارسال متوقف می‌شود.
    """
    scripts_dir = os.path.dirname(os.path.abspath(__file__))
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    try:
        import send_guard  # noqa: E402  (کنار همین فایل زندگی می‌کند)
        return send_guard
    except Exception as exc:  # pragma: no cover - فقط در نبود ماژول
        message = f"WARNING: send guardrails unavailable ({exc}); proceeding without them."
        if os.environ.get("RCHEP_GUARD_STRICT") == "1":
            raise RuntimeError(message)
        print(message)
        return None


def send_smtp_email(to_email, subject, html_content, text_content=None, inline_images=None,
                    kind="generic", key=None, force=False):
    """
    یک ایمیل می‌فرستد، اما پیش از تماس با SMTP یک «ادعا» در دفتر ارسال ثبت
    می‌کند (گاردریل ادعا-پیش-از-ارسال). اگر همین پیام (نشانی + گونهٔ پیام +
    نشانهٔ رویداد) در بازهٔ خنک‌شدن پیش‌تر رفته باشد، ارسال رد و False
    برگردانده می‌شود. در صورت شکست SMTP ادعا آزاد می‌شود تا تلاش دوباره ممکن باشد.
    """
    if os.environ.get("RCHEP_DRY_RUN") == "1":
        print("[dry-run] SMTP transmission blocked.")
        return False
    if not MAIL_PASSWORD:
        raise RuntimeError("SHARIF_MAIL_PASSWORD is not set.")

    guard = _load_send_guard()
    dry_run = os.environ.get("RCHEP_DRY_RUN") == "1"
    if guard and not dry_run and not guard.reserve(to_email, kind, key, force=force):
        print(f"Guardrail blocked duplicate: {kind} → {mask_email(to_email)}")
        return False

    try:
        msg = build_email_message(to_email, subject, html_content, text_content, inline_images)

        with smtplib.SMTP(MAIL_HOST, MAIL_PORT, timeout=15) as server:
            server.starttls()
            server.login(MAIL_USER, MAIL_PASSWORD)
            server.send_message(msg)
    except Exception as exc:
        if guard and not dry_run:
            guard.release(to_email, kind, key, reason=str(exc))
        raise
    return True


def mask_email(address):
    """نشانی ایمیل را برای لاگ‌های عمومی گیت‌هاب پوشیده می‌کند (مخزن مرکز عمومی است)."""
    address = (address or "").strip()
    if "@" not in address:
        return "***"
    local, _, domain = address.partition("@")
    return f"{(local[:1] if len(local) > 1 else '')}***@{domain}"
