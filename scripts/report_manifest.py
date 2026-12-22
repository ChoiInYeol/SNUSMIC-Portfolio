"""The PDF manifest the collectors share, safe when they run at the same time.

Each collector owns the entries of its own schools (smic, ewha, voera; yig, star and kuvic for
collect_reports). `save` takes a lock, rereads the file and replaces only the caller's schools,
so a collector running beside another never writes back that other one's entries from a stale copy.
Entries are never dropped: one the caller does not hold stays as it is on disk.
"""
from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

from lake import BRONZE_REPORT_MANIFEST

STALE_LOCK_SECONDS = 120


def load(path: Path = BRONZE_REPORT_MANIFEST) -> list[dict]:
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


def save(entries: list[dict], schools: set[str], path: Path = BRONZE_REPORT_MANIFEST) -> None:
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
