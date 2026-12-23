"""Predeclared W sensitivity diagnostics: exclude top 1/3/5 tickers; delay entry 1/3/5 sessions.

No tuning or strategy promotion. Winner exclusions use full-sample hindsight and are diagnostic,
not a deployable selection rule or an untouched holdout. Every variant replays the entire engine.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import os
from pathlib import Path

from verdict import lake
from verdict.backtest.accounting import build_pending_entries, ticker_sessions
from verdict.backtest.inputs import load
from verdict.backtest.parking import ENGINE_VERSION
from verdict.backtest.strategies import run_parking_core_chandelier
from verdict.prices.store import replace_atomic


def ticker_contributions(result):
    values = {}; names = {}
    for fill in result["execution"]["fills"]:
        key = fill["ticker"]
        values[key] = values.get(key, 0.0) + fill["cash_flow_krw"]
    for ticker, pos in result["open_positions"].items():
        values[ticker] = values.get(ticker, 0.0) + pos["shares"] * pos["last_close"] * pos.get("fx", 1)
        names[ticker] = pos["display_name"]
    for trade in result["trades"]:
        names[trade["ticker"]] = trade.get("display_name", trade["ticker"])
    return [{"ticker": t, "name": names.get(t, t), "pnl_krw": round(v, 2)} for t, v in sorted(values.items(), key=lambda x: (-x[1], x[0]))]


def delayed_schedule(reports, calendar, prices, extra_sessions):
    base = build_pending_entries(reports, calendar, False, prices)
    result = {}
    days = ticker_sessions(prices, calendar)
    for day, entries in base.items():
        for ticker, source, clubs in entries:
            actual = days[ticker]; index = bisect.bisect_left(actual, day) + extra_sessions
            if index < len(actual):
                result.setdefault(actual[index], []).append((ticker, source, clubs))
    return result


_INPUTS: dict = {}


def _simulate(reports, delay=0):
    inputs = _INPUTS
    schedule = delayed_schedule(reports, inputs["calendar"], inputs["prices"], delay) if delay else None
    return run_parking_core_chandelier(inputs["prices"], reports, inputs["calendar"], "W_allweather_chandelier",
        inputs["parking"], **inputs["policy"], ticker_reports=inputs["metadata"], parking_name="올웨더", entry_schedule=schedule)


def _summary(job):
    """One scenario's published numbers (a child process returns only these)."""
    result = _simulate(*job)
    return {"metrics": result["metrics"], "in_sample": result["in_sample"], "out_of_sample": result["out_of_sample"],
            "fees_krw": result["execution"]["fees_krw"]}


def _map(jobs):
    """The scenarios side by side where processes can start as copies of this one (fork: Linux CI); one after
    another elsewhere. Each is a pure function of the inputs, so the order of completion changes nothing."""
    import multiprocessing as mp
    if "fork" not in mp.get_all_start_methods() or len(jobs) < 2:
        return [_summary(job) for job in jobs]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(min(len(jobs), os.cpu_count() or 1), mp_context=mp.get_context("fork")) as pool:
        return list(pool.map(_summary, jobs))


