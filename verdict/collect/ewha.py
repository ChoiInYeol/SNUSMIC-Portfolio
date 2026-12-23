"""EIA (Ewha): an imweb board rendered by its server, about ten pages, newest first; titles start with [YYMMDD].

    uv run python -m verdict.collect.ewha [--limit N] [--full]
"""
from __future__ import annotations

import html
import re
from urllib.parse import unquote

import requests

from verdict.collect import manifest
from verdict.collect.pdfs import build_sha_index, download_pdf, held, options, polite_get, print_totals

BASE = "https://ewhainvest.com"
LIST = BASE + "/research"
MAX_PAGES = 20  # safety ceiling; about 10 exist
DATE_BRACKET_RE = re.compile(r"\[(\d{6}|\d{8})\]")
POST_ID_RE = re.compile(r"bmode=view.*?idx=([0-9]+)")
DOWNLOAD_RE = re.compile(r"post_file_download\.cm\?c=([^\"'<\s&]+)")
PDF_NAME_RE = re.compile(r'<p class="tit">([^<]+\.pdf)</p>', re.IGNORECASE)


def parse_date_hint(title: str) -> str | None:
    """[YYMMDD] or [YYYYMMDD] in the title."""
    bracket = DATE_BRACKET_RE.search(title)
    if not bracket:
        return None
    raw = bracket.group(1)
    if len(raw) == 6:
        raw = f"20{raw}"
    return f"{raw[:4]}-{raw[4:6]}-{raw[6:]}"


def fetch_listing_page(page: int) -> list[str]:
    """A page that cannot be read fails the run: an empty one would pass for the end of the board."""
    resp = polite_get(LIST if page == 1 else f"{LIST}?page={page}")
    resp.raise_for_status()
    posts = list(dict.fromkeys(POST_ID_RE.findall(html.unescape(resp.text))))
    if page == 1 and not posts:
        raise RuntimeError("the EIA board lists no posts: the site is down or has changed")
    return posts


def fetch_detail(post_id: str) -> dict | None:
    """The post as an entry, with its first attachment as the PDF."""
    url = f"{LIST}?bmode=view&idx={post_id}&t=board"
    try:
        resp = polite_get(url)
        resp.raise_for_status()
    except requests.RequestException as exc:
        print(f"  ! detail {post_id} failed: {exc}", flush=True)
        return None
    text = html.unescape(resp.text)
    download = DOWNLOAD_RE.search(text)
    if not download:
        print(f"  ! no download link on post {post_id}", flush=True)
        return None
    page_title = re.search(r"<title>([^<]+)</title>", text)
    title = re.sub(r"\s*:\s*이화여자대학교.*$", "", page_title.group(1).strip() if page_title else "").strip()
    name = PDF_NAME_RE.search(text)
    ticker = re.search(r"\(([0-9A-Z]{5,6})\)", title)
    return {
        "school": "ewha",
        "source_id": f"ewha-{post_id}",
        "title": title or (name.group(1).replace(".pdf", "") if name else ""),
        "company_hint": ticker.group(1) if ticker else None,
        "page_url": url,
        "pdf_url": f"{BASE}/post_file_download.cm?c={unquote(download.group(1))}",
        "published_hint": parse_date_hint(title),
    }


def collect_ewha(limit: int | None, full: bool) -> None:
    """Reads the pages in order and downloads as it goes. Unless `full`, stops after a page whose posts are all in the manifest."""
    rows = manifest.load()
    known = {row["pdf_url"]: row for row in rows}
    by_id: dict[str, dict] = {}
    for row in rows:  # a post's link can change, which leaves it two rows: the first one counts
        by_id.setdefault(row["source_id"], row)
    by_hash = build_sha_index(rows)
    print(f"  manifest: {len(rows)} entries, sha_index: {len(by_hash)} PDFs", flush=True)
    new = skipped = failed = 0
    for page in range(1, MAX_PAGES + 1):
        if limit is not None and new + skipped >= limit:
            break
        print(f"  fetching listing page {page} ...", flush=True)
        posts = fetch_listing_page(page)
        if not posts:
            print(f"  page {page}: empty — done", flush=True)
            break
        unknown = sum(1 for post in posts if f"ewha-{post}" not in by_id)
        print(f"  page {page}: {len(posts)} posts ({unknown} new)", flush=True)
        for post in posts:
            if limit is not None and new + skipped >= limit:
                break
            if held(by_id.get(f"ewha-{post}")):
                skipped += 1
                continue
            entry = fetch_detail(post)
            if entry is None:
                failed += 1
                continue
            download_pdf(entry, rows, known, by_hash)
            by_id.setdefault(entry["source_id"], known[entry["pdf_url"]])
            if entry.get("error"):
                failed += 1
            else:
                new += 1
        if not full and not unknown:
            print(f"  page {page}: all entries already in manifest — stopping early (use --full to walk all pages)", flush=True)
            break
    print(f"  ewha collection done: {new} processed, {skipped} skipped, {failed} errors", flush=True)


def main() -> int:
    args = options(__doc__).parse_args()
    print("== collecting ewha ==", flush=True)
    collect_ewha(limit=args.limit, full=args.full)
    print_totals("ewha")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
