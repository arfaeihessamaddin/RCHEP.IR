#!/usr/bin/env python3
"""Guardrail for the asset-loading order and the JS-free poster fallback.

The icon bundle must load independently of site features. Poster pages also
need the CSS fallback and a valid --poster path on every poster button.
"""
import re
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = sorted(ROOT.glob('*.html'))
failures = []

SCRIPT_RE = re.compile(r'<script\b[^>]*src="assets/js/([\w./-]+\.js)(\?v=\d+)?"[^>]*>', re.I)
BTN_RE = re.compile(r'<(?:button|a|div)\b[^>]*class="[^"]*poster-btn[^"]*"[^>]*>', re.I)
POSTER_RE = re.compile(r"data-poster=\"([^\"]+)\"")
VAR_RE = re.compile(r"--poster:url\(['\"]?([^'\")]+)['\"]?\)")

for page in HTML:
    txt = page.read_text(encoding='utf-8')
    scripts = SCRIPT_RE.findall(txt)
    names = [s[0] for s in scripts]

    for name, ver in scripts:
        if not ver:
            failures.append(f'{page.name}: {name} has no cache-buster (?v=N)')
        if not (ROOT / 'assets/js' / name).is_file():
            failures.append(f'{page.name}: missing script {name}')
    for tag in re.findall(r'<script\b[^>]*src="assets/js/[^"]+"[^>]*>', txt, re.I):
        if 'defer' not in tag and 'async' not in tag:
            failures.append(f'{page.name}: blocking script found -> {tag.strip()[:80]}')

    if 'main.js' in names and not re.search(r'<script\b[^>]*\bdefer\b[^>]*src="assets/js/main\.js', txt):
        failures.append(f'{page.name}: main.js must be deferred')
    if 'lucide.min.js' in names and not re.search(
        r'<script\b[^>]*\basync\b[^>]*src="assets/js/lucide\.min\.js', txt
    ):
        failures.append(f'{page.name}: lucide.min.js must load independently')

    for path in re.findall(r'href="(assets/css/[^"?]+\.css)(?:\?[^"]*)?"', txt):
        if not re.search(rf'{re.escape(path)}\?v=\d+"', txt):
            failures.append(f'{page.name}: {path} without cache-buster')
        if not (ROOT / path).is_file():
            failures.append(f'{page.name}: missing stylesheet {path}')

    if POSTER_RE.search(txt):
        if 'posters.js' not in names or 'assets/css/posters.css' not in txt:
            failures.append(f'{page.name}: missing poster assets')
    if 'class="newsletter-form"' in txt:
        if 'newsletter.js' not in names or 'assets/css/newsletter.css' not in txt:
            failures.append(f'{page.name}: missing newsletter assets')
    if re.search(r'<main\b[^>]*\bdata-math\b', txt):
        math_scripts = [name for name in names if name.startswith('vendor/katex-') or name == 'math.js']
        if [name.rsplit('/', 1)[-1] for name in math_scripts] != ['katex.min.js', 'auto-render.min.js', 'math.js']:
            failures.append(f'{page.name}: math renderer and its dependencies are missing or out of order')

    for btn in BTN_RE.findall(txt):
        dm = POSTER_RE.search(btn)
        if not dm:
            continue
        poster = dm.group(1)
        pm = VAR_RE.search(btn)
        if not pm:
            failures.append(f'{page.name}: .poster-btn[{poster}] has no --poster fallback')
            continue
        if not pm.group(1).startswith('/'):
            # A relative URL inside a custom property resolves against the *stylesheet*
            # that consumes it (assets/css/), which 404s — it must be root-relative.
            failures.append(f'{page.name}: --poster must be root-relative -> {pm.group(1)}')
        if not (ROOT / pm.group(1).lstrip('/')).exists():
            failures.append(f'{page.name}: --poster target missing on disk -> {pm.group(1)}')

main = (ROOT / 'assets/js/main.js').read_text(encoding='utf-8')
if 'dataset.rchepBooted' not in main:
    failures.append('main.js: missing duplicate-boot guard (dataset.rchepBooted)')
if "readyState === 'loading'" not in main:
    failures.append('main.js: missing late-execution boot (readyState check)')
poster_js = (ROOT / 'assets/js/posters.js').read_text(encoding='utf-8')
if "classList.add('js-posters')" not in poster_js:
    failures.append('posters.js: never marks html.js-posters, CSS fallback would double up')

css = (ROOT / 'assets/css/posters.css').read_text(encoding='utf-8')
if 'html.js-posters .poster-btn:hover::after' not in css:
    failures.append('posters.css: JS-free fallback preview is not disabled once JS is live')
if '.poster-btn[style*="--poster"]:hover::after' not in css:
    failures.append('posters.css: JS-free fallback preview rule is missing')

if failures:
    print('LOAD-ORDER GUARDRAIL FAILED')
    for f in failures:
        print(' -', f)
    sys.exit(1)

print(f'OK: load order, boot guard and CSS fallback verified across {len(HTML)} pages')
