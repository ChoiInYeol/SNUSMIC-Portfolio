"""What every page file shares: the schema version, how a number is rounded, and how a file is written."""
from __future__ import annotations

import json
import statistics

from verdict import lake
from verdict.files import replace_atomic

SCHEMA_VERSION = "1"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name: str, payload: dict) -> None:
    path = lake.WEB_DATA / name
    replace_atomic(path, lambda fh: json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    print(f"  wrote {lake.rel(path)} ({path.stat().st_size // 1024} KB)")


def num(value, digits=2):
    return None if value is None else round(float(value), digits)


def median(values):
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 2) if values else None


def pct(part, whole):
    return round(part / whole * 100, 1) if whole else None
