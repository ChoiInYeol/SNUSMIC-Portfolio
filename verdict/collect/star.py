"""STAR (Sungkyunkwan): a board of posts, newest first, each with its attachments.

    uv run python -m verdict.collect.star [--limit N] [--full]
"""
from __future__ import annotations

import html
import re
from urllib.parse import parse_qs, unquote, unquote_to_bytes, urljoin, urlparse

import requests

from verdict.collect.pdfs import finished, options, polite_get, run

BASE = "http://starskku.com"
VIEW_RE = re.compile(r"board_view\?code=research&(?:amp;)?no=(\d+)")
FILE_RE = re.compile(r"/fileRequest/download\?file=[^\"'\s]+")
MAX_PAGES = 60


def smart_unquote(value: str) -> str:
    """Percent-encoded UTF-8, or the cp949 of the site's older posts."""
    raw = unquote_to_bytes(value)
    for encoding in ("utf-8", "cp949"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return unquote(value, errors="replace")


def new_posts(known_ids: set[str] | None) -> list[int]:
    """Posts not in `known_ids`. The board is newest first, so a page with none ends an incremental run's walk. A page that
    cannot be read fails the run: stopping there would pass for the end of the board."""
    posts: list[int] = []
    seen: set[int] = set()
    for page in range(1, MAX_PAGES + 1):
        listing = polite_get(f"{BASE}/board/board_list?code=research&per_page={page}")  # CodeIgniter calls the page number per_page
        ids = [int(n) for n in VIEW_RE.findall(listing.text)]
        fresh = [n for n in ids if n not in seen]
        if not fresh:
            break
        seen.update(fresh)
        posts.extend(n for n in fresh if not (known_ids and f"star-{n}" in known_ids))
        print(f"  star list page {page}: +{len(fresh)} posts", flush=True)
        if known_ids and all(f"star-{n}" in known_ids for n in ids):
            break
    if not seen:
        raise RuntimeError("the STAR board lists no posts: the site is down or has changed")
    return posts


def collect_star(limit: int | None, known_ids: set[str] | None = None) -> list[dict]:
    """known_ids: source_ids that need no visit; None (--full) opens every post."""
    entries: list[dict] = []
    for no in new_posts(known_ids):
        if limit and len(entries) >= limit:
            break
        url = f"{BASE}/board/board_view?code=research&no={no}"
        try:
            resp = polite_get(url)
        except requests.RequestException as exc:
            print(f"  ! {url}: {exc}", flush=True)
            continue
        for raw in FILE_RE.findall(html.unescape(resp.text)):
            query = parse_qs(urlparse(raw).query)
            save_name = smart_unquote(query.get("save", [""])[0])
            if not save_name.lower().endswith(".pdf"):
                continue
            stamp = re.search(r"/(\d{4})(\d{2})(\d{2})\d*_", unquote(query.get("file", [""])[0]))
            entries.append({"school": "star", "source_id": f"star-{no}", "title": save_name[:-4], "page_url": url,
                            "pdf_url": urljoin(BASE, raw), "published_hint": "-".join(stamp.groups()) if stamp else None})
            print(f"  found star/{no}: {save_name}", flush=True)
    return entries


def main() -> int:
    args = options(__doc__).parse_args()
    return run("star", lambda rows: collect_star(args.limit, None if args.full else finished(rows, "source_id")))


if __name__ == "__main__":
    raise SystemExit(main())
