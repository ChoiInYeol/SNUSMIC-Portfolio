"""SMIC (Seoul National University): the WordPress API of snusmic.com, ten posts a page, newest first, one PDF link in each.

    uv run python -m verdict.collect.smic [--limit N] [--full]
"""
from __future__ import annotations

import html
import re
import sys
from datetime import datetime
from urllib.parse import urljoin

import requests

from verdict.collect import manifest
from verdict.collect.pdfs import USER_AGENT, build_sha_index, download_pdf, held, options, polite_get, print_totals, session

BASE = "http://snusmic.com"
API = f"{BASE}/wp-json/wp/v2/posts"
PER_PAGE = 10
MAX_PAGES = 100  # safety ceiling; about 80 exist
PDF_RE = re.compile(r'href=["\']([^"\']*\.pdf)["\']')


def extract_pdf_url(content_html: str) -> str | None:
    for link in PDF_RE.findall(html.unescape(content_html)):
        if link.startswith("http"):
            return link
        if link.startswith("/"):
            return urljoin(BASE, link)
    return None


def fetch_posts_page(page: int) -> tuple[list[dict], int]:
    """(posts, number of pages). A page that is not the JSON it should be is asked for three times, then fails the run."""
    for attempt in range(3):
        resp = None
        try:
            params = {"per_page": PER_PAGE, "page": page, "_fields": "id,date,title,link,content"}
            resp = polite_get(API, headers={"Accept": "application/json"}, params=params)
            if attempt == 0 and "cupid.js" in getattr(resp, "text", ""):
                print("  browser verification page detected; opening the source in Chromium", flush=True)
                establish_browser_session(requests.Request("GET", API, params=params).prepare().url)
                resp = polite_get(API, headers={"Accept": "application/json"}, params=params)
            resp.raise_for_status()
            posts = resp.json()
            total_pages = int(resp.headers.get("X-WP-TotalPages", 1))
            if not isinstance(posts, list) or (page == 1 and not posts) or total_pages < 1:
                raise ValueError("invalid/empty SMIC WordPress page")
            for post in posts:
                if not isinstance(post, dict) or type(post.get("id")) is not int or \
                        not isinstance(post.get("date"), str) or not isinstance(post.get("link"), str) or \
                        not isinstance(post.get("title"), dict) or not isinstance(post["title"].get("rendered"), str) or \
                        not isinstance(post.get("content"), dict) or not isinstance(post["content"].get("rendered"), str):
                    raise ValueError("invalid SMIC post fields")
                datetime.fromisoformat(post["date"])
            return posts, total_pages
        except (requests.RequestException, ValueError) as exc:
            status = getattr(resp, "status_code", "unavailable")
            mime = getattr(resp, "headers", {}).get("Content-Type", "unknown")
            snippet = re.sub(r"\s+", " ", getattr(resp, "text", "")[:180])
            print(f"  ! SMIC response: HTTP {status}, {mime}, {type(exc).__name__}: {snippet}", flush=True)
            if attempt == 2:
                raise requests.RequestException(f"SMIC page {page} unavailable after 3 attempts") from exc
            print(f"  ! page {page}: invalid/unavailable response, retrying ({attempt + 1}/3)", flush=True)
    raise AssertionError("unreachable")


def establish_browser_session(url: str) -> None:
    """Let the source's normal JavaScript page establish its cookies, then reuse that session."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent=USER_AGENT)
        page = context.new_page()
        page.goto(url, wait_until="networkidle", timeout=60_000)
        page.wait_for_function("!document.querySelector('script[src*=\"cupid.js\"]')", timeout=30_000)
        for cookie in context.cookies(BASE):
            session.cookies.set(cookie["name"], cookie["value"], domain=cookie["domain"], path=cookie["path"])
        browser.close()


def entry_of(post: dict) -> dict | None:
    pdf_url = extract_pdf_url(post["content"]["rendered"])
    if not pdf_url:
        return None
    return {"school": "smic", "source_id": f"smic-{post['id']}", "title": html.unescape(post["title"]["rendered"]).strip(),
            "page_url": post["link"], "pdf_url": pdf_url, "published_hint": post["date"][:10]}


def collect_smic(limit: int | None, full: bool) -> None:
    """Reads the pages in order and downloads as it goes. Unless `full`, stops after a page whose PDFs are all in the manifest."""
    rows = manifest.load()
    known = {row["pdf_url"]: row for row in rows}
    by_hash = build_sha_index(rows)
    print(f"  manifest: {len(rows)} entries, sha_index: {len(by_hash)} PDFs", flush=True)
    total_pages = MAX_PAGES
    new = skipped = failed = 0
    for page in range(1, MAX_PAGES + 1):
        if page > total_pages or (limit is not None and new + skipped >= limit):
            break
        print(f"  fetching page {page}/{total_pages} ...", flush=True)
        try:
            posts, total_pages = fetch_posts_page(page)
        except requests.RequestException as exc:
            raise RuntimeError(f"SMIC collection incomplete: {exc}") from exc
        if not posts:
            print(f"  page {page}: empty — done", flush=True)
            break
        entries = [entry for post in posts if (entry := entry_of(post))]
        unknown = sum(1 for entry in entries if entry["pdf_url"] not in known)
        print(f"  page {page}: {len(entries)} posts ({unknown} new)", flush=True)
        for entry in entries:
            if limit is not None and new + skipped >= limit:
                break
            if held(known.get(entry["pdf_url"])):
                skipped += 1
                continue
            download_pdf(entry, rows, known, by_hash)
            if entry.get("error"):
                failed += 1
            else:
                new += 1
        if not full and not unknown:
            print(f"  page {page}: all entries already in manifest — stopping early (use --full to walk all pages)", flush=True)
            break
    print(f"  smic collection done: {new} processed, {skipped} skipped (already in manifest), {failed} errors", flush=True)
    if failed:
        raise RuntimeError(f"SMIC collection incomplete: {failed} PDF download failures")


def main() -> int:
    args = options(__doc__).parse_args()
    print("== collecting smic ==", flush=True)
    try:
        collect_smic(limit=args.limit, full=args.full)
    except (requests.RequestException, RuntimeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr, flush=True)
        return 1
    print_totals("smic")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
