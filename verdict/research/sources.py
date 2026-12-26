"""Open and official sources, each asked once: the answers stay as they came in cache/research/sources and every run reads those.

A source that is not free to use here (forecasts of brokers above all) is not asked: earnings.py reads files its owner exported.
"""
from __future__ import annotations

import time
import urllib.error
import urllib.request
from pathlib import Path

from verdict.research.manifest import SOURCES

AGENT = "generic-research-script"  # who asks, without anybody's name


def get(url: str, name: str, pause: float = 0.3, tries: int = 3) -> bytes | None:
    """The answer to `url`, kept as cache/research/sources/{name}. None where the source has no such thing (404), which is kept too."""
    path, none = SOURCES / name, SOURCES / f"{name}.absent"
    if path.exists():
        return path.read_bytes()
    if none.exists():
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    for again in range(tries):
        time.sleep(pause * (1 + 10 * again))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=30) as answer:
                body = answer.read()
            keep(path, body)
            return body
        except urllib.error.HTTPError as refused:
            if refused.code == 404:
                none.touch()
                return None
            if refused.code in (401, 403) or again == tries - 1:
                raise
        except (urllib.error.URLError, TimeoutError):
            if again == tries - 1:
                raise
    return None


def keep(path: Path, body: bytes) -> None:
    fresh = path.with_name(path.name + ".part")
    fresh.write_bytes(body)
    fresh.replace(path)


def main(argv: list[str]) -> int:
    from verdict.research import filings, rates
    for what in (rates, filings):
        for line in what.fetch():
            print(line, flush=True)
    return 0
