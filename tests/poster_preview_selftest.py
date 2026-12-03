#!/usr/bin/env python3
"""نگهبان پیش‌نمایش پوسترها.

هر پوستری که در صفحه‌ای با `data-poster="..."` ارجاع شده باشد باید
۱) خودش روی دیسک باشد،
۲) نسخهٔ سبک `*-preview.jpg` داشته باشد (وگرنه خرامش پوستر سنگین و کند میشود)،
۳) اگر اصل از سقف پیشنمایش سنگینتر است، نسخهٔ سبک کوچکتر از اصل باشد.
همچنین مطمئن می‌شود `assets/js/posters.js` مسیر پیش‌نمایش را می‌سازد.

بازگشت ۰ یعنی سالم. هر پیام `!!` یک ایراد است.
"""
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from inspect_site_posters import inspect_posters  # noqa: E402
from poster_assets import MAX_PREVIEW_BYTES, MIN_SHRINK, POSTER_SRC, expected_preload, preview_path  # noqa: E402
from site_inspector import Report  # noqa: E402

HTML = [f for f in sorted(os.listdir(ROOT)) if f.endswith('.html')]


def inspect_preview_with_local_responses():
    class LocalPosters:
        def get(self, url):
            preview = url.endswith('-preview.jpg')
            dimensions = (800, 900) if preview else (1600, 1800)
            header = b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR' + struct.pack('>II', *dimensions)
            return 200, {'content-type': 'image/png'}, header.ljust(1024 if preview else 41000, b'\0')

    html = '<button class="poster-btn" data-poster="poster.jpg" style="--poster:url(/poster-preview.jpg)">'
    report = Report()
    inspect_posters({'events.html': html}, 'https://local.test', LocalPosters(), report)
    if report.checks != 2 or report.problems:
        return ['!! local poster inspection did not validate both image responses', *report.problems]
    return []


def referenced_posters():
    seen = []
    for name in HTML:
        with open(os.path.join(ROOT, name), encoding='utf-8') as fh:
            seen.extend((name, src) for src in dict.fromkeys(POSTER_SRC.findall(fh.read())))
    return seen


def main():
    problems = inspect_preview_with_local_responses()
    refs = referenced_posters()
    if not refs:
        problems.append('!! هیچ پوستری در صفحات ارجاع نشده است (انتظار میرفت حداقل یکی باشد)')

    for page in HTML:
        with open(os.path.join(ROOT, page), encoding='utf-8') as fh:
            html = fh.read()
        want = expected_preload(html)
        if not want:
            continue
        href = f'/{want}'
        link = f'<link rel="preload" as="image" href="{href}">'
        if link not in html:
            problems.append(f'!! {page} پیشنمایش پوستر را از پیش بارگذاری نمیکند '
                            f'(باید باشد: {link}) — '
                            'روی پیوند کند خرامش بدون این، دیر یا هرگز ظاهر میشود')
            continue
        if not os.path.isfile(os.path.join(ROOT, want)):
            problems.append(f'!! پیشنمایش preloadشده وجود ندارد: {want}')

    for page, src in refs:
        src_abs = os.path.join(ROOT, src)
        if not os.path.isfile(src_abs):
            problems.append(f'!! پوستر ارجاع‌شده در {page} پیدا نشد: {src}')
            continue
        prev = preview_path(src)
        prev_abs = os.path.join(ROOT, prev)
        if not os.path.isfile(prev_abs):
            problems.append(f'!! پیش‌نمایش سبک ساخته نشده: {prev} '
                            '(اجرا کنید: python3 scripts/make_poster_previews.py)')
            continue
        # سبکسازی فقط وقتی معنا دارد که اصل از سقف پیشنمایش سنگینتر باشد؛
        # پوستر کوچک (مثلاً نشان ۴۵ کیلوبایتی) خودش سبک است و «سبکتر نبودن»
        # پیشنمایشش ایراد نیست — وگرنه هر پوستر کوچکی اجرای روزانه را میایستاند.
        if os.path.getsize(src_abs) > MAX_PREVIEW_BYTES:
            if os.path.getsize(prev_abs) >= os.path.getsize(src_abs):
                problems.append(f'!! پیشنمایش سبکتر از اصل نیست: {prev}')
            elif os.path.getsize(prev_abs) > MAX_PREVIEW_BYTES:
                kb = os.path.getsize(prev_abs) / 1024
                problems.append(f'!! پیشنمایش سنگین است ({kb:.0f} KB > {MAX_PREVIEW_BYTES // 1024} KB): {prev} '
                                '— روی پیوند کند، خرامش دیر ظاهر میشود')
            if os.path.getsize(prev_abs) * MIN_SHRINK > os.path.getsize(src_abs):
                problems.append(f'!! پیشنمایش بهقدر کافی سبک نشده: {prev}')

    with open(os.path.join(ROOT, 'assets', 'js', 'posters.js'), encoding='utf-8') as fh:
        js = fh.read()
    for needle in ("const previewPath", "poster-floating-preview", "mouseenter",
                   "preloadPoster(previewFor("):
        if needle not in js:
            problems.append(f'!! منطق خرامش پوستر در posters.js ناقص است (نیافت: {needle})')

    print(f'checked {len(refs)} poster reference(s) across {len(HTML)} page(s)')
    if problems:
        print('\n'.join(problems))
        return 1
    print('poster preview guardrail: OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