def run(inputs, *, reference_before=None):
    policy = inputs["policy"]
    _INPUTS.clear()
    _INPUTS.update(inputs)
    baseline = _simulate(inputs["reports"])
    ranking = ticker_contributions(baseline)
    winners = [r["ticker"] for r in ranking if r["pnl_krw"] > 0]
    exclusions = {count: winners[:count] for count in (1, 3, 5)}
    jobs = [([r for r in inputs["reports"] if r[1] not in removed], 0) for removed in exclusions.values()]
    jobs += [(inputs["reports"], delay) for delay in (1, 3, 5)]
    results = _map(jobs)
    rows = [{"id": "baseline", "kind": "baseline", "excluded_tickers": [], "extra_entry_sessions": 0,
             "metrics": baseline["metrics"], "in_sample": baseline["in_sample"], "out_of_sample": baseline["out_of_sample"],
             "fees_krw": baseline["execution"]["fees_krw"]}]
    for (count, removed), result in zip(exclusions.items(), results[:3]):
        rows.append({"id": f"exclude_top_{count}", "kind": "winner_exclusion", "excluded_tickers": removed,
                     "extra_entry_sessions": 0, **result})
    for delay, result in zip((1, 3, 5), results[3:]):
        rows.append({"id": f"delay_{delay}", "kind": "entry_delay", "excluded_tickers": [], "extra_entry_sessions": delay,
                     **result})
    positive = sum(max(0, r["pnl_krw"]) for r in ranking)
    return {"schema_version": "1.0", "as_of": inputs["as_of"], "strategy": "W_allweather_chandelier", "engine_version": ENGINE_VERSION,
            "policy": policy, "input_fingerprint": inputs["fingerprint"], "reoptimized": False,
            "method": "동일 입력·고정 파라미터로 전 구간 재실행. 최고 수익 종목 제외는 사후 진단이며 실전 종목선택 규칙이 아님. "
                      "진입 지연은 기본 익일 시가에 해당 종목 거래일 1/3/5일을 추가. 기존 OOS는 이미 검토된 역사 구간임.",
            "ranking": ranking, "top5_positive_pnl_share_pct": sum(max(0, r["pnl_krw"]) for r in ranking[:5]) / positive * 100 if positive else None,
            "scenarios": rows, "historical_reference": reference_before}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--as-of"); p.add_argument("--reference-before", type=Path)
    p.add_argument("--check", action="store_true"); args = p.parse_args()
    if args.check:
        doc = json.loads(lake.GOLD_ROBUSTNESS.read_text(encoding="utf-8"))
        if doc["schema_version"] != "1.0" or doc["engine_version"] != ENGINE_VERSION or doc["reoptimized"] or len(doc["scenarios"]) != 7:
            raise ValueError("invalid/stale strategy sensitivity artifact")
        model = json.loads(lake.GOLD_BACKTEST.read_text(encoding="utf-8"))
        if doc["as_of"] != model["metrics"]["end"]:
            raise ValueError("research artifact date drift")
        expected_ids = {"baseline", "exclude_top_1", "exclude_top_3", "exclude_top_5", "delay_1", "delay_3", "delay_5"}
        if {r["id"] for r in doc["scenarios"]} != expected_ids:
            raise ValueError("research scenarios drift")
        w = next(s for s in model["multi_strategy"]["strategies"] if s["key"] == doc["strategy"])
        baseline = next(s for s in doc["scenarios"] if s["id"] == "baseline")
        if baseline["metrics"] != w["metrics"]:
            raise ValueError("research baseline differs from published W")
        selected = model.get("optuna_chandelier", {})
        if selected.get("adopted") and doc["policy"] != selected["best_params"]:
            raise ValueError("research mandate drift")
        return 0  # Full recompute requires the private, git-ignored frozen price inputs.
    model = json.loads(lake.GOLD_BACKTEST.read_text(encoding="utf-8"))
    as_of = args.as_of or model["metrics"]["end"]
    reference = None
    if args.reference_before:
        content = args.reference_before.read_bytes(); old = json.loads(content)
        old_w = next(s for s in old["multi_strategy"]["strategies"] if s["key"] == "W_allweather_chandelier")
        reference = {"sha256": hashlib.sha256(content).hexdigest(), "as_of": old["metrics"]["end"], "metrics": old_w["metrics"]}
    if reference is None and lake.GOLD_ROBUSTNESS.exists():
        reference = json.loads(lake.GOLD_ROBUSTNESS.read_text(encoding="utf-8")).get("historical_reference")
    result = run(load(as_of), reference_before=reference)
    replace_atomic(lake.GOLD_ROBUSTNESS, lambda fh: json.dump(result, fh, ensure_ascii=False, indent=1, allow_nan=False))
    print(json.dumps({"as_of": as_of, "scenarios": [{"id": r["id"], "cagr_pct": r["metrics"]["cagr_pct"], "mdd_pct": r["metrics"]["mdd_pct"]} for r in result["scenarios"]]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
