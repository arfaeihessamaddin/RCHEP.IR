#!/usr/bin/env python3
"""Fetch approved RCHEP seminar announcements and update their event cards."""

import glob
import os
import re
import html
import email
import email.utils
import imaplib
import hashlib
import shutil
import subprocess
import tempfile
from email.header import decode_header
from datetime import datetime, timezone

from event_cards import div_end
from poster_assets import preview_path

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVENTS_PATH = os.path.join(REPO_ROOT, "events.html")
EVENTS_IMG_DIR = os.path.join(REPO_ROOT, "assets", "images", "events")
os.makedirs(EVENTS_IMG_DIR, exist_ok=True)

APPROVED_SENDERS = ("niloofarvardian@gmail.com", "pouya.si74@gmail.com")
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
PDF_EXTENSIONS = (".pdf",)             # پوستر سمینار معمولاً PDF میرسد
PDF_RENDER_MAX_SIDE = 2200             # درازترین ضلع تصویرِ ساختهشده از PDF
PERSIAN_MONTHS = "فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند"


def decode_mime(value):
    if not value:
        return ""
    output = []
    for part, encoding in decode_header(value):
        if isinstance(part, bytes):
            output.append(part.decode(encoding or "utf-8", errors="replace"))
        else:
            output.append(str(part))
    return "".join(output)


def normalize_text(value):
    value = value or ""
    return (value.replace("\u200c", "").replace("\u200f", "")
            .replace("ي", "ی").replace("ك", "ک").replace("\xa0", " ")
            .strip())


def safe_filename(value):
    value = re.sub(r"[^\w.-]+", "-", value, flags=re.UNICODE).strip("-.")
    return value[:100] or "poster"


def extract_body(message):
    plain_parts = []
    html_parts = []
    for part in message.walk():
        if part.get_content_maintype() == "multipart":
            continue
        if part.get_filename():
            continue
        payload = part.get_payload(decode=True)
        if not payload:
            continue
        charset = part.get_content_charset() or "utf-8"
        text = payload.decode(charset, errors="replace")
        if part.get_content_type() == "text/plain":
            plain_parts.append(text)
        elif part.get_content_type() == "text/html":
            html_parts.append(re.sub(r"<[^>]+>", " ", text))
    return "\n".join(plain_parts or html_parts)

ATTACHMENT_LINE = re.compile(
    r"^(?:\[|\()?\s*(?:image|cid|attachment|inline|پیوست|تصویر)\s*[:\-]",
    re.I,
)
FILE_NAME_LINE = re.compile(
    r"\.(?:jpe?g|png|gif|bmp|webp|tiff?|svg|heic|pdf|docx?|pptx?|xlsx?|zip|rar|mp4|ai|psd|indd)\b",
    re.I,
)
FILE_JUNK_WORDS = re.compile(
    r"photoshop|vector|logo|watermark|freepik|shutterstock|canva|banner|"
    r"unsubscribe|لغو دریافت پیام|لغو اشتراک",
    re.I,
)


def is_noise_line(line):
    """سطرهای شبه‌پیوست/نام پرونده/نشانی را نادیده می‌گیرد تا عنوان سمینار ناخوانا نشود."""
    compact = normalize_text(line).strip().strip("*• \t")
    if not compact:
        return True
    if len(compact) > 200:
        return True
    if ATTACHMENT_LINE.match(compact):
        return True
    if FILE_NAME_LINE.search(compact):
        return True
    if FILE_JUNK_WORDS.search(compact):
        return True
    if re.match(r"^(?:https?://|www\.|mailto:)", compact, re.I):
        return True
    if re.match(r"^<[^>]+>$", compact) or re.match(r"^[^@\s]+@[^@\s]+$", compact):
        return True
    # سطر بی‌فاصلهٔ فنی (نام پرونده/شناسهٔ پیوست) عنوان سمینار نیست.
    if (
        " " not in compact
        and len(compact) >= 12
        and (re.search(r"[A-Za-z]", compact) or "-" in compact or "_" in compact or re.search(r"\d{2,}", compact))
    ):
        return True
    return False


