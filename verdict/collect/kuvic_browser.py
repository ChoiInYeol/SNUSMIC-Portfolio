"""KUVIC's whole list through a browser: Wix turns its pages in JavaScript only, so the page buttons are pressed one by one.

Writes what each report's item says to data/bronze/reports/kuvic_items.json; `python -m verdict.collect.kuvic --items`
downloads the PDFs from there.

    uv run python -m verdict.collect.kuvic_browser [--full]
"""
from __future__ import annotations

import argparse
import json
import time

from playwright.sync_api import sync_playwright

from verdict import lake
from verdict.collect import manifest
from verdict.collect.kuvic import parse_page
from verdict.collect.pdfs import DELAY_SECONDS, USER_AGENT, finished
from verdict.files import replace_atomic

URL = "https://www.kuvic.com/research"
MAX_PAGES = 40


def goto_next_page(page, next_number: int) -> bool:
    """Press the page's number, or the next arrow."""
    for locator in (
        page.get_by_text(str(next_number), exact=True),
        page.locator('[aria-label="Next Page"], [aria-label="next page"]'),
    ):
        try:
            target = locator.first
            if target.is_visible(timeout=1500):
                target.click(timeout=4000)
                return True
        except Exception:  # noqa: BLE001 - try the other one
            continue
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="Walk all listing pages; default stops at fully transcribed pages")
    args = parser.parse_args()
    known = finished(manifest.load(), "pdf_url")
    previous = json.loads(lake.BRONZE_KUVIC_ITEMS.read_text(encoding="utf-8")) if lake.BRONZE_KUVIC_ITEMS.exists() else []
    collected: dict[str, dict] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=USER_AGENT, viewport={"width": 1440, "height": 2200})
        page.goto(URL, wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_selector('div[role="listitem"]', timeout=30_000)
        for number in range(1, MAX_PAGES + 1):
            if number > 1:
                time.sleep(DELAY_SECONDS)  # the first page is already rendered (wait_for_selector)
            before = len(collected)
            items = parse_page(page.content(), URL)
            for item in items:
                collected.setdefault(item["pdf_url"], item)
            print(f"page {number}: +{len(collected) - before} (total {len(collected)})", flush=True)
            if not args.full and items and all(item["pdf_url"] in known for item in items):
                print("page already transcribed; incremental collection complete", flush=True)
                break
            if not goto_next_page(page, number + 1):
                print("no next page control — done", flush=True)
                break
            time.sleep(1.0)  # the list redraws after the click
        browser.close()

    # Preserve previously observed Bronze rows; a short incremental scan is not a replacement snapshot.
    urls = {row["pdf_url"] for row in previous}
    merged = previous + [row for url, row in collected.items() if url not in urls]
    replace_atomic(lake.BRONZE_KUVIC_ITEMS, lambda fh: json.dump(merged, fh, ensure_ascii=False, indent=2))
    print(f"saved {len(merged)} items ({len(merged)-len(previous)} new) -> {lake.rel(lake.BRONZE_KUVIC_ITEMS)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
