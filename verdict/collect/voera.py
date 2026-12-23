"""Voera (Hongik): an imweb forum drawn by JavaScript, about 13 pages, newest first, so a browser reads lists and posts.

    uv run python -m verdict.collect.voera [--limit N] [--full]
"""
from __future__ import annotations

import re
import time

from verdict.collect import manifest
from verdict.collect.pdfs import DELAY_SECONDS, USER_AGENT, build_sha_index, download_pdf, held, options, print_totals

BASE = "https://www.voera.co.kr"
LIST = BASE + "/Research"
MAX_PAGES = 20  # safety ceiling; about 13 exist
AGAIN = (0, 10, 30)  # seconds before each try at the list: 4 of 18 runs in December 2026 got a short page without posts
REFUSED = (401, 403, 429)  # the site says no: not asked again
FORUM_ID_RE = re.compile(r"/forum/view/([0-9]+)")
PDF_RE = re.compile(r'href="((?:https?:)?//storage\.googleapis\.com/cr-resource/forum/[^"]+\.pdf)"')
DATE_META_RE = re.compile(r'<meta[^>]+name="date"[^>]+content="([^"]+)"', re.IGNORECASE)
TITLE_META_RE = re.compile(r'<meta[^>]+name="title"[^>]+content="([^"]+)"', re.IGNORECASE)
PUBLISHED_RE = re.compile(r'property="article:published_time"[^>]+content="([^"]+)"')
RATING_RE = re.compile(r"\[(BUY|HOLD|SELL|REDUCE|NEUTRAL|TRADING BUY)[^\]]*\]", re.IGNORECASE)
TARGET_RE = re.compile(r"TP\s*:\s*([0-9,]+)\s*원")


def parse_detail(post_id: str, text: str) -> dict | None:
    """A rendered post as an entry; its title carries the rating and the target: [BUY] company TP: N원."""
    url = f"{BASE}/forum/view/{post_id}"
    pdf = PDF_RE.search(text)
    if not pdf:
        print(f"  ! no PDF on post {post_id}: {url}", flush=True)
        return None
    named = TITLE_META_RE.search(text)
    title = named.group(1).strip() if named else ""
    rating, target = RATING_RE.search(title), TARGET_RE.search(title)
    dated = DATE_META_RE.search(text)
    day = dated.group(1)[:10] if dated else ""
    if not re.match(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", day):
        published = PUBLISHED_RE.search(text)
        day = published.group(1)[:10] if published else None
    return {
        "school": "voera",
        "source_id": f"voera-{post_id}",
        "title": title,
        "rating_hint": rating.group(1).upper() if rating else None,
        "tp_hint": target.group(1).replace(",", "") if target else None,
        "page_url": url,
        "pdf_url": f"https:{pdf.group(1)}" if pdf.group(1).startswith("//") else pdf.group(1),
        "published_hint": day,
    }


def open_list(page) -> None:
    for wait in AGAIN:
        time.sleep(wait)
        answer = page.goto(LIST, wait_until="networkidle", timeout=60_000)  # the next request waits DELAY_SECONDS
        if FORUM_ID_RE.search(page.content()):
            return
        print(f"  no posts on the list: HTTP {answer.status}, {page.title()!r}", flush=True)
        if answer.status in REFUSED:
            break
    raise RuntimeError("the Voera forum lists no posts: the site is down, has changed or refuses")


def list_posts(page, known_ids: set[str], full: bool) -> list[str]:
    """Post ids by pressing the list's page buttons. Unless `full`, stops after a page whose posts are all known."""
    found: dict[str, None] = {}
    open_list(page)
    for number in range(1, MAX_PAGES + 1):
        ids = dict.fromkeys(FORUM_ID_RE.findall(page.content()))
        fresh = [post for post in ids if post not in found]
        found.update(dict.fromkeys(fresh))
        print(f"  voera list page {number}: +{len(fresh)} posts (total {len(found)})", flush=True)
        if not full and ids and all(f"voera-{post}" in known_ids for post in ids):
            print(f"  page {number}: all entries already in manifest — stopping early (use --full to walk all pages)", flush=True)
            break
        try:
            button = page.locator(f'li.tpl-forum-page[data-page-num="{number + 1}"]').first
            if not button.is_visible(timeout=2000):
                print("  no more pages", flush=True)
                break
            button.click(timeout=5000)
            time.sleep(DELAY_SECONDS)
            page.wait_for_load_state("networkidle", timeout=15_000)
            time.sleep(1.0)
        except Exception as exc:  # noqa: BLE001 - what was listed so far is still worth collecting
            print(f"  pagination stop at page {number}: {exc}", flush=True)
            break
    return list(found)


def collect_voera(limit: int | None, full: bool) -> None:
    from playwright.sync_api import sync_playwright

    rows = manifest.load()
    known = {row["pdf_url"]: row for row in rows}
    by_id: dict[str, dict] = {}
    for row in rows:
        by_id.setdefault(row["source_id"], row)
    by_hash = build_sha_index(rows)
    print(f"  manifest: {len(rows)} entries, sha_index: {len(by_hash)} PDFs", flush=True)
    new = skipped = failed = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=USER_AGENT, viewport={"width": 1440, "height": 2200})
        print("  phase 1: collecting post IDs via Playwright ...", flush=True)
        posts = list_posts(page, set(by_id), full)[:limit]
        print(f"  discovered {len(posts)} post IDs total", flush=True)
        print("  phase 2: fetching details and downloading PDFs ...", flush=True)
        for post in posts:
            if held(by_id.get(f"voera-{post}")):
                skipped += 1
                continue
            try:
                page.goto(f"{BASE}/forum/view/{post}", wait_until="networkidle", timeout=60_000)
                time.sleep(DELAY_SECONDS)
                text = page.content()
            except Exception as exc:  # noqa: BLE001 - one post that does not open must not cost the others
                print(f"  ! detail {post} nav failed: {exc}", flush=True)
                failed += 1
                continue
            entry = parse_detail(post, text)
            if entry is None:
                failed += 1
                continue
            download_pdf(entry, rows, known, by_hash)
            if entry.get("error"):
                failed += 1
            else:
                new += 1
        browser.close()
    print(f"  voera collection done: {new} processed, {skipped} skipped, {failed} errors", flush=True)


def main() -> int:
    args = options(__doc__).parse_args()
    print("== collecting voera ==", flush=True)
    collect_voera(limit=args.limit, full=args.full)
    print_totals("voera")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
