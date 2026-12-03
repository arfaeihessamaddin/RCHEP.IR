"""Save and classify the poster attachments from a seminar announcement."""

import hashlib
import os
import re

from mail_text import decode_mime, normalize_text
from poster_media import is_brand_asset, is_poster_like, pdf_first_page_image, to_jpeg
from seminar_sources import MONTH_COMMENTS, ROOT

EVENTS_IMG_DIR = ROOT / "assets/images/events"
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
PDF_EXTENSIONS = (".pdf",)


def safe_filename(value):
    value = re.sub(r"[^\w.-]+", "-", value, flags=re.UNICODE).strip("-.")
    return value[:100] or "poster"


def save_posters(message, day, month):
    EVENTS_IMG_DIR.mkdir(parents=True, exist_ok=True)
    saved = {}
    for part in message.walk():
        filename = decode_mime(part.get_filename())
        if not filename or not filename.lower().endswith(IMAGE_EXTENSIONS + PDF_EXTENSIONS):
            continue
        payload = part.get_payload(decode=True)
        if not payload:
            continue
        extension = os.path.splitext(filename)[1].lower()
        if extension in PDF_EXTENSIONS:
            rendered = pdf_first_page_image(payload)
            if not rendered:
                print(f"Review required: PDF poster could not be rendered: {filename}")
                continue
            print(f"PDF poster rendered to image: {filename} ({len(rendered)} bytes)")
            payload = rendered
            extension = ".jpg"
        if extension in IMAGE_EXTENSIONS and extension not in (".jpg", ".jpeg"):
            # تضمین JPEG: پوسترهای PNG/WebP همیشه به JPEG تبدیل می‌شوند.
            converted = to_jpeg(payload)
            if converted:
                payload = converted
                extension = ".jpg"
                print(f"Poster converted to JPEG: {filename} ({len(payload)} bytes)")
            else:
                print(f"Review required: {filename} could not be converted to JPEG "
                      f"on this machine; saved in its original format.")
        if not is_poster_like(filename, payload):
            reason = "center/university logo" if is_brand_asset(payload) else "logo/banner-like"
            print(f"Skipped non-poster attachment ({reason}): {filename}")
            continue

        lower_name = normalize_text(filename).lower()
        if re.search(r"(^|[^a-z])fa([^a-z]|$)|فارسی|persian", lower_name):
            language = "fa"
        elif re.search(r"(^|[^a-z])en([^a-z]|$)|english|انگلیسی", lower_name):
            language = "en"
        else:
            # Do not guess a language when the attachment name gives no clue.
            language = "unclassified"

        if extension not in IMAGE_EXTENSIONS:   # پوستر PDF بالاتر به .jpg تبدیل شده است
            continue
        month_slug = MONTH_COMMENTS[month].lower() if month in MONTH_COMMENTS else safe_filename(month)
        stem = f"{day}-{month_slug}-{language}"
        target_name = f"{stem}{extension}"
        target_path = os.path.join(EVENTS_IMG_DIR, target_name)
        # هرگز پوستر تازهای پوستر پیشین همان روز را خاموشکرده بازنویسی نکند؛
        # اگر محتوای نشسته تفاوت داشت، شناسهٔ درونداد به نام پرونده افزوده میشود.
        if os.path.exists(target_path):
            try:
                with open(target_path, "rb") as existing_file:
                    if existing_file.read() == payload:
                        saved[language] = target_name
                        print(f"Poster unchanged: {target_name}")
                        continue
            except OSError:
                pass
            digest = hashlib.sha1(payload).hexdigest()[:6]
            target_name = f"{stem}-{digest}{extension}"
            target_path = os.path.join(EVENTS_IMG_DIR, target_name)
        with open(target_path, "wb") as output:
            output.write(payload)
        saved[language] = target_name
        print(f"Poster saved: {target_name} ({len(payload)} bytes)")
    return saved
