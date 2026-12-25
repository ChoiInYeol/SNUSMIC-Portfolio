"""lab.json, trend.json and overfit.json: backtests that are not the published strategy, and how far settings matter."""
from __future__ import annotations

from verdict.site.catalog import BENCHMARKS, INDEXES, PARKED, RETIRED, RS_RULES
from verdict.site.page import num


def build_lab(tests: dict) -> dict:
    """The swap, breakout and monthly rules, each beside the index of its own market."""
    base = tests["costs"][-1]
    rules = {}
    for market, t in tests["rules"].items():
        rules[market] = {"start": t["start"], "rows": [
            {"key": r["key"], "name": RS_RULES.get(r["key"], (r["name"],))[0], "rule": RS_RULES.get(r["key"], ("", ""))[1], "cagr_pct": num(r["cagr"]), "mdd_pct": num(r["mdd"])}
            for r in t["rows"]]}
    slots = {}
    for pool, t in tests["slots"].items():
        slots[pool] = {
            "start": t["start"],
            "rows": [{"pile": r["pile"], "margin": r["margin"], "cagr_pct": num(r["cagr"]), "mdd_pct": num(r["mdd"])} for r in t["rows"]],
            "index": {"cagr_pct": num(t["index"]["cagr"]), "mdd_pct": num(t["index"]["mdd"])},
            "breakout": {"cagr_pct": num(t["breakout"]["cagr"]), "mdd_pct": num(t["breakout"]["mdd"])},
        }
    rep = tests["reports"]
    return {
        "as_of": max(t["end"] for t in tests["rules"].values()),
        "costs": {"sell_tax_pct": num(100 * (base["sell"] - base["buy"])), "friction_pct": num(100 * base["friction"])},
        "rules": rules, "slots": slots, "reports": {"n": rep["n"], "rho": num(rep["rho"], 3), "p": num(rep["p"], 3)},
    }


# The lists the swap rule chose from, and the index beside each.
POOLS = {"REPORTS": ("학회 리포트", "코스피"), **{key: (name, name) for key, name in INDEXES.items()}, "US": ("미국 대형주", "S&P 500")}
TREND_ROWS = {"rule": "상승장에 강한 종목, 하락장에 올웨더", "cash": "상승장에 강한 종목, 하락장에 현금", "fund": "상승장에 지수 ETF, 하락장에 올웨더",
              "always": "항상 강한 종목", "parked": "항상 올웨더", "index": "지수를 계속 보유"}


def build_trend(now: dict, tests: dict) -> dict:
    """The index trend rule: where each index stands, what the rule holds, and what it would have earned."""
    indexes = []
    for key, state in now["indexes"].items():
        t = tests["index_trend"][key]
        rows = {r["key"]: r for r in t["rows"]}
        indexes.append({
            "key": key, "name": INDEXES[key],
            **{k: state[k] for k in ("as_of", "up", "decided", "next", "gap", "chart", "shares")},
            "test": {
                "start": t["start"], "end": t["end"], "invested_pct": num(t["invested"], 0), "switches": t["switches"],
                "rows": [{"key": k, "name": name, "cagr_pct": num(rows[k]["cagr"]), "mdd_pct": num(rows[k]["mdd"])} for k, name in TREND_ROWS.items()],
                "lucky": rows["rule"]["low"] <= 0,  # its lead over the index may be chance
                "sweep": {"tried": t["sweep"]["tried"], "beat": t["sweep"]["beat"]},
                "years": [{k: v if k == "year" else num(v) for k, v in y.items()} for y in t["years"]],
                "dates": t["dates"], "on": t["on"], "curves": {k: [num(v, 3) for v in values] for k, values in t["curves"].items()},
            },
        })
    return {"as_of": max(i["as_of"] for i in indexes), "indexes": indexes,
            "parked": [{"ticker": ticker, "name": PARKED[ticker], "weight_pct": num(100 * weight)} for ticker, weight in now["parked"].items()]}


def build_overfit(tests: dict) -> dict:
    """One entry per rule: how many settings were run, the ones in use against the index, and the four checks. The runs of
    2026-12-23 are kept as they are: the strategies they retired are gone."""
    named = [(key, f"더 강한 종목으로 교체 ({POOLS[key][0]})", POOLS[key][1], t) for key, t in tests["slots"].items()]
    named += [(key, RETIRED[key], BENCHMARKS[t["index"]], t) for key, t in tests["strategies"].items()]
    rules = [{"key": key, "name": name, "index": index, **{k: t[k] for k in ("settings", "cagr", "index_cagr", "passed")},
              "neighbours": {"beat": t["neighbours"]["beat"]}, "pbo": {"below_median": t["pbo"]["below_median"]},
              "walk_forward": {k: t["walk_forward"][k] for k in ("plateau", "index")}} for key, name, index, t in named]
    return {"as_of": max(t["end"] for *_, t in named), "pass": {k: tests["pass"][k] for k in ("neighbours", "pbo")}, "rules": rules}
