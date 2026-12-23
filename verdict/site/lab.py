"""lab.json, trend.json and overfit.json: backtests that are not the published strategies, and how far settings matter."""
from __future__ import annotations

from verdict.site.catalog import BENCHMARKS, INDEXES, PARKED, RETIRED, RS_RULES, STRATEGIES
from verdict.site.page import SCHEMA_VERSION, num


def build_lab(tests: dict) -> dict:
    """The swap, breakout and monthly rules, each beside the index of its own market."""
    base = tests["costs"][-1]
    rules = {}
    for market, t in tests["rules"].items():
        rules[market] = {"start": t["start"], "end": t["end"], "rows": [
            {"key": r["key"], "name": RS_RULES.get(r["key"], (r["name"],))[0], "rule": RS_RULES.get(r["key"], ("", ""))[1], "cagr_pct": num(r["cagr"]), "mdd_pct": num(r["mdd"]), "t": num(r["t"])}
            for r in t["rows"]]}
    slots = {}
    for pool, t in tests["slots"].items():
        index = t["index"]["cagr"]
        slots[pool] = {
            "start": t["start"], "end": t["end"],
            "rows": [{"pile": r["pile"], "margin": r["margin"], "cagr_pct": num(r["cagr"]), "mdd_pct": num(r["mdd"])} for r in t["rows"]],
            "index": {"cagr_pct": num(index), "mdd_pct": num(t["index"]["mdd"])},
            "breakout": {"cagr_pct": num(t["breakout"]["cagr"]), "mdd_pct": num(t["breakout"]["mdd"])},
            "tried": len(t["grid"]), "beat_index": sum(g["cagr"] > index for g in t["grid"]),
        }
    rep = tests["reports"]
    return {
        "schema_version": SCHEMA_VERSION, "as_of": max(t["end"] for t in tests["rules"].values()),
        "costs": {"sell_tax_pct": num(100 * (base["sell"] - base["buy"])), "friction_pct": num(100 * base["friction"])},
        "rules": rules, "slots": slots, "reports": {"n": rep["n"], "rho": num(rep["rho"], 3), "p": num(rep["p"], 3)},
    }


POOL_NAMES = {"REPORTS": "종목 교체, 학회 리포트", **{key: f"종목 교체, {name}" for key, name in INDEXES.items()}, "US": "종목 교체, 미국 대형주"}
TREND_ROWS = {"rule": "추세장엔 RS 상위, 하락장엔 올웨더", "cash": "추세장엔 RS 상위, 하락장엔 현금", "fund": "추세장엔 지수 ETF, 하락장엔 올웨더",
              "always": "항상 RS 상위", "parked": "항상 올웨더", "index": "지수 (분배금 재투자)"}


def build_trend(now: dict, tests: dict) -> dict:
    """The index trend rule: where each index stands, what the rule holds, and what it would have earned."""
    indexes = []
    for key, state in now["indexes"].items():
        t = tests["index_trend"][key]
        rows = {r["key"]: r for r in t["rows"]}
        indexes.append({
            "key": key, "name": INDEXES[key],
            **{k: state[k] for k in ("as_of", "up", "decided", "next", "gap", "decided_gap", "chart", "shares")},
            "test": {
                "start": t["start"], "end": t["end"], "invested_pct": num(t["invested"], 0), "switches": t["switches"],
                "rows": [{"key": k, "name": name, "cagr_pct": num(rows[k]["cagr"]), "mdd_pct": num(rows[k]["mdd"]), "gap": num(rows[k]["gap"]),
                          "low": num(rows[k]["low"]), "high": num(rows[k]["high"])} for k, name in TREND_ROWS.items()],
                "late_gap": num(rows["rule"]["late_gap"]), "sweep": {"tried": t["sweep"]["tried"], "beat": t["sweep"]["beat"], "median_pct": num(t["sweep"]["median"])},
                "years": [{k: v if k == "year" else num(v) for k, v in y.items()} for y in t["years"]],
                "dates": t["dates"], "on": t["on"], "curves": {k: [num(v, 3) for v in values] for k, values in t["curves"].items()},
            },
        })
    return {"schema_version": SCHEMA_VERSION, "as_of": max(i["as_of"] for i in indexes), "indexes": indexes,
            "parked": [{"ticker": ticker, "name": PARKED[ticker], "weight_pct": num(100 * weight)} for ticker, weight in now["parked"].items()]}


def build_overfit(tests: dict) -> dict:
    """One entry per rule: how many settings were run, the ones in use against the index, and the four checks."""
    named = [(key, STRATEGIES[key][0] if key in STRATEGIES else RETIRED[key], t) for key, t in tests["strategies"].items()]
    named += [(key, POOL_NAMES[key], t) for key, t in tests["slots"].items()]
    rules = [{"key": key, "name": name, "index": BENCHMARKS.get(t["index"], t["index"]), "end": t["end"],
              **{k: t[k] for k in ("settings", "cagr", "index_cagr", "neighbours", "pbo", "bootstrap", "passed")},
              "walk_forward": {"plateau": t["walk_forward"]["plateau"], "index": t["walk_forward"]["index"], "since": t["walk_forward"]["years"][0]}}
             for key, name, t in named]
    return {"schema_version": SCHEMA_VERSION, "as_of": max(r["end"] for r in rules), "pass": tests["pass"], "rules": rules}
