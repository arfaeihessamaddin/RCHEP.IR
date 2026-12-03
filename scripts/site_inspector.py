#!/usr/bin/env python3
"""Check deployed website pages, media, and behavior-critical assets."""

import argparse
import hashlib
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from inspect_site_markup import inspect_anchors, inspect_assets, inspect_pages
from inspect_site_posters import inspect_posters


class Fetcher:
    """واکشی مقاوم: بی‌فشرده‌سازی، بدون کش، با تلاش دوباره و سنجش بریدگی بدنه."""

    def __init__(self, attempts: int = 4, timeout: int = 45):
        self.attempts = attempts
        self.timeout = timeout
        self.log: list[str] = []

    def get(self, url: str) -> tuple[int, dict, bytes]:
        last = 'unknown'
        base, sep = (url.split('#')[0], '&' if '?' in url else '?')
        for attempt in range(self.attempts):
            probe = f'{base}{sep}cb={int(time.time() * 1000)}{attempt}'
            req = urllib.request.Request(probe, headers={
                'Accept-Encoding': 'identity',
                'Cache-Control': 'no-cache',
                'User-Agent': 'rchep-inspector/1.0',
            })
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    body = resp.read()
                    declared = resp.headers.get('Content-Length') or resp.headers.get('content-length')
                    if declared is not None and len(body) != int(declared):
                        last = f'بدنهٔ بریده: {len(body)} از {declared} بایت'
                        self.log.append(f'{url} — {last} (تلاش {attempt + 1})')
                        time.sleep(3)
                        continue
                    return resp.status, {k.lower(): v for k, v in resp.headers.items()}, body
            except urllib.error.HTTPError as exc:
                hdrs = {k.lower(): v for k, v in (exc.headers or {}).items()} if hasattr(exc.headers, 'items') else {}
                return exc.code, hdrs, exc.read() if exc.fp else b''
            except Exception as exc:                      # noqa: BLE001
                last = f'{type(exc).__name__}: {exc}'
                self.log.append(f'{url} — {last} (تلاش {attempt + 1})')
                time.sleep(3)
        raise RuntimeError(f'واکشی ناموفق: {url} — {last}')


class Report:
    def __init__(self) -> None:
        self.problems: list[str] = []
        self.checks = 0

    def ok(self) -> None:
        self.checks += 1

    def fail(self, message: str) -> None:
        self.checks += 1
        self.problems.append(message)


def md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description='بازرس بیرونی rchep.ir')
    parser.add_argument('--base', default='https://rchep.ir')
    parser.add_argument('--repo', default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    parser.add_argument('--no-compare', action='store_true',
                        help='مقایسهٔ زنده با پرونده‌های همین مخزن را انجام نده')
    parser.add_argument('--report', default=None, help='نوشتن گزارش در این پرونده')
    parser.add_argument('--attempts', type=int, default=4)
    parser.add_argument('--deploy-wait', type=int, default=3,
                        help='چند بار برای رسیدن انتشار تازه به سایت صبر شود')
    parser.add_argument('--deploy-sleep', type=float, default=25.0,
                        help='فاصلهٔ صبر میان بازخوانی‌های انتشار (ثانیه)')
    args = parser.parse_args()

    root = Path(args.repo).resolve()
    base = args.base.rstrip('/')
    net = Fetcher(attempts=args.attempts)
    rep = Report()
    pages = sorted(p for p in os.listdir(root) if p.endswith('.html'))
    if not pages:
        print('!! هیچ صفحهٔ HTML در مخزن پیدا نشد')
        return 1

    print(f'بازرس rchep.ir — پایه: {base} — {len(pages)} صفحه — '
          f'{time.strftime("%Y-%m-%d %H:%M:%S")}')

    live_html: dict[str, str] = {}
    for page in pages:
        url = f'{base}/{page}'
        try:
            status, headers, body = net.get(url)
        except RuntimeError as exc:
            rep.fail(f'!! {page}: سایت زنده پاسخ نداد — {exc}')
            continue
        if status != 200:
            rep.fail(f'!! {page}: کد پاسخ {status} (انتظار ۲۰۰)')
            continue
        text = body.decode('utf-8', 'replace')
        live_html[page] = text
        rep.ok()
        if not args.no_compare and os.path.isfile(root / page):
            want = (root / page).read_bytes()
            # انتشار تازه چند لحظه تا رسیدن به لبه‌های گیت‌هاب پیجز فاصله دارد؛
            # برای پرهیز از هشدار کاذب، چند بار بازخوانی می‌کنیم.
            for wait_no in range(max(1, args.deploy_wait)):
                if md5(text.encode('utf-8')) == md5(want):
                    break
                if wait_no == max(1, args.deploy_wait) - 1:
                    break
                print(f'   ... {page}: نسخهٔ زنده هنوز تازه نیست؛ '
                      f'{args.deploy_sleep:g} ثانیه صبر و بازخوانی')
                time.sleep(args.deploy_sleep)
                try:
                    st2, _h2, b2 = net.get(url)
                except RuntimeError as exc:
                    net.log.append(f'{url} — بازخوانی انتشار: {exc}')
                    continue
                if st2 == 200:
                    body, text = b2, b2.decode('utf-8', 'replace')
                    live_html[page] = text
            if md5(text.encode('utf-8')) != md5(want):
                extra = f' (زنده {len(text.encode("utf-8"))} بایت / مخزن {len(want)} بایت)'
                if len(text.encode('utf-8')) < len(want):
                    extra += ' — احتمالاً بدنهٔ صفحه بریده یا انتشار عقب است'
                rep.fail(f'!! {page}: نسخهٔ منتشرشده با مخزن یکی نیست{extra}')
            else:
                rep.ok()

    inspect_pages(live_html, pages, root, rep)
    inspect_posters(live_html, base, net, rep)
    inspect_assets(base, net, rep)
    inspect_anchors(live_html, rep)

    # --- گزارش
    lines = [f'بازرس تارنما — {rep.checks} بررسی روی {len(live_html)} صفحهٔ زنده']
    if rep.problems:
        lines.append(f'یافته‌ها ({len(rep.problems)}):')
        lines.extend(rep.problems)
    else:
        lines.append('همه‌چیز سالم است: کارت‌ها، پوسترها، پیش‌نمایش‌ها، ترتیب اسکریپت‌ها و کنترل‌های حیاتی')
    if net.log:
        lines.append('یادداشت شبکه:')
        lines.extend(f'  - {entry}' for entry in net.log[-6:])
    out = '\n'.join(lines)
    print(out)
    if args.report:
        with open(args.report, 'w', encoding='utf-8') as fh:
            fh.write(out + '\n')
    return 1 if rep.problems else 0


if __name__ == '__main__':
    sys.exit(main())
