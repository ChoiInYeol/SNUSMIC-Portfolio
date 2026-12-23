"""KUVIC (Korea University): a Wix page whose server ignores ?page=N, so a plain request sees only the newest reports.

    uv run python -m verdict.collect.kuvic [--limit N] [--full]    # the newest page
    uv run python -m verdict.collect.kuvic --items                 # every report kuvic_browser.py listed
"""
from __future__ import annotations

import json
import re

from verdict import lake
from verdict.collect.pdfs import finished, options, polite_get, run

MAX_PAGES = 30
DATE_RE = re.compile(r"(20\d{2})[.\-/]\s?(\d{1,2})[.\-/]\s?(\d{1,2})")


def parse_page(text: str, page_url: str) -> list[dict]:
    from bs4 import BeautifulSoup

    items = BeautifulSoup(text, "html.parser").select('div[role="listitem"]')
    return [entry for item in items if (entry := parse_item(item, page_url))]


def parse_item(item, page_url: str) -> dict | None:
    """One item of the page's list: company, title, team, date and PDF."""
    link = item.select_one('a[href*="_files/ugd"]')
    if not link or not link["href"].lower().endswith(".pdf"):
        return None
    texts = []
    for node in item.select('[data-testid="richTextElement"]'):
        text = re.sub(r"\s+", " ", node.get_text(" ", strip=True).replace("\xa0", " ")).strip()
        if text:
            texts.append(text)

    def value_after(label: str) -> str | None:
        for i, text in enumerate(texts):
            if text.replace(" ", "") == label and i + 1 < len(texts):
                return texts[i + 1]
        return None

    company = texts[0] if texts else None
    title = value_after("제목")
    date = DATE_RE.search(value_after("작성일") or "")
    return {
        "school": "kuvic",
        "source_id": f"kuvic-{link['href'].rsplit('/', 1)[-1].removesuffix('.pdf')}",
        "title": " - ".join(t for t in (company, title) if t) or None,
        "company_hint": company,
        "author_hint": value_after("작성자"),
        "page_url": page_url,
        "pdf_url": link["href"],
        "published_hint": f"{date.group(1)}-{int(date.group(2)):02d}-{int(date.group(3)):02d}" if date else None,
    }


def collect_kuvic(limit: int | None, known_urls: set[str] | None = None) -> list[dict]:
    """known_urls: PDFs already collected and transcribed. The listing is newest first, so an incremental
    run stops after a page that holds nothing else (the next page cost a 2.5s pause every day). A page that cannot be
    read fails the run: stopping there would pass for the end of the list."""
    entries: list[dict] = []
    seen: set[str] = set()
    for page in range(1, MAX_PAGES + 1):
        if limit and len(entries) >= limit:
            break
        url = f"https://www.kuvic.com/research?page={page}"
        on_page = parse_page(polite_get(url).text, url)
        if page == 1 and not on_page:
            raise RuntimeError("the KUVIC page lists no reports: the site is down or has changed")
        fresh = 0
        for entry in on_page:
            if entry["pdf_url"] not in seen:
                seen.add(entry["pdf_url"])
                entries.append(entry)
                fresh += 1
        if fresh == 0:
            break
        print(f"  kuvic page {page}: +{fresh} reports", flush=True)
        if known_urls is not None and all(entry["pdf_url"] in known_urls for entry in on_page):
            print(f"  page {page}: all entries already transcribed — stopping early (use --full to walk all pages)", flush=True)
            break
    return entries[:limit] if limit else entries


def collect_kuvic_items(limit: int | None) -> list[dict]:
    path = lake.BRONZE_KUVIC_ITEMS
    if not path.exists():
        print("  ! kuvic_items.json 없음 — python -m verdict.collect.kuvic_browser 먼저 실행", flush=True)
        return []
    items = json.loads(path.read_text(encoding="utf-8"))
    return items[:limit] if limit else items


def main() -> int:
    parser = options(__doc__)
    parser.add_argument("--items", action="store_true", help="브라우저가 모은 목록(kuvic_items.json)의 PDF를 받는다")
    args = parser.parse_args()
    if args.items:
        return run("kuvic-items", lambda rows: collect_kuvic_items(args.limit))
    return run("kuvic", lambda rows: collect_kuvic(args.limit, None if args.full else finished(rows, "pdf_url")))


if __name__ == "__main__":
    raise SystemExit(main())
