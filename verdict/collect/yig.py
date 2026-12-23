"""YIG (Yonsei): a listing that names the newest post, and one page per report.

    uv run python -m verdict.collect.yig [--limit N] [--full]
"""
from __future__ import annotations

import html
import re

import requests

from verdict.collect.pdfs import finished, options, polite_get, run

BASE = "https://yig.yonsei.ac.kr"
# Since 2026-06 the site serves each report at /research/{id}/{slug}.pdf; /research/{id} redirects to the slug.
# Older posts also carried a Google Storage link, which is still accepted.
POST_RE = re.compile(r"/research/(\d+)/([a-z0-9][a-z0-9-]*)")
STORAGE_RE = re.compile(r"https://storage\.googleapis\.com/yighub/research-report-files/[^\"\\]+?\.pdf")
SLUG_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})$")


def yig_latest_id() -> int:
    """Newest post id on the listing page (newest first); the ids below it are walked one by one."""
    resp = polite_get(f"{BASE}/research")
    resp.raise_for_status()
    ids = [int(i) for i, _ in POST_RE.findall(resp.text)]
    if not ids:
        raise RuntimeError("YIG listing has no /research/{id}/{slug} links; the site changed again")
    return max(ids)


def page_title(text: str) -> str | None:
    match = re.search(r"<title>([^<]+)</title>", text)
    return html.unescape(match.group(1)).strip() if match else None


def collect_yig(limit: int | None, known_ids: set[str] | None = None) -> list[dict]:
    """known_ids: source_ids whose file is already in the manifest. Posts get rising ids, so an incremental
    run walks down only to the newest known post: the ids below it that never had a file (deleted posts that
    answer 404) were asked for again every day at the polite pace, 15s a run. --full passes None and walks
    every post."""
    entries: list[dict] = []
    known_numbers = [int(s[4:]) for s in known_ids or () if s.startswith("yig-") and s[4:].isdigit()]
    floor = max(known_numbers, default=0)
    for rid in range(yig_latest_id(), floor, -1):
        if limit and len(entries) >= limit:
            break
        url = f"{BASE}/research/{rid}"
        try:
            resp = polite_get(url)
        except requests.RequestException as exc:
            print(f"  ! {url}: {exc}", flush=True)
            continue
        if resp.status_code != 200:
            continue
        page = resp.url.split("?", 1)[0].rstrip("/")
        slug = POST_RE.search(page)
        storage = STORAGE_RE.search(resp.text)
        if slug:
            pdf_url = f"{page}.pdf"
            date = SLUG_DATE_RE.search(slug.group(2))
            hint = date.group(1) if date else None
        elif storage:
            pdf_url = storage.group(0)
            stamp = re.search(r"research-report-files/(\d{8})_", pdf_url)  # upload stamp, e.g. 20260607_225843_064
            hint = f"{stamp.group(1)[:4]}-{stamp.group(1)[4:6]}-{stamp.group(1)[6:]}" if stamp else None
        else:
            continue
        entries.append({"school": "yig", "source_id": f"yig-{rid}", "title": page_title(resp.text).removesuffix(" | YIG Research"),
                        "page_url": page, "pdf_url": pdf_url, "published_hint": hint})
        print(f"  found yig/{rid}: {pdf_url.rsplit('/', 1)[-1]}", flush=True)
    return entries


def main() -> int:
    args = options(__doc__).parse_args()
    return run("yig", lambda rows: collect_yig(args.limit, None if args.full else finished(rows, "source_id")))


if __name__ == "__main__":
    raise SystemExit(main())
