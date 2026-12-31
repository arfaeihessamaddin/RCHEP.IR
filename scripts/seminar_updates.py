"""Update one seminar card from parsed announcement details."""

import html
import re

from event_cards import div_end
from poster_assets import preview_path
from seminar_sources import ROOT, card_for_date, write_source
from seminar_text import sanitize_field, VIRTUAL_ROOM


def update_seminar_in_site(details, posters, root=ROOT):
    source, marker = card_for_date(root, details)
    if source is None:
        print(f"Review required: event marker not found for {marker}")
        return False

    page = source.read_text(encoding="utf-8")
    start = page.index(marker)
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
                lambda m: m.group(0) if m.group(0).startswith(m.group(1) + "👤 " + html.escape(details["speaker"], quote=True) + '"') else m.group(1) + "👤 " + html.escape(details["speaker"], quote=True) +
                          m.group(2) + "👤 " + html.escape(details["speaker"], quote=True) +
                          m.group(3) + "👤 " + html.escape(details["speaker"]) + m.group(4),
                block, count=1
            )


    # Keep unannounced formats unchanged. For an explicit change, update the
    # time/location row and the room link in the same isolated card.
    mode = details.get("meeting_mode")
    if mode in ("online", "hybrid", "in_person"):
        fa_mode, en_mode = {
            "online": ("صرفاً مجازی", "Online only"),
            "hybrid": ("حضوری و مجازی", "Hybrid"),
            "in_person": ("صرفاً حضوری", "In person only"),
        }[mode]
        location_pattern = re.compile(r'<span\b[^>]*data-fa="🕒[^"]*"[^>]*>.*?</span>(?:\s*<a\b[^>]*class="seminar-room-link"[^>]*>.*?</a>)?', re.S)
        # HEP weekly meeting is on Monday; keep the displayed time unless the
        # announcement provides a well-formed time.
        time = str(details.get("time", "")).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
        time_match = re.search(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", time)
        if time_match and int(time_match[1]) < 24 and int(time_match[2]) < 60:
            en_time = f"{int(time_match[1]):02d}:{time_match[2]}"
        else:
            en_time = "13:30"
        fa_time = en_time.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
        fa = f"🕒 دوشنبه {fa_time} | {fa_mode}"
        en = f"🕒 Monday {en_time} | {en_mode}"
        replacement = f'<span data-fa="{fa}" data-en="{en}">{fa}</span>'
        if mode != "in_person" and (details.get("virtual_url") == VIRTUAL_ROOM or VIRTUAL_ROOM in block):
            replacement += ('\n      <a class="seminar-room-link" href="' + VIRTUAL_ROOM +
                            '" target="_blank" rel="noopener" data-fa="ورود به جلسهٔ مجازی" '
                            'data-en="Join online session">ورود به جلسهٔ مجازی</a>')
        if location_pattern.search(block):
            block = location_pattern.sub(lambda _: replacement, block, count=1)
        else:
            print("Review required: explicit meeting mode could not be applied to card.")
            return False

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
    # Replace links below instead of returning early: a corrected title and poster
    # must be allowed to update an existing card.

    # A reminder without attachments is not a withdrawal of a valid existing poster.
    # Only replace the poster block when new validated poster images are available.
    if poster_links:
        block = re.sub(r'\s*<div class="seminar-posters"[^>]*>.*?</div>', "", block, flags=re.S)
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
        write_source(source, updated_page)
        print(f"Updated event card: {details['day']} {details['month']} {details['year']}")
        return True
    print("No changes needed for this event.")
    return False
