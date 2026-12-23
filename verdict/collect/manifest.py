"""The PDF manifest the collectors share, safe when they run at the same time.

Each collector owns the entries of its own school. `save` takes a lock, rereads the file and replaces only the caller's
schools, so a collector running beside another never writes back that other one's entries from a stale copy.
Entries are never dropped: one the caller does not hold stays as it is on disk.
"""
from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from contextlib import contextmanager
from functools import cache
from pathlib import Path, PurePosixPath

from verdict import lake

SCHOOLS = ("smic", "yig", "star", "kuvic", "ewha", "voera")
STALE_LOCK_SECONDS = 120


def load(path: Path = lake.BRONZE_REPORT_MANIFEST) -> list[dict]:
    for attempt in range(50):
        try:
            return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        except PermissionError:  # Windows: another collector is replacing the file this instant
            if attempt == 49:
                raise
            time.sleep(0.02)
    raise AssertionError("unreachable")


@contextmanager
def _locked(path: Path):
    # mkdir is atomic on every platform the pipeline runs on (Linux CI, Windows locally).
    lock = path.with_suffix(".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    denied = 0
    while True:
        try:
            lock.mkdir()
            break
        except PermissionError:  # Windows: the last holder's lock is still being deleted
            denied += 1
            if denied == 100:
                raise
            time.sleep(0.05)
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > STALE_LOCK_SECONDS:
                    lock.rmdir()  # a collector killed mid-save
                    continue
            except FileNotFoundError:
                continue
            except PermissionError:  # the same: gone in a moment
                pass
            time.sleep(0.05)
    try:
        yield
    finally:
        lock.rmdir()


def merge(disk: list[dict], entries: list[dict], schools: set[str]) -> list[dict]:
    """Disk order, the caller's version of its own schools' entries, then the caller's new entries."""
    mine = {e["pdf_url"]: e for e in entries if e.get("school") in schools}
    out = [mine.pop(e["pdf_url"], e) if e.get("school") in schools else e for e in disk]
    return out + [e for e in entries if e.get("pdf_url") in mine]


def save(entries: list[dict], schools: set[str], path: Path = lake.BRONZE_REPORT_MANIFEST) -> None:
    with _locked(path):
        merged = merge(load(path), entries, schools)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
        for attempt in range(50):
            try:
                tmp.replace(path)
                break
            except PermissionError:  # Windows: a reader or a virus scanner still has the file open
                if attempt == 49:
                    raise
                time.sleep(0.02)


@cache
def transcription_version() -> str:
    package = json.loads((lake.ROOT / "tools" / "kordoc" / "package.json").read_text(encoding="utf-8"))
    return package["dependencies"]["kordoc"]


def transcription_complete(row: dict) -> bool:
    """A verified manifest object with a current, nonempty committed transcript needs no PDF cache."""
    if row.get("error") or not row.get("file") or not re.fullmatch(r"[a-f0-9]{64}", row.get("sha256") or ""):
        return False
    school = row.get("school", "")
    if not re.fullmatch(r"[a-z]+", school):
        return False
    for stem in manifest_stems(row):
        candidate = lake.SILVER_MARKDOWN / school / f"{stem}.md"
        try:
            with candidate.open(encoding="utf-8") as fh:
                first, body = fh.readline(), fh.read(512).strip()
            if first.startswith(f"<!-- kordoc {transcription_version()} ") and len(body) >= 32:
                return True
        except (OSError, UnicodeError):
            continue
    return False


def slugify(name: str, max_len: int = 80) -> str:
    """A title as a file name; the transcript takes the same one."""
    name = unicodedata.normalize("NFC", name)
    name = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", " ", name)
    name = re.sub(r"\s+", " ", name).strip().strip(".")
    return name[:max_len] or "report"


def manifest_stems(row: dict) -> set[str]:
    stems = {PurePosixPath(row["file"].replace("\\", "/")).stem} if row.get("file") else set()
    if row.get("school") == "ewha" and row.get("published_hint") and row.get("title"):
        # A PDF is named by its title, or by its id when that name is taken: the transcript may carry either.
        stems.add(slugify(f"{row['published_hint']}_{row['title']}"))
    return stems
