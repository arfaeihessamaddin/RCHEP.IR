"""Validate poster and preview metadata, dimensions, and live responses."""

import os
import re

from poster_assets import MAX_PREVIEW_BYTES, MIN_SHRINK, POSTER_SRC
from poster_assets import preview_path as preview_url

MIN_POSTER_BYTES = 40 * 1024
LOGO_MAX_DIM = 600          # تصویر کوچک‌تر از این، اگر مربع‌گونه باشد، آرم است
LOGO_SQUARE_RATIO = 1.35
TAG_PATTERN = re.compile(r'<(?:button|a)\b[^>]*\bposter-btn\b[^>]*?>', re.S)
VAR_PATTERN = re.compile(r"--poster\s*:\s*url\(\s*['\"]?([^'\")]+)['\"]?\s*\)")
PREVIEW_ATTR_PATTERN = re.compile(r'data-preview="([^"]+)"')
PRELOAD_PATTERN = re.compile(r'<link rel="preload" as="image" href="([^"]+)">')


def card_fields(tag: str) -> tuple[str | None, str | None, str | None]:
    """از یک برچسب کارت پوستر: (data-poster، پیش‌نمایش، مقدار --poster) را می‌کشد."""
    poster_m = POSTER_SRC.search(tag)
    preview_m = PREVIEW_ATTR_PATTERN.search(tag)
    var_m = VAR_PATTERN.search(tag)
    poster = poster_m.group(1) if poster_m else None
    preview_attr = preview_m.group(1) if preview_m else None
    var = var_m.group(1).strip() if var_m else None
    return poster, preview_attr, var


def image_size(data: bytes) -> tuple[int, int] | None:
    """ابعاد JPEG/PNG را بدون کتابخانهٔ بیرونی می‌خواند."""
    if data[:8] == b'\x89PNG\r\n\x1a\n' and data[12:16] == b'IHDR':
        return int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')
    if data[:2] == b'\xff\xd8':
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            length = int.from_bytes(data[i + 2:i + 4], 'big')
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                          0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                height = int.from_bytes(data[i + 5:i + 7], 'big')
                width = int.from_bytes(data[i + 7:i + 9], 'big')
                return width, height
            i += 2 + length
    return None


def inspect_preload(page, text, rep):
    # پیش‌بارگذاری پیش‌نمایش پوستر سمینار جاری
    tags_all = TAG_PATTERN.findall(text)
    if tags_all:
        scope = re.search(r'id="hep-upcoming"(.*?)(?:</section>|$)', text, re.S)
        scoped = TAG_PATTERN.findall(scope.group(1)) if scope else []
        first = (scoped or tags_all)[0]
        _, pv_attr, pv_var = card_fields(first)
        href = pv_attr or pv_var
        if href and not href.startswith('/'):
            href = '/' + href
        preloads = PRELOAD_PATTERN.findall(text)
        if href and href not in preloads:
            rep.fail(f'!! {page}: پیش‌بارگذاری پیش‌نمایش سمینار جاری ({href}) در <head> '
                     'نیست — روی پیوند کند خرامش دیر ظاهر می‌شود')
        else:
            rep.ok()


def inspect_posters(live_html, base, net, rep):
    seen: set[tuple[str, str]] = set()
    for page, text in live_html.items():
        for tag in TAG_PATTERN.findall(text):
            poster, pv_attr, pv_var = card_fields(tag)
            if not poster:
                rep.fail(f'!! {page}: کارت پوستر بدون data-poster')
                continue
            mismatch = None
            if pv_var and not pv_var.startswith('/'):
                mismatch = (f'مقدار --poster نسبی است ({pv_var}) — در برابر شیوه‌نامهٔ '
                            'assets/css/ حل می‌شود و ۴۰۴ می‌گیرد')
            elif pv_var and (os.path.basename(pv_var)
                             != os.path.basename(preview_url('/' + poster.lstrip('./')))):
                mismatch = (f'--poster ({pv_var}) با پوستر همین کارت ({poster}) یکی نیست — '
                            'خرامش پوستر سمینار دیگری را نشان می‌دهد')
            if mismatch:
                rep.fail(f'!! {page}: {mismatch}')
                continue

            poster_path = '/' + poster.lstrip('./')
            preview_path = pv_attr or pv_var or preview_url(poster_path)
            if preview_path.startswith('./'):
                preview_path = '/' + preview_path[2:]
            if not preview_path.startswith('/'):
                preview_path = '/' + preview_path
            if (poster_path, preview_path) in seen:
                continue
            seen.add((poster_path, preview_path))

            try:
                status, headers, data = net.get(f'{base}{poster_path}')
            except RuntimeError as exc:
                rep.fail(f'!! پوستر {poster_path}: دریافت نشد — {exc}')
                continue
            if status != 200:
                rep.fail(f'!! پوستر {poster_path}: کد پاسخ {status}')
                continue
            ctype = (headers.get('content-type') or '').lower()
            if not ctype.startswith('image/'):
                rep.fail(f'!! پوستر {poster_path}: نوع محتوا {ctype or "نامعلوم"} است، نه تصویر')
                continue
            if len(data) < MIN_POSTER_BYTES:
                rep.fail(f'!! پوستر {poster_path}: تنها {len(data) // 1024}KB — '
                         'احتمالاً آرم/تصویر جانبی به‌جای پوستر ذخیره شده است')
                continue
            dims = image_size(data)
            if dims:
                w, h = dims
                ratio = max(w, h) / max(1, min(w, h))
                if max(w, h) <= LOGO_MAX_DIM and ratio <= LOGO_SQUARE_RATIO:
                    rep.fail(f'!! پوستر {poster_path}: {w}×{h} مربع‌گونه و کوچک است — '
                             'شبیه آرم است، نه پوستر سمینار')
                    continue
            rep.ok()

            try:
                pstatus, _, pdata = net.get(f'{base}{preview_path}')
            except RuntimeError as exc:
                rep.fail(f'!! پیش‌نمایش {preview_path}: دریافت نشد — {exc}')
                continue
            if pstatus != 200:
                rep.fail(f'!! پیش‌نمایش {preview_path}: کد پاسخ {pstatus} — خرامش روی کارت '
                         'تصویر نشان نمی‌دهد')
            elif len(pdata) > MAX_PREVIEW_BYTES:
                rep.fail(f'!! پیش‌نمایش {preview_path}: {len(pdata) // 1024}KB '
                         f'(سقف {MAX_PREVIEW_BYTES // 1024}KB) — روی پیوند کند خرامش دیر می‌شود')
            elif len(pdata) * MIN_SHRINK > len(data):
                rep.fail(f'!! پیش‌نمایش {preview_path}: به‌قدر کافی سبک‌تر از اصل نیست '
                         f'({len(pdata) // 1024}KB در برابر {len(data) // 1024}KB)')
            else:
                pdims = image_size(pdata)
                if pdims is None:
                    rep.fail(f'!! پیش‌نمایش {preview_path}: سرصفحهٔ تصویر خوانده نشد — '
                             'فایل خراب است یا جای تصویر، متن ذخیره شده')
                elif dims and max(pdims) < 0.3 * max(dims):
                    rep.fail(f'!! پیش‌نمایش {preview_path}: {pdims[0]}×{pdims[1]} در برابر '
                             f'اصل {dims[0]}×{dims[1]} — بیش از اندازه کوچک است')
                else:
                    rep.ok()