OWN_NOTICE_MARKERS = (
    "\u005b\u0633\u0645\u06cc\u0646\u0627\u0631",              # [س م ی ن ا ر
    "\u005b\u0647\u0648\u0634\u0648\u0627\u0631\u0647",       # [ه و ش و ا ر ه
)


def is_own_notice(subject):
    """آیا این پیام، اطلاعیهٔ خودِ مرکز است که در صندوق پستی دور خورده است؟"""
    cleaned = normalize_text(subject).lower()
    if any(marker.lower() in cleaned for marker in OWN_NOTICE_MARKERS):
        return True
    return any(
        token in cleaned
        for token in ("\u0644\u063a\u0648 \u062f\u0631\u06cc\u0627\u0641\u062a \u067e\u06cc\u0627\u0645", "unsubscribe")
    )


IMAGE_REF_PATTERN = re.compile(
    r"\[\s*(?:image|cid|attachment|inline)\s*:[^\]]*\]",
    re.IGNORECASE,
)
# \u0627\u0631\u062c\u0627\u0639 \u0628\u0631\u0686\u0633\u0628 \u062f\u0627\u062e\u0644 \u0645\u062a\u0646 (\u0645\u0627\u0646\u0646\u062f "Image: ce37534f-....jpg" \u06cc\u0627 "mage: ...jpg]") \u062a\u0627 \u062c\u0644\u0648\u06cc \u0646\u0627\u0645 \u0633\u062e\u0646\u0631\u0627\u0646 \u0631\u0627 \u0628\u06af\u06cc\u0631\u062f.
LABEL_REF_PATTERN = re.compile(r"(?:i?mage|cid|attachment|inline)\s*:\s*\S*", re.IGNORECASE)
STRAY_BRACKET_PATTERN = re.compile(
    r"\[\s*[^\]]{0,120}?\.(?:jpe?g|png|gif|bmp|webp|tiff?|svg|heic|pdf|docx?|pptx?|xlsx?|zip|rar|mp4|ai|psd|indd)\s*\]",
    re.IGNORECASE,
)
BARE_FILENAME_PATTERN = re.compile(r"\b[\w\-]{6,}\.[a-z]{2,4}\b", re.IGNORECASE)


