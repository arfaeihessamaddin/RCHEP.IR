"""Update one seminar card from parsed announcement details."""

import html
import re

from event_cards import div_end
from poster_assets import preview_path
from seminar_sources import ROOT, card_for_date, write_source
from seminar_text import sanitize_field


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
        write_source(source, updated_page)
        print(f"Updated event card: {details['day']} {details['month']} {details['year']}")
        return True
    print("No changes needed for this event.")
    return False
