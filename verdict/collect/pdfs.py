"""What every collector shares: polite requests, and each PDF downloaded once and recorded as it arrives.

A collector describes a report as an entry: school, source_id, title, page_url, pdf_url, published_hint, and what else its
site tells. The manifest keeps the entry with the file's place and hash. A failed download is recorded with its error, does
not stop the run, and is asked for again the next time.
"""
from __future__ import annotations

import argparse
import hashlib
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import requests

from verdict import lake
from verdict.collect import manifest
from verdict.collect.manifest import slugify, transcription_complete

DELAY_SECONDS = 2.5  # between two requests to a club's server
MAX_PDF_BYTES = 120 * 1024 * 1024
# A plain browser's name: some hosts answer 403 to anything that calls itself "compatible".
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
METADATA = ("title", "published_hint", "page_url", "source_id", "company_hint", "author_hint", "rating_hint", "tp_hint")

session = requests.Session()
session.headers["User-Agent"] = USER_AGENT
_last_request = 0.0


def polite_get(url: str, **kwargs) -> requests.Response:
    """GET, at least DELAY_SECONDS after the one before."""
    global _last_request
    wait = DELAY_SECONDS - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    _last_request = time.monotonic()
    kwargs.setdefault("timeout", 60)
    return session.get(requests.utils.requote_uri(url), **kwargs)


def held(row: dict | None) -> bool:
    """The PDF is on this disk, or its transcript is committed and nothing needs the PDF again (a CI runner holds none)."""
    if row is None:
        return False
    return bool(row.get("file") and lake.resolve_data_path(row["file"]).exists()) or transcription_complete(row)


def finished(rows: list[dict], key: str) -> set[str]:
    """`key` of every report whose transcript is committed: an incremental run leaves their pages alone. A PDF is not enough:
    it is not in git, so a report passed over before it was transcribed would be lost on the next runner."""
    return {row[key] for row in rows if row.get(key) and transcription_complete(row)}


def build_sha_index(rows: list[dict]) -> dict[str, Path]:
    """The PDFs on this disk by their hash: the same file under a second address is recorded, not stored twice."""
    return {row["sha256"]: path for row in rows if row.get("sha256") and row.get("file")
            and (path := lake.resolve_data_path(row["file"])).exists()}


def download_pdf(entry: dict, rows: list[dict], known: dict[str, dict], by_hash: dict[str, Path]) -> None:
    """Fetch the entry's PDF unless it is held, and record what came of it in the manifest. `known` is `rows` by pdf_url."""
    url = entry["pdf_url"]
    existing = known.get(url)
    if held(existing):
        news = {key: entry[key] for key in METADATA if entry.get(key) and existing.get(key) != entry[key]}
        if news:
            existing.update(news)
            manifest.save(rows, {existing["school"]})
        return

    def record(**result) -> None:
        entry.update(result)
        if existing is not None:
            existing.update(entry)
        else:
            rows.append(entry)
            known[url] = entry
        manifest.save(rows, {entry["school"]})

    try:
        resp = polite_get(url)
        resp.raise_for_status()
    except requests.RequestException as exc:
        print(f"  ! download failed: {url} ({exc})", flush=True)
        return record(file=None, sha256=None, error=str(exc))
    body = resp.content
    if len(body) > MAX_PDF_BYTES or not body.startswith(b"%PDF"):
        print(f"  ! not a pdf or too large ({len(body)} bytes): {url}", flush=True)
        return record(file=None, sha256=None, error=f"invalid body ({len(body)} bytes)")

    sha = hashlib.sha256(body).hexdigest()
    arrived = {"sha256": sha, "size": len(body), "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "error": None}
    if sha in by_hash:
        file = lake.rel(by_hash[sha])
        print(f"  = already exists (SHA match): {file}", flush=True)
        return record(file=file, **arrived, note="sha256_dedup")

    folder = lake.BRONZE_PDFS / entry["school"]
    folder.mkdir(parents=True, exist_ok=True)
    day = (entry.get("published_hint") or "undated")[:10].replace(".", "-")
    name = slugify(f"{day}_{entry.get('title') or entry['source_id']}")
    if (folder / f"{name}.pdf").exists():  # another report of that day has this title
        name = slugify(f"{day}_{entry['source_id']}")
    target = folder / f"{name}.pdf"
    target.write_bytes(body)
    by_hash[sha] = target
    record(file=lake.rel(target), **arrived)
    print(f"  + {entry['school']}/{target.name} ({len(body) // 1024} KB)", flush=True)


# ── The collectors' commands ──────────────────────────────────────────────────

def options(about: str) -> argparse.ArgumentParser:
    """What every collector accepts; `va collect --full` passes --full to all of them."""
    parser = argparse.ArgumentParser(description=about)
    parser.add_argument("--limit", type=int, default=None, help="최대 처리 건수 (테스트용)")
    parser.add_argument("--full", action="store_true", help="목록 전체를 다시 확인 (기본: 이미 가진 글을 만나면 멈춤)")
    return parser


def run(name: str, find: Callable[[list[dict]], list[dict]]) -> int:
    """The command of a club whose whole listing is read first: `find` turns the manifest's rows into entries to have."""
    rows = manifest.load()
    known = {row["pdf_url"]: row for row in rows}
    by_hash = build_sha_index(rows)
    print(f"== collecting {name} ==", flush=True)
    entries = find(rows)
    print(f"== {name}: {len(entries)} reports discovered ==", flush=True)
    for entry in entries:
        download_pdf(entry, rows, known, by_hash)
    print(f"== done: {sum(1 for row in rows if row.get('file'))} pdfs in manifest, "
          f"{sum(1 for row in rows if row.get('error'))} errors ==", flush=True)
    return 0


def print_totals(school: str) -> None:
    rows = [row for row in manifest.load() if row.get("school") == school]
    print(f"== {school}: {len(rows)} total entries, {sum(1 for row in rows if row.get('file'))} with files, "
          f"{sum(1 for row in rows if row.get('error'))} errors ==", flush=True)
