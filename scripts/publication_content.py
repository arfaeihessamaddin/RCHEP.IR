"""Generate publication cards, counts and the public JSON from yearly sources."""

import json
from collections import Counter
from html import escape
from string import Template

PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
TOPICS = {
    "theory": ("badge-purple", "فیزیک ذرات نظری و ریسمان", "Theoretical HEP & Strings"),
    "cosmology": ("badge-green", "کیهان‌شناسی و اخترفیزیک", "Cosmology & Astrophysics"),
    "gravity": ("badge-blue", "گرانش و سیاهچاله‌ها", "Gravity & Black Holes"),
}


def read_publications(root):
    records = [
        dict(paper, year=source.stem)
        for source in sorted((root / "site/publications").glob("[0-9][0-9][0-9][0-9].json"))
        for paper in json.loads(source.read_text(encoding="utf-8"))
    ]
    if len({paper["id"] for paper in records}) != len(records):
        raise ValueError("Duplicate publication ID")
    return sorted(records, key=lambda paper: paper["id"])


def arxiv_url(arxiv):
    return f"https://arxiv.org/abs/{arxiv}" if arxiv else ""


def publication_card(template, paper):
    badge, label_fa, label_en = TOPICS[paper["category"]]
    arxiv = escape(paper.get("arxiv", ""))
    journal = escape(paper.get("journal", ""))
    keywords = escape(paper.get("keywords", ""))
    return template.substitute(
        id=paper["id"], year=paper["year"], category=paper["category"],
        title=escape(paper["title"]), authors=escape(paper["authors"]),
        badge=badge, label_fa=label_fa, label_en=escape(label_en),
        keywords=f' data-keywords="{keywords}"' if keywords else "",
        journal=(
            '    <div style="color: var(--text-muted); font-size: 0.88rem; margin-top: 3px;">'
            f'📖 {journal}</div>\n'
        ) if journal and not paper.get("hide_journal") else "",
        arxiv=(
            f'      <a href="{arxiv_url(arxiv)}" target="_blank" rel="noopener" class="text-link">📄 arXiv: {arxiv} ↗</a>\n'
        ) if arxiv else "",
    ).rstrip()


def publication_sections(root, records):
    templates = root / "templates"
    full_card = Template((templates / "publication-card.html").read_text(encoding="utf-8"))
    featured_card = Template((templates / "featured-publication.html").read_text(encoding="utf-8"))
    by_id = {paper["id"]: paper for paper in records}
    featured = []
    featured_path = root / "site/publications/featured.json"
    for selection in json.loads(featured_path.read_text(encoding="utf-8")):
        paper = by_id[selection["id"]]
        arxiv = escape(paper["arxiv"])
        featured.append(featured_card.substitute(
            title=escape(paper["title"]), authors=escape(paper["authors"]),
            badge=escape(selection["badge"]), topic=escape(selection["topic"]),
            journal=escape(paper.get("journal", "")), arxiv=arxiv, url=arxiv_url(arxiv),
        ).rstrip())
    return {
        "publications": "\n\n".join(publication_card(full_card, paper) for paper in records),
        "featured-publications": "\n\n".join(featured),
        "publication-years": "\n".join(year_filters(records)),
    }


def year_filters(records):
    for year, count in sorted(Counter(paper["year"] for paper in records).items(), reverse=True):
        label = f"سال {year} ({count})".translate(PERSIAN_DIGITS)
        yield f'<button class="tab-btn" data-year="{year}" data-fa="{label}" data-en="{year} ({count})">{label}</button>'


def public_json(records):
    exported = []
    for paper in records:
        arxiv = paper.get("arxiv", "")
        exported.append(dict(
            id=paper["id"], title=paper["title"].replace(r"$T\bar{T}$", "TT̄"),
            authors=paper["authors"], journal=paper.get("journal", ""),
            arxiv=f"arXiv: {arxiv}" if arxiv else "", arxiv_url=arxiv_url(arxiv), year=paper["year"],
        ))
    return json.dumps(exported, ensure_ascii=False, indent=2) + "\n"
