"""Strategy files in, their record out. The format is in verdict/factory/spec.py, the method in docs/ALPHA-FACTORY.md.

    uv run va factory build [LIST ...]  # the price arrays, after new data (about a minute; private, cache/factory)
    uv run va factory check KEY         # can the file be read, and what has it done as written, year by year?
    uv run va factory windows           # choose anew each year from strategies/pool-signals.toml, and judge every file (two minutes; seconds while the sweep is still good)

`windows` keeps every setting of the sweep in cache/factory/sweeps, runs it again only when the file, the prices or the engine have
changed, and writes data/gold/market/factory_years.json, which both factory pages are made of (verdict/site/factory.py).
"""
from __future__ import annotations

import argparse
import json

from verdict import lake
from verdict.factory import expr, panel, spec, study, windows
from verdict.factory.followed import DUAL
from verdict.files import replace_atomic
from verdict.market.shares import FEWEST

SWEPT = "pool-signals"


def plain(value):
    """JSON without numpy, four decimals."""
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    return round(value, 4) if isinstance(value, float) else value


def check(key: str) -> int:
    s = spec.load(key)
    plan = s.plan()
    held, found = study.run(plan), windows.alone(s)
    years = [year for year, gap in zip(found["tested"], found["years"]) if gap is not None]
    print(json.dumps(plan.__dict__, ensure_ascii=False, indent=1))
    print(f"\n{s.doc['name']}: 평균 {held['count']:.1f}종목, 주식 비중 {held['invested']:.0f}%, 연 회전율 {held['turnover']:.0f}%")
    print(f"  {years[0]}~{years[-1]}년 CAGR {found['cagr']:.1f}%, 코스피보다 연 {found['gap']:+.1f}%p ({'우연으로 보기 어려움' if found['sure'] else '우연일 수 있음'}), 앞선 해 {len(years)}년 중 {found['ahead']}년")
    for names, gaps in ((found["tested"], found["years"]), (windows.STATES, found["states"])):
        print("  " + "  ".join(f"{name} {'없음' if gap is None else f'{gap:+.1f}'}" for name, gap in zip(names, gaps)))
    return 0


def judge() -> int:
    files = [s for s in spec.every() if s.key != SWEPT and s.plan().hold >= FEWEST]  # the mean of fewer shares may not be published from the private prices
    found = plain(windows.judge(spec.load(SWEPT), DUAL.spec, files, lambda done, of: print(f"  {done:,} / {of:,}", flush=True)))
    replace_atomic(lake.GOLD_FACTORY, lambda fh: json.dump(found, fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    print(f"wrote {lake.rel(lake.GOLD_FACTORY)}: {found['settings']:,} settings, {len(found['combos'])} on the map, {len(found['tested'])} years looked at, to {found['as_of']}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="va factory", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("do", choices=("build", "check", "windows"))
    parser.add_argument("keys", nargs="*")
    args = parser.parse_args()
    if args.do == "build":
        for name in args.keys or panel.UNIVERSES:
            print(lake.rel(panel.build(name)))
        return 0
    if args.do == "windows":
        return judge()
    if len(args.keys) != 1:
        parser.error("check needs one strategy file")
    return check(args.keys[0])


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (spec.SpecError, expr.FormulaError) as problem:
        raise SystemExit(f"전략 파일을 고쳐야 합니다: {problem}") from None
