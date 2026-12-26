"""What was fixed before any result was seen (manifest.toml), and what each run saw and wrote.

    uv run va research plan     # the fixed conditions, and whether the data are still the ones they were written for
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import json
import subprocess
import tomllib
from pathlib import Path

from verdict import lake
from verdict.files import replace_atomic

PLAN = Path(__file__).with_name("manifest.toml")
RUNS = lake.RESEARCH_CACHE / "runs"
SOURCES = lake.RESEARCH_CACHE / "sources"  # {provider}/...: answers as they came, official and open ones only
OUT = lake.RESEARCH_CACHE / "out"          # {study}/{table}.csv: what a run found
FROZEN = {"nav.json": lake.GOLD_NAV, "backtest.json": lake.GOLD_BACKTEST, "benchmarks.csv": lake.GOLD_BENCHMARKS, "dual-momentum.toml": lake.ROOT / "strategies" / "dual-momentum.toml"}


@functools.cache
def plan() -> dict:
    return tomllib.loads(PLAN.read_text(encoding="utf-8"))


def variants() -> list[dict]:
    """Every line of the earnings study: those fixed at the start, then those written down later, each with its day."""
    return [*plan()["earnings"]["variant"], *({"status": f"{entry['date'][:16].replace('T', ' ')}에 더함"} | v for entry in plan()["later"] for v in entry.get("variant", []))]


def digest(path: Path) -> str:
    """Of a file, or of a folder's files and their names."""
    if path.is_dir():
        return hashlib.sha256("".join(f"{p.relative_to(path).as_posix()} {digest(p)}\n" for p in sorted(path.rglob("*")) if p.is_file()).encode()).hexdigest()
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def data() -> dict[str, str]:
    """The name of everything a run may read, as it is now."""
    panel = lake.ROOT / "cache" / "factory" / "POOL" / "about.json"
    found = {name: digest(path) for name, path in FROZEN.items()}
    found["panel"] = json.loads(panel.read_text(encoding="utf-8"))["id"] if panel.exists() else "absent"
    return found | {f"sources/{folder.name}": digest(folder) for folder in sorted(SOURCES.glob("*")) if folder.is_dir()}


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=lake.ROOT, capture_output=True, text=True, encoding="utf-8").stdout.strip()


def record(study: str, tables: list[Path], coverage: dict, notes: list[str] = ()) -> Path:
    """What this run used and wrote, beside its tables: the same names twice mean the same numbers twice."""
    path = RUNS / f"{study}.json"
    code = sorted(p for p in PLAN.parent.iterdir() if p.suffix in (".py", ".csv"))
    found = {"study": study, "finished": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds"), "as_of": plan()["as_of"], "seed": plan()["seed"],
             "plan": {"created": plan()["created"], "sha256": digest(PLAN)}, "revision": _git("rev-parse", "HEAD"), "uncommitted": _git("status", "--porcelain", "--", "verdict", "strategies").splitlines(),
             "code": {p.name: digest(p) for p in code}, "data": data(), "coverage": coverage, "tables": {lake.rel(p): digest(p) for p in tables}, "notes": list(notes)}
    replace_atomic(path, lambda fh: json.dump(found, fh, ensure_ascii=False, indent=1))
    return path


def main(argv: list[str]) -> int:
    p = plan()
    print(f"실험 조건: {lake.rel(PLAN)}, {p['created']}에 고정, 기준 커밋 {p['revision'][:9]}, 자료 끝 {p['as_of']}, 난수 {p['seed']}\n")
    print("실적 연구")
    for v in variants():
        print(f"  {v['id']:<6} {v['status']}")
    print(f"차입 연구\n  조합 {', '.join(p['funding']['portfolios'])}  (스트레스만: {', '.join(p['funding']['stress_only'])})\n  고정 금리 연 {', '.join(map(str, p['funding']['fixed']))}%")
    print(f"목표 금액\n  {p['goal']['paths']:,}개 경로, {' / '.join(map(str, p['goal']['blocks']))}개월씩 묶음\n\n자료")
    for name, value in data().items():
        print(f"  {name:<22} {value[:16]}")
    for path in sorted(RUNS.glob("*.json")):
        done = json.loads(path.read_text(encoding="utf-8"))
        same = done["plan"]["sha256"] == digest(PLAN) and done["data"] == data()
        print(f"  지난 실행 {done['study']:<10} {done['finished']}  {'같은 조건과 자료' if same else '조건이나 자료가 그 뒤 바뀌었다'}")
    return 0
