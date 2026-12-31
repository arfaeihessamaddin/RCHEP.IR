"""Extract structured dates, titles and names from seminar announcements."""

import html
import re

from mail_text import normalize_text

PERSIAN_MONTHS = "فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند"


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



# The official RCHEP virtual room; do not publish arbitrary URLs from emails.
VIRTUAL_ROOM = "https://vc.sharif.edu/ch/rchep"


def explicit_meeting_mode(body, subject=""):
    """Recognize announced format, not merely the presence of a virtual link."""
    text = re.sub(r"\s+", " ", normalize_text(subject + "\n" + body)).casefold()
    # Hybrid must take precedence over an isolated reference to virtual attendance.
    if re.search(r"هیبرید|ترکیبی|حضوری\s*(?:و|/|\+)\s*(?:مجازی|برخط|آنلاین)|\bhybrid\b", text):
        mode = "hybrid"
    elif re.search(r"(?:صرفا|صرفاً|فقط)\s*(?:به صورت\s*)?(?:مجازی|برخط|آنلاین)|(?:به\s*صورت|بصورت)\s*(?:کاملا\s*)?(?:مجازی|برخط|آنلاین)\s*(?:برگزار|خواهد شد)|\bonline only\b|\bvirtual only\b", text):
        mode = "online"
    elif re.search(r"(?:صرفا|صرفاً|فقط)\s*(?:به صورت\s*)?حضوری|\bin.person only\b", text):
        mode = "in_person"
    else:
        return "", ""
    return mode, VIRTUAL_ROOM if re.search(re.escape(VIRTUAL_ROOM) + r"(?=$|[\s<>.,؛،)\]])", text) and mode != "in_person" else ""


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

    mode, virtual_url = explicit_meeting_mode(body, subject)
    if mode:
        details["meeting_mode"] = mode
        location_labels = {"online": "صرفاً مجازی", "hybrid": "حضوری و مجازی", "in_person": "صرفاً حضوری"}
        details["location"] = location_labels[mode]
        if virtual_url:
            details["virtual_url"] = virtual_url
            details["location"] += " — " + virtual_url

    for key in ("title", "speaker", "affiliation", "abstract", "location"):
        if details.get(key):
            details[key] = sanitize_field(details[key])

    missing = [key for key in ("title", "speaker", "day", "month") if not details.get(key)]
    if missing:
        print("Seminar announcement incomplete; missing: " + ", ".join(missing))
        return None
    return details
