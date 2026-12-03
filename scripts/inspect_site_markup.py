"""Check page structure and the scripts and links used by the static site."""

import os
import re

from inspect_site_posters import inspect_preload

MAINJS_PATTERN = re.compile(r'assets/js/main\.js\?v=(\d+)')
STYLE_PATTERN = re.compile(r'assets/css/style\.css\?v=(\d+)')


def inspect_pages(live_html, pages, root, rep):
    biggest_version = 0
    for page in pages:
        if os.path.isfile(root / page):
            m = MAINJS_PATTERN.search((root / page).read_text(encoding='utf-8'))
            if m:
                biggest_version = max(biggest_version, int(m.group(1)))

    for page, text in live_html.items():
        m = MAINJS_PATTERN.search(text)
        if not m:
            rep.fail(f'!! {page}: ارجاع به assets/js/main.js?v=… پیدا نشد')
        elif int(m.group(1)) != biggest_version:
            rep.fail(f'!! {page}: نگارش main.js روی سایت v{m.group(1)} است '
                     f'ولی مخزن v{biggest_version} — کش مرورگر کهنه می‌ماند')
        else:
            rep.ok()

        if not STYLE_PATTERN.search(text):
            rep.fail(f'!! {page}: ارجاع به assets/css/style.css?v=… پیدا نشد')

        # main.js پس از HTML و بستهٔ نمایه‌ها مستقل بارگذاری می‌شوند.
        tags = re.findall(r'<script[^>]*src="[^"]*"[^>]*>', text)
        idx_main = next((i for i, t in enumerate(tags) if 'main.js' in t), None)
        idx_lucide = next((i for i, t in enumerate(tags) if 'lucide' in t), None)
        if idx_main is None:
            pass
        elif 'defer' not in tags[idx_main]:
            rep.fail(f'!! {page}: main.js بدون defer — بارگذاری صفحه را می‌بندد')
        elif idx_lucide is not None and 'async' not in tags[idx_lucide]:
            rep.fail(f'!! {page}: lucide.min.js بدون async بارگذاری می‌شود')
        else:
            rep.ok()

        # کنترل‌های حیاتی باید در خود HTML حاضر باشند، چون درخواست فایل‌های JS
        # بیرونی روی میزبان فعلی ممکن است بیش از یک دقیقه گیر کند.
        critical_markers = (
            ('window.__rchepCriticalControls', 'پشتیبان درون‌صفحه‌ای کنترل‌ها'),
            ('localStorage.setItem(key, value)', 'ماندگاری انتخاب زبان/نمایش'),
            ("languageButton.addEventListener('click'", 'شنوندهٔ دکمهٔ زبان'),
            ("themeButton.addEventListener('click'", 'شنوندهٔ دکمهٔ شب/روز'),
        )
        missing = [description for marker, description in critical_markers if marker not in text]
        if missing:
            rep.fail(f'!! {page}: منطق حیاتی زبان/شب‌وروز در خود صفحه ناقص است — '
                     + '، '.join(missing))
        else:
            rep.ok()

        # شناسه‌های تکراری
        ids = re.findall(r'\sid="([^"]+)"', text)
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            rep.fail(f'!! {page}: شناسهٔ تکراری {", ".join(dupes)}')
        else:
            rep.ok()
        inspect_preload(page, text, rep)


def inspect_assets(base, net, rep):
    asset_markers = {
        'css/posters.css': ('--poster', ':hover::after'),
        'js/posters.js': ('warmPosters', 'preloadPoster(previewFor('),
        'js/main.js': ('rchepBooted',),
    }
    for asset, markers in asset_markers.items():
        try:
            status, _, payload = net.get(f'{base}/assets/{asset}?v=0')
        except RuntimeError as exc:
            rep.fail(f'!! {asset} دریافت نشد — {exc}')
            continue
        if status != 200:
            rep.fail(f'!! {asset}: کد پاسخ {status}')
            continue
        source = payload.decode('utf-8', 'replace')
        for marker in markers:
            if marker in source:
                rep.ok()
            else:
                rep.fail(f'!! {asset}: «{marker}» یافت نشد')


def inspect_anchors(live_html, rep):
    anchors: set[tuple[str, str]] = set()
    for page, text in live_html.items():
        for href in re.findall(r'href="([a-z0-9_.-]+\.html)#([A-Za-z0-9_.:-]+)"', text, re.I):
            anchors.add(href)
    for target, anchor in sorted(anchors):
        text = live_html.get(target)
        if text is None:
            rep.fail(f'!! پیوند به صفحهٔ ناموجود: {target}#{anchor}')
        elif f'id="{anchor}"' not in text:
            rep.fail(f'!! لنگر گمشده: {target}#{anchor} — این پیوند به جایی نمی‌رود')
        else:
            rep.ok()
