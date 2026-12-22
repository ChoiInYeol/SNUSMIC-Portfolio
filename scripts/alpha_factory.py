"""Strategy files in, verdicts out. The format is in scripts/factory/spec.py, the method in docs/ALPHA-FACTORY.md.

    uv run scripts/va.py factory build            # the price arrays, after new data (about a minute; private, cache/factory)
    uv run scripts/va.py factory check KEY        # can the file be read, and what does it do as written?
    uv run scripts/va.py factory study [KEY ...]  # search and judge; all files when none is named
    uv run scripts/va.py factory sweep KEY        # every setting of one report strategy, a million or more (about 45 minutes)
    uv run scripts/va.py factory grow KEY         # go on growing strategies/growth/KEY.toml until no idea passes
    uv run scripts/va.py factory graph            # the sweep and the grown strategy as one graph, for the site
    uv run scripts/va.py factory try FILE         # one idea as JSON (- reads standard input) in, its trial as JSON out
    uv run scripts/va.py factory list             # the last verdicts, and how many settings have been tried so far

`study` keeps each result in cache/factory/results and writes the computed summary to data/gold/market/factory.json;
`sweep` keeps every setting in cache/factory/sweeps and writes data/gold/market/report_signals.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import lake
from factory import graph, grow, panel, spec, study, sweep
from lake_prices import replace_atomic

RESULTS = panel.FOLDER / "results"
GATE_NAMES = {"signal": "신호", "later": "뒤 기간", "neighbours": "이웃 설정", "walk": "연도별 선택", "sure": "우연 배제"}


def plain(value):
    """JSON without numpy, two decimals."""
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, (bool, str)) or value is None:
        return value
    return int(value) if isinstance(value, int) or float(value).is_integer() and abs(value) < 1e9 and not isinstance(value, float) else round(float(value), 4)


def line(name: str, m: dict) -> str:
    return (f"  {name:<6} CAGR {m['cagr']:6.1f}%  지수 {m['index_cagr']:6.1f}%  MDD {m['mdd']:6.1f}%  초과 {m['gap']:+6.1f}%p (t {m['t']:+.1f})"
            f"  = 시장 {m['timing']:+.1f}  목록 {m['list']:+.1f}  종목 선택 {m['pick']:+.1f} (t {m['pick_t']:+.1f})")


def show(r: dict) -> None:
    print(f"\n{r['name']} [{r['key']}, {r['universe']}]  {r['source']}")
    print(f"  가능한 설정 {r['space']:,}개 중 {r['tried']:,}개 시험, 주식을 충분히 든 것 {r['valid']:,}개, {r['seconds']:.0f}초")
    print(f"  고른 설정: {spec.text({k: v for k, v in r['choice']['setting'].items() if v is not False})}")
    for key, name in (("seen", "앞"), ("later", "뒤"), ("all", "전체")):
        print(line(name, r["choice"][key]))
    print("  " + "  ".join(f"{GATE_NAMES[k]} {'해당 없음' if g['value'] is None else '통과' if g['passed'] else '탈락'}({g['value']})" for k, g in r["gates"].items()))


def check(key: str) -> int:
    s = spec.load(key)
    plan = s.plan()
    print(json.dumps(plan.__dict__, ensure_ascii=False, indent=1))
    found = study.Search(s, 1)
    found.evaluate([s.base()])
    r = found.tried[s.base()]
    print(f"\n{s.doc['name']}: 평균 {r['count']:.1f}종목, 주식 비중 {r['invested']:.0f}%, 연 회전율 {r['turnover']:.0f}%")
    for name, m in (("앞", r["seen"]), ("뒤", r["later"]), ("전체", r["all"])):
        print(line(name, m))
    g = study.signal(plan)
    if g["t"] is not None:
        print(f"  신호만: 순위상관 {g['ic']:+.3f} (t {g['t']:+.1f}), 점수 낮은 쪽부터 5분위 연 수익률 {', '.join(f'{x:.1f}%' for x in g['fifths'])}")
    return 0


def run(keys: list[str]) -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
    for s in [spec.load(k) for k in keys] or spec.every():
        r = plain(study.study(s))
        (RESULTS / f"{s.key}.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        show(r)
    publish()
    return 0


def sweep_all(key: str, again: bool) -> int:
    s = spec.load(key)
    if s.doc["universe"] not in sweep.OLD:
        raise spec.SpecError(f"{key}: a sweep is checked on other years, which only {', '.join(sweep.OLD)} has")
    if again:
        for universe in (s.doc["universe"], sweep.OLD[s.doc["universe"]]):
            sweep.save(s, universe, sweep.run(s, universe, say=lambda done, of, universe=universe: print(f"  {universe} {done:,} / {of:,}", flush=True)))
    r = plain(sweep.read(s))
    replace_atomic(lake.GOLD_REPORT_SIGNALS, lambda fh: json.dump(r, fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    print(f"wrote {lake.rel(lake.GOLD_REPORT_SIGNALS)}: {r['settings']:,} settings on two lists of years")
    return 0


def _rule(base: str) -> dict:
    """Where the sweep of `base` ended."""
    if not lake.GOLD_REPORT_SIGNALS.exists() or (found := json.loads(lake.GOLD_REPORT_SIGNALS.read_text(encoding="utf-8")))["key"] != base:
        raise spec.SpecError(f"{base} has no sweep yet; run: uv run scripts/va.py factory sweep {base}")
    return found["rule"]["setting"]


def _look(file: str) -> dict:
    """The computed files an idea may point to as evidence."""
    paths = {"report_patterns": lake.GOLD_REPORT_PATTERNS, "report_signals": lake.GOLD_REPORT_SIGNALS, "report_growth": lake.GOLD_REPORT_GROWTH}
    if file not in paths:
        raise spec.SpecError(f"evidence comes from {', '.join(paths)}, not {file!r}")
    return json.loads(paths[file].read_text(encoding="utf-8"))


def _trials() -> dict[str, dict]:
    if not lake.GOLD_REPORT_TRIALS.exists():
        return {}
    return {t["id"]: t for t in map(json.loads, lake.GOLD_REPORT_TRIALS.read_text(encoding="utf-8").splitlines())}


def _keep(trial: grow.Trial) -> None:
    """Append only: a trial that failed is as much of a result as one that passed."""
    with lake.GOLD_REPORT_TRIALS.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(plain(asdict(trial)), ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")


def grow_all(key: str) -> int:
    before = _look("report_growth") if lake.GOLD_REPORT_GROWTH.exists() else None
    if before:
        before["line"] = [{k: v for k, v in e.items() if k != "standing"} for e in before["line"]]
    base = grow.load(key)["base"]
    found = grow.grow(key, before["rule"] if before else _rule(base), before, _trials(), _look, _keep)
    found["rule"] = before["rule"] if before else _rule(base)  # where it began, whatever later sweeps say
    replace_atomic(lake.GOLD_REPORT_GROWTH, lambda fh: json.dump(plain(found), fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    print(f"wrote {lake.rel(lake.GOLD_REPORT_GROWTH)}: {len(found['line'])} versions, {len(_trials())} trials on record")
    return 0


def graph_all(key: str) -> int:
    """The sweep and the grown strategy in one drawing."""
    signals, growth = _look("report_signals"), _look("report_growth")
    drawn = graph.draw(spec.load(key), {"start": growth["rule"], "best": signals["top"]["best"]["setting"]})
    found = graph.join(drawn, growth["line"], _trials(), growth["rounds"])
    replace_atomic(lake.GOLD_REPORT_GRAPH, lambda fh: json.dump(plain(found), fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    print(f"wrote {lake.rel(lake.GOLD_REPORT_GRAPH)}: {len(found['nodes'])} drawn of {found['settings']:,} settings, {found['links']:,} links, {found['families_total']} families")
    return 0


def attempt(source: str) -> int:
    """{"path": ..., "values": [...]} in, a trial out, nothing else on standard output. Tried on the report strategy as grown so far."""
    asked = grow.Idea.read(json.loads(sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")))
    if not lake.GOLD_REPORT_GROWTH.exists():
        raise spec.SpecError("there is no grown strategy yet; run: uv run scripts/va.py factory grow report")
    state, known = _look("report_growth"), _trials()
    if not grow.holds(asked.evidence, _look):
        raise spec.SpecError("the evidence does not hold; nothing was tried")
    trial = grow.attempt(grow.resume(grow.load(state["key"]), state["rule"], state["line"]), asked, known)
    if trial.id not in known:
        _keep(trial)
    print(json.dumps(plain(asdict(trial)), ensure_ascii=False, indent=1))
    return 0


def results() -> list[dict]:
    known = {s.key for s in spec.every()}
    return [r for p in sorted(RESULTS.glob("*.json")) if (r := json.loads(p.read_text(encoding="utf-8")))["key"] in known]


def publish() -> None:
    """Statistics only: no price, and no list of past index members."""
    rows = results()
    if rows:
        replace_atomic(lake.GOLD_FACTORY, lambda fh: json.dump({"tried": study.total_tried() + sweep.total(), "gates": study.GATES, "strategies": rows}, fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
        print(f"\nwrote {lake.rel(lake.GOLD_FACTORY)}: {len(rows)} strategies, {study.total_tried() + sweep.total():,} settings tried so far")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("do", choices=("build", "check", "study", "sweep", "read", "grow", "graph", "try", "list"))
    parser.add_argument("keys", nargs="*")
    args = parser.parse_args()
    if args.do == "build":
        for name in args.keys or panel.UNIVERSES:
            print(lake.rel(panel.build(name)))
        return 0
    if args.do == "check":
        if len(args.keys) != 1:
            parser.error("check needs one strategy file")
        return check(args.keys[0])
    if args.do in ("sweep", "read"):  # read: the tables again, from the sweep on disk
        if len(args.keys) != 1:
            parser.error(f"{args.do} needs one strategy file")
        return sweep_all(args.keys[0], args.do == "sweep")
    if args.do == "graph":
        return graph_all(args.keys[0] if args.keys else "report-signals")
    if args.do in ("grow", "try"):
        if len(args.keys) != 1:
            parser.error(f"{args.do} needs one file")
        return grow_all(args.keys[0]) if args.do == "grow" else attempt(args.keys[0])
    if args.do == "study":
        return run(args.keys)
    for r in results():
        show(r)
    print(f"\n지금까지 시험한 설정 {study.total_tried() + sweep.total():,}개")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        raise SystemExit(main())
    except (spec.SpecError, study.FormulaError) as problem:
        raise SystemExit(f"전략 파일을 고쳐야 합니다: {problem}") from None