def sanitize_field(value):
    """پاک‌سازی رشته‌های استخراج‌شده از ارجاع تصویری و نام پرونده."""
    if not value:
        return value
    cleaned = IMAGE_REF_PATTERN.sub(" ", value)
    cleaned = STRAY_BRACKET_PATTERN.sub(" ", cleaned)
    cleaned = LABEL_REF_PATTERN.sub(" ", cleaned)
    cleaned = BARE_FILENAME_PATTERN.sub(" ", cleaned)
    cleaned = re.sub(r"\s*\(\s*\)\s*", " ", cleaned)
    cleaned = re.sub(r"\s*\]\s*", " ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" \u060c,\u061b;|()[]")
    cleaned = cleaned.strip()
    # \u0627\u06af\u0631 \u0628\u0627\u0642\u06cc\u200c\u0645\u0627\u0646\u062f\u0647 \u0641\u0642\u0637 \u0646\u0634\u0627\u0646\u0647\u200c\u06af\u0630\u0627\u0631\u06cc \u06cc\u0627 \u062a\u06a9\u200c\u062a\u0648\u06a9\u0646 \u0628\u06cc\u200c\u0645\u0639\u0646\u0627 \u0628\u0627\u0634\u062f\uff0c \u062e\u0627\u0644\u06cc \u0628\u0631\u0645\u06cc\u200c\u06af\u0631\u062f\u0627\u0646\u06cc\u0645 \u062a\u0627 \u062f\u0631 \u0627\u06cc\u0645\u06cc\u0644 \u0648 \u06a9\u0627\u0631\u062a \u0631\u0648\u06cc\u062f\u0627\u062f \u0646\u062a\u0627\u0628\u062f.
    if not re.search(r"[\w\u0600-\u06FF]", cleaned):
        return ""
    if len(cleaned) <= 3 and not re.search(r"[\u0600-\u06FF]", cleaned):
        return ""
    return cleaned


def plausible_title(text):
    """آیا متن یافته‌شده شایستهٔ نشستن در جایگاه «عنوان سمینار» است؟"""
    if not text:
        return False
    compact = normalize_text(text).strip()
    if is_noise_line(compact):
        return False
    letters = re.findall(r"[^\W\d_]", compact, re.UNICODE)
    if len(letters) < 6:
        return False
    if re.fullmatch(r"[\d\s،,:؛.()\-]+", compact):
        return False
    return True


def parse_seminar_text(body, subject):
    raw_lines = [line.strip() for line in body.splitlines() if line.strip()]
    lines = [normalize_text(line).strip("*• \t") for line in raw_lines]
    normalized_body = normalize_text(body)
    details = {
        "title": "",
        "speaker": "",
        "affiliation": "",
        "abstract": "",
        "day": "",
        "month": "",
        "year": "1405",
        "time": "۱۳:۳۰",
        "location": "اتاق سمینار RCHEP (دانشکده فیزیک) + مجازی",
    }

    # Date may be in the subject or body. Accept Persian and Arabic numerals.
    date_source = normalize_text(subject + "\n" + body)
    digit_map = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    date_source = date_source.translate(digit_map)
    date_match = re.search(rf"(\d{{1,2}})\s*({PERSIAN_MONTHS})", date_source)
    if date_match:
        details["day"] = date_match.group(1).zfill(2)
        details["month"] = date_match.group(2)
        year_match = re.search(r"(14\d{2})", date_source)
        if year_match:
            details["year"] = year_match.group(1)

    # Explicit title labels take precedence.
    for line in lines:
        match = re.match(r"^(?:عنوان|موضوع|title)\s*[:：]\s*(.+)$", line, re.I)
        if match:
            candidate = sanitize_field(match.group(1).strip())
            if plausible_title(candidate):
                details["title"] = candidate
            break

    # Otherwise, the title is normally the first substantive line after the seminar header.
    if not details["title"]:
        for index, line in enumerate(lines):
            compact = normalize_text(line)
            if "سمینار" in compact and ("مرکز" in compact or "دانشگاه" in compact):
                for raw_candidate in lines[index + 1:index + 9]:
                    candidate = sanitize_field(raw_candidate)
                    if re.search(
                        r"\u0627\u0631\u0627\u0626\u0647\u200c?\u062f\u0647\u200c?\u0646\u062f\u0647|\u0633\u062e\u0646\u0631\u0627\u0646|\u0632\u0645\u0627\u0646|\u062a\u0627\u0631\u06cc\u062e|\u0645\u06a9\u0627\u0646|\u0686\u06a9\u06cc\u062f\u0647|\u062f\u0627\u0646\u0634\u06af\u0627\u0647 \u0635\u0646\u0639\u062a\u06cc \u0634\u0631\u06cc\u0641",
                        normalize_text(candidate), re.I
                    ):
                        continue
                    if plausible_title(candidate):
                        details["title"] = candidate
                        break
                break

    # اگر متن سمینار تنها تصویر پوستر باشد، عنوان از سرصفحهٔ ایمیل برداشته می‌شود.
    if not details["title"]:
        subject_clean = re.sub(
            r"^(?:re|fwd|fw|\u067e\u0627\u0633\u062e|\u0628\u0627\u0632\u0627\u0631\u0633\u0627\u0644|\u0647\u0648\u0634\u0648\u0627\u0631\u0647)\s*[:\uff1a]\s*",
            "", normalize_text(subject), flags=re.I,
        )
        for chunk in re.split(
            r"[:\uff1a\u00bb\-\u2013\u2014]|\u0633\u0645\u06cc\u0646\u0627\u0631|\u0647\u0641\u062a\u06af\u06cc",
            subject_clean,
        ):
            chunk = chunk.strip(" \u060c,\u061b;.|\u060c")
            chunk = re.sub(r"\s*[\(\[]\s*\d{1,2}\s*[^\d\)\]]{2,14}\s*\d{4}\s*[\)\]]\s*$", "", chunk).strip()
            chunk = sanitize_field(chunk)
            if plausible_title(chunk):
                details["title"] = chunk
                break

    # Speaker labels tolerate joined, spaced, and half-spaced Persian forms.
    for index, line in enumerate(lines):
        compact = normalize_text(line)
        if re.search(r"(?:ارائهدهنده|سخنران|ارائهکننده)", compact):
            value = re.split(r"[\u003a\uff1a]", line, maxsplit=1)
            candidate = value[1].strip() if len(value) > 1 and value[1].strip() else ""
            if not candidate and index + 1 < len(lines):
                candidate = lines[index + 1]
            candidate = sanitize_field(candidate)
            if candidate and not is_noise_line(candidate):
                details["speaker"] = candidate
            break

    # Affiliation, when explicitly present.
    for index, line in enumerate(lines):
        if re.search(
            r"\u0648\u0627\u0628\u0633\u062a\u06af\u06cc|\u062f\u0627\u0646\u0634\u06af\u0627\u0647|\u067e\u0698\u0648\u0647\u0634\u06af\u0627\u0647|affiliation",
            normalize_text(line), re.I,
        ):
            keyword_only = re.fullmatch(
                r"(?:\u0648\u0627\u0628\u0633\u062a\u06af\u06cc|\u062f\u0627\u0646\u0634\u06af\u0627\u0647|\u067e\u0698\u0648\u0647\u0634\u06af\u0627\u0647|affiliation)\s*[:\uff1a]?",
                normalize_text(line), re.I,
            )
            if ":" in line or "\uff1a" in line:
                candidate = re.split(r"[\u003a\uff1a]", line, maxsplit=1)[-1].strip()
            elif keyword_only and index + 1 < len(lines):
                candidate = lines[index + 1]
            else:
                candidate = line
            candidate = sanitize_field((candidate or "").strip())
            if candidate and not is_noise_line(candidate) and not re.search(
                r"\u0686\u06a9\u06cc\u062f\u0647|\u0633\u0627\u0639\u062a|\u0645\u06a9\u0627\u0646|\u0627\u0631\u0627\u0626\u0647|\u0633\u062e\u0646\u0631\u0627\u0646",
                candidate,
            ):
                details["affiliation"] = candidate
            break

    for index, line in enumerate(lines):
        if "چکیده" in normalize_text(line):
            abstract_lines = []
            for candidate in lines[index + 1:index + 16]:
                if re.search(r"مکان|لینک|ساعت|زمان|تاریخ", normalize_text(candidate)):
                    break
                abstract_lines.append(candidate)
            details["abstract"] = " ".join(abstract_lines).strip()
            break

    # Location, when explicitly present
    for line in lines:
        match = re.match(r"^(?:مکان|محل برگزاری|محل|venue|location)\s*[:：]\s*(.+)$", line, re.I)
        if match:
            loc_val = match.group(1).strip()
            if loc_val and "جناب" not in loc_val:
                details["location"] = loc_val
            break

    # Time, when explicitly present
    for line in lines:
        match = re.match(r"^(?:ساعت|زمان برگزاری|time)\s*[:：]\s*(.+)$", line, re.I)
        if match:
            time_val = match.group(1).strip()
            if time_val:
                details["time"] = time_val
            break

    for key in ("title", "speaker", "affiliation", "abstract", "location"):
        if details.get(key):
            details[key] = sanitize_field(details[key])

    missing = [key for key in ("title", "speaker", "day", "month") if not details.get(key)]
    if missing:
        print("Seminar announcement incomplete; missing: " + ", ".join(missing))
        return None
    return details


LOGO_HINTS = re.compile(
    r"(?:^|[^a-z])(?:logo|icon|signature|banner|footer|header)(?:[^a-z]|$)|آرم|نشان|امضا",
    re.I,
)


def image_dimensions(payload):
    """ابعاد تصویر را بی‌وابستگی به کتابخانهٔ بیرونی از سرصفحهٔ PNG/JPEG می‌خواند."""
    try:
        if payload[:8] == b"\x89PNG\r\n\x1a\n":
            return int.from_bytes(payload[16:20], "big"), int.from_bytes(payload[20:24], "big")
        if payload[:2] == b"\xff\xd8":
            index = 2
            while index < len(payload) - 9:
                if payload[index] != 0xFF:
                    index += 1
                    continue
                marker = payload[index + 1]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    height = int.from_bytes(payload[index + 5:index + 7], "big")
                    width = int.from_bytes(payload[index + 7:index + 9], "big")
                    return width, height
                segment = int.from_bytes(payload[index + 2:index + 4], "big")
                if segment <= 0:
                    break
                index += 2 + segment
    except Exception:
        return None
    return None


# داراییهای نشان/آرم خودِ مرکز و دانشگاه: اگر بایتهای یک پیوست با آنها یکی باشد،
# آن پیوست «نشان» است — هر نام و هر ابعادی که داشته باشد. نشان مرکز ۱۰۸۰×۶۷۵ است و
# با آستانههای هندسی بهراحتی از گاردریل رد میشد.
BRAND_ASSET_PATHS = (
    os.path.join(REPO_ROOT, "assets", "images", "rchep-logo.jpg"),
    os.path.join(REPO_ROOT, "assets", "images", "rchep-logo.png"),
    os.path.join(REPO_ROOT, "assets", "images", "sharif-logo.png"),
)
MIN_POSTER_SIDE = 1000          # پوستر خوانا از این کوچکتر نیست (آرم ۱۰۸۰×۶۷۵ رد میشود)
MIN_LANDSCAPE_LONG_SIDE = 1400  # تصویر افقی کوچکتر از این، سرصفحه/نشان است نه پوستر

_BRAND_DIGESTS = None


def brand_digests():
    """چکیدههای SHA-1 داراییهای نشان مرکز/دانشگاه (یکبار خوانده و نگه داشته میشود)."""
    global _BRAND_DIGESTS
    if _BRAND_DIGESTS is None:
        digests = set()
        for path in BRAND_ASSET_PATHS:
            try:
                with open(path, "rb") as asset:
                    digests.add(hashlib.sha1(asset.read()).digest())
            except OSError:
                continue
        _BRAND_DIGESTS = digests
    return _BRAND_DIGESTS


def is_brand_asset(payload):
    """آیا این تصویر همان نشان شناختهشدهٔ مرکز یا دانشگاه است؟"""
    try:
        return hashlib.sha1(payload).digest() in brand_digests()
    except Exception:
        return False


def is_poster_like(filename, payload):
    """آرم، نشان و امضای داخل ایمیل هرگز بهجای پوستر ذخیره نشوند."""
    if LOGO_HINTS.search(filename or ""):
        return False
    if is_brand_asset(payload):      # نشان خودِ مرکز/دانشگاه، هر نامی که داشته باشد
        return False
    dims = image_dimensions(payload)
    if not dims:
        return True
    width, height = dims
    if max(width, height) < MIN_POSTER_SIDE:                            # آرمها کوچکاند
        return False
    if width > height and max(width, height) < MIN_LANDSCAPE_LONG_SIDE:  # نشان/سرصفحهٔ افقی
        return False
    if width >= height and width / max(height, 1) > 1.9:                # نوار بنر پهن
        return False
    return True


def pdf_first_page_image(payload, max_side=PDF_RENDER_MAX_SIDE):
    """نخستین صفحهٔ پوستر PDF را به JPEG برمیگرداند (None اگر ابزاری نبود).

    پوسترهای سمینار معمولاً PDF میرسند. تا پیش از این وصله، پیوست PDF یکسره
    نادیده گرفته میشد و اگر آرم مرکز هم در پیکرهٔ ایمیل بود، همان بهجای پوستر
    ذخیره و ارسال میشد. ترتیب ابزارها: pdftoppm (لینوکس/CI) → sips (مک).
    """
    with tempfile.TemporaryDirectory() as workdir:
        source = os.path.join(workdir, "poster.pdf")
        with open(source, "wb") as handle:
            handle.write(payload)
        stem = os.path.join(workdir, "page")
        if shutil.which("pdftoppm"):
            subprocess.run(
                ["pdftoppm", "-f", "1", "-l", "1", "-jpeg", "-jpegopt", "quality=88",
                 "-scale-to", str(max_side), source, stem],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif shutil.which("sips"):
            subprocess.run(
                ["sips", "-s", "format", "jpeg", "-Z", str(max_side), source,
                 "--out", stem + ".jpg"],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            print("Review required: no PDF renderer (pdftoppm/sips) on this machine.")
            return None
        rendered_files = sorted(glob.glob(stem + "*.jpg") + glob.glob(stem + "*.jpeg"))
        if not rendered_files:
            return None
        with open(rendered_files[0], "rb") as handle:
            rendered = handle.read()
    return rendered if image_dimensions(rendered) else None


def _jpeg_via_pillow(payload):
    """تبدیل به JPEG با Pillow (در CI نصب است)؛ None اگر نشد."""
    try:
        from PIL import Image  # noqa: WPS433 (اختیاری)
    except ImportError:
        return None
    import io
    try:
        with Image.open(io.BytesIO(payload)) as img:
            rgb = img.convert("RGB")
            output = io.BytesIO()
            rgb.save(output, "JPEG", quality=90, optimize=True)
        return output.getvalue()
    except Exception:
        return None


def _jpeg_via_sips(payload):
    """تبدیل به JPEG با sips (مک)؛ None اگر نشد."""
    if not shutil.which("sips"):
        return None
    with tempfile.TemporaryDirectory() as workdir:
        source = os.path.join(workdir, "poster")
        target = os.path.join(workdir, "poster.jpg")
        with open(source, "wb") as handle:
            handle.write(payload)
        subprocess.run(
            ["sips", "-s", "format", "jpeg", "-s", "formatOptions", "90",
             source, "--out", target],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not os.path.exists(target):
            return None
        with open(target, "rb") as handle:
            converted = handle.read()
    return converted if image_dimensions(converted) else None


def to_jpeg(payload):
    """هر تصویر را به JPEG برمی‌گرداند (None اگر ابزاری نبود).

    همهٔ پوسترهای سایت باید JPEG باشند تا مرورگرها بی‌درنگ نشانشان دهند و
    حجم صفحه سبک بماند. اگر نشد، پوستر با قالب اصلی خودش ذخیره می‌شود تا
    از دست نرود و «Review required» در گزارش می‌آید.
    """
    if payload[:2] == b"\xff\xd8":     # از پیش JPEG است
        return payload
    return _jpeg_via_pillow(payload) or _jpeg_via_sips(payload)


def save_posters(message, day, month):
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
        month_slug = {"فروردین": "farvardin", "اردیبهشت": "ordibehesht", "خرداد": "khordad", "تیر": "tir", "مرداد": "mordad", "شهریور": "shahrivar", "مهر": "mehr", "آبان": "aban", "آذر": "azar", "دی": "dey", "بهمن": "bahman", "اسفند": "esfand"}.get(month, safe_filename(month))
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


def update_seminar_in_site(details, posters):
    with open(EVENTS_PATH, "r", encoding="utf-8") as source:
        page = source.read()

    month_comments = {"فروردین": "Farvardin", "اردیبهشت": "Ordibehesht", "خرداد": "Khordad", "تیر": "Tir", "مرداد": "Mordad", "شهریور": "Shahrivar", "مهر": "Mehr", "آبان": "Aban", "آذر": "Azar", "دی": "Dey", "بهمن": "Bahman", "اسفند": "Esfand"}
    marker_month = month_comments.get(details["month"], details["month"])
    marker = f"<!-- {details['day']} {marker_month} {details['year']} -->"
    start = page.find(marker)
    if start < 0:
        print(f"Review required: event marker not found for {marker}")
        return False

    after_marker = start + len(marker)
    opening = re.match(r'\s*(?=<div class="event-item"[\s>])', page[after_marker:])
    card_start = after_marker + opening.end() if opening else None
    end = div_end(page, card_start) if card_start is not None else None
    if end is None:
        print("Review required: could not isolate the dated event card.")
        return False

    block = page[start:end]
    escaped_title = html.escape(details["title"], quote=True)
    title_pattern = re.compile(r'(<h([45])\b[^>]*>).*?</h\2>', re.S)
    if title_pattern.search(block):
        def _rewrite_title(match):
            opening = re.sub(r"\s+data-(?:fa|en)=\"[^\"]*\"", "", match.group(1))
            opening = re.sub(r">\s*$", "", opening)
            return (f'{opening} data-fa="{escaped_title}" data-en="{escaped_title}">'
                    f'{escaped_title}</h{match[2]}>')

        block = title_pattern.sub(_rewrite_title, block, count=1)

    if details.get("speaker"):
        details["speaker"] = sanitize_field(details["speaker"])
        speaker_pattern = re.compile(r'(<span\b[^>]*data-fa=")[^"]*(".*?data-en=")[^"]*(".*?>).*?(</span>)', re.S)
        if speaker_pattern.search(block):
            block = speaker_pattern.sub(
                lambda m: m.group(1) + "👤 " + html.escape(details["speaker"], quote=True) +
                          m.group(2) + "👤 " + html.escape(details["speaker"], quote=True) +
                          m.group(3) + "👤 " + html.escape(details["speaker"]) + m.group(4),
                block, count=1
            )

    poster_links = []
    labels = {
        "fa": ("پوستر فارسی", "Persian Poster"),
        "en": ("پوستر انگلیسی", "English Poster"),
        "unclassified": ("پوستر", "Poster"),
    }
    modal_suffix = f" ({details['speaker']})" if details.get("speaker") else ""
    modal_title = html.escape(details.get("title", "پوستر سمینار") + modal_suffix, quote=True)
    for language in ("fa", "en", "unclassified"):
        filename = posters.get(language)
        if not filename:
            continue
        href = "assets/images/events/" + filename
        fa_label, en_label = labels[language]
        # پیشنمایش سبک پوستر: نگهبان بارگذاری (load_order_selftest) برای هر دکمهٔ
        # پوستر یک fallback ریشهنسبی `--poster:url(...)` میخواهد و نگهبان
        # پیشنمایش وجود فایل `*-preview.jpg` را؛ بدون این، کارتِ تازهساختهٔ همان
        # اجرا، اجرای بعدی را پیش از هر کاری میایستاند.
        preview_href = "/" + preview_path(href)
        # دکمهٔ تعاملی پوستر: خرامش ← پیشنمایش شناور، زنش ← مودال بزرگنمایی
        poster_links.append(
            f'<button class="poster-btn" data-poster="{href}" data-title="{modal_title}" '
            f'data-fa="🖼️ {fa_label}" data-en="🖼️ {en_label}" '
            f'style="--poster:url(\'{preview_href}\')">'
            f'<i data-lucide="image"></i>'
            f'<span data-fa="{fa_label}" data-en="{en_label}">{fa_label}</span></button>'
        )

    # If event already has interactive poster-btn elements, do not insert duplicate plain links
    if 'class="poster-btn"' in block and poster_links:
        print("Interactive poster buttons already present, skipping duplicate links.")
        return False

    # پوسترِ برداشتهشده باید از کارت هم زدوده شود: اگر پوستری در دست نیست،
    # دکمهٔ پوستر پیشین (مثلاً نشانی که بهاشتباه پوستر شمرده شده بود) پاک میشود.
    if not poster_links and 'class="poster-btn"' in block:
        cleaned = re.sub(r'\s*<div class="seminar-posters"[^>]*>.*?</div>', "", block, flags=re.S)
        if cleaned == block:
            print("Review required: stale poster buttons could not be removed from the event card.")
            return False
        print(f"Stale poster buttons removed from event card: {details['day']} {details['month']} {details['year']}")
        block = cleaned

    # Replace the poster links on repeat runs instead of duplicating them.
    block = re.sub(r'\s*<div class="seminar-posters"[^>]*>.*?</div>', "", block, flags=re.S)
    if poster_links:
        links_html = '<div class="seminar-posters" style="display:flex;gap:10px;flex-wrap:wrap;margin-top:10px;">' + \
                     "".join(poster_links) + '</div>'
        insertion = block.find("</div>", block.find('<div class="event-meta"'))
        if insertion >= 0:
            insertion += len("</div>")
            block = block[:insertion] + "\n                " + links_html + block[insertion:]
        else:
            print("Review required: could not find event metadata container for poster links.")
            return False

    updated_page = page[:start] + block + page[end:]
    if updated_page != page:
        with open(EVENTS_PATH, "w", encoding="utf-8") as output:
            output.write(updated_page)
        print(f"Updated event card: {details['day']} {details['month']} {details['year']}")
        return True
    print("No changes needed for this event.")
    return False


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
    print("Email synchronization finished. Changes made:", changed)
