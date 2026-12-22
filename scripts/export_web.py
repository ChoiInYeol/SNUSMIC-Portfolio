# -*- coding: utf-8 -*-
"""Write the website's page models from the gold layer.

The only writer of apps/web/data/. Each file is shaped for one page, carries schema_version,
and is parsed with zod by the web build (apps/web/lib/schemas.ts), so a bad file fails the build.

  reports.json   every report, one compact row each (home archive, club pages)
  clubs.json     club scorecards and yearly results
  stats.json     what the reports looked like before they doubled
  strategy.json  headline strategy, all variants, model portfolio, the owner's funded account, forward record, robustness
  market.json    industries by relative strength, where the model book sits among them
  stocks.json    every ranked share, one compact row each
  lab.json       backtests of relative-strength rules and slot rotation (not the published strategies)

Run after the pipeline: uv run python scripts/export_web.py
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import statistics
import sys

import lake
from lake_prices import replace_atomic
from strategy_catalog import BENCHMARKS, CLUBS, FAMILIES, RETIRED, STRATEGIES

SCHEMA_VERSION = "1"
MODERN_START = "2019-07-01"
RECENT_FILLS = 60


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(name: str, payload: dict) -> None:
    path = lake.WEB_DATA / name
    replace_atomic(path, lambda fh: json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    print(f"  wrote {lake.rel(path)} ({path.stat().st_size // 1024} KB)")


def _r(value, digits=2):
    return None if value is None else round(float(value), digits)


def _median(values):
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 2) if values else None


def _pct(part, whole):
    return round(part / whole * 100, 1) if whole else None


# ── reports ──────────────────────────────────────────────────────────────────

SCORE_ONLY = ("return_1y_pct",)


def report_row(r: dict) -> dict:
    return {
        "id": hashlib.sha1(r["source_file"].encode("utf-8")).hexdigest()[:12],
        "club": r["school"],
        "date": r["report_date"],
        "modern": r["era"] == "modern",
        "name": r["display_name"] or r["company"] or r["ticker"],
        "ticker": r["ticker"],
        "market": r["market"],
        "stance": r["rating_class"],
        "target": _r(r["target_price"]),
        "upside_pct": _r(r["stated_upside_pct"], 1),
        "return_pct": _r(r["return_latest_pct"], 1),
        "return_1y_pct": _r(r["return_365d_pct"], 1),  # scorecards only; not shipped (SCORE_ONLY)
        "alpha_pct": _r(r["alpha_latest_pct"], 1),
        "peak_pct": _r(r["peak_return_24m_pct"], 1),
        "bucket": r["performance_bucket"],
        "bucket_peak": r["bucket_peak"],
        "target_hit": r["target_hit_until_latest"] if r["target_price"] is not None and r["return_latest_pct"] is not None else None,
        "days_to_target": r["days_to_target"],
        "issue": r["data_issue"],
        "pdf_url": r["source_pdf_url"],
        "text_path": lake.current_rel(r["source_file"]),
    }


def scorecard(rows: list[dict]) -> dict:
    """Headline numbers count modern buy calls only: archive reports and soft/sell calls are shown, not scored."""
    scored = [r for r in rows if r["modern"] and r["stance"] == "buy" and r["date"]]
    priced = [r for r in scored if r["return_pct"] is not None]
    targeted = [r for r in priced if r["target_hit"] is not None]
    return {
        "reports": len(scored),
        "priced": len(priced),
        "with_target": len(targeted),
        "target_hits": sum(1 for r in targeted if r["target_hit"]),
        "hit_rate_pct": _pct(sum(1 for r in targeted if r["target_hit"]), len(targeted)),
        "win_rate_pct": _pct(sum(1 for r in priced if r["return_pct"] > 0), len(priced)),
        "median_return_pct": _median(r["return_pct"] for r in priced),
        "median_alpha_pct": _median(r["alpha_pct"] for r in priced),
        "median_return_1y_pct": _median(r["return_1y_pct"] for r in priced),
        "matured_1y": sum(1 for r in priced if r["return_1y_pct"] is not None),
    }


def build_reports(dataset: dict) -> tuple[dict, dict]:
    unknown = {r["school"] for r in dataset["records"]} - CLUBS.keys()
    if unknown:
        raise ValueError(f"clubs missing from strategy_catalog.CLUBS: {sorted(unknown)}")
    rows = [report_row(r) for r in dataset["records"] if r["report_type"] == "company"]
    rows.sort(key=lambda r: (r["date"] or "", r["id"]), reverse=True)
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("report ids collide")
    as_of = max(r["latest_trade_date"] for r in dataset["records"] if r["latest_trade_date"])  # last priced session, not the run date
    shipped = [{k: v for k, v in r.items() if k not in SCORE_ONLY} for r in rows]
    reports = {"schema_version": SCHEMA_VERSION, "as_of": as_of, "modern_start": MODERN_START, "reports": shipped}

    clubs = []
    for key, label in CLUBS.items():
        mine = [r for r in rows if r["club"] == key]
        dated = sorted(r["date"] for r in mine if r["date"])
        years = sorted({r["date"][:4] for r in mine if r["date"] and r["modern"]})
        clubs.append({
            "key": key, "label": label,
            "first_date": dated[0] if dated else None, "last_date": dated[-1] if dated else None,
            "total_reports": len(mine), "archive_reports": sum(1 for r in mine if not r["modern"]),
            "score": scorecard(mine),
            "yearly": [{"year": int(y), **scorecard([r for r in mine if r["date"] and r["date"][:4] == y])} for y in years],
        })
    return reports, {"schema_version": SCHEMA_VERSION, "as_of": as_of, "modern_start": MODERN_START,
                     "all": scorecard(rows), "clubs": clubs}


# ── stats ────────────────────────────────────────────────────────────────────

def build_stats(stats: dict) -> dict:
    out = {k: v for k, v in stats.items() if k not in {"generated_at"}}
    for c in out["candidates"]:
        c.pop("slug", None)
    for e in out["consensus"]["episodes"]:
        e.pop("slug", None)
    return {"schema_version": SCHEMA_VERSION, **out}


# ── strategy ─────────────────────────────────────────────────────────────────

def _period(m: dict) -> dict:
    return {"start": m["start"], "end": m["end"], "total_return_pct": m["total_return_pct"], "cagr_pct": m["cagr_pct"],
            "sharpe": m["sharpe"], "mdd_pct": m["mdd_pct"]}


def _walk(w: dict | None) -> dict | None:
    if not w:
        return None
    return {"windows": w["n_windows"], "positive_pct": w["positive_pct"], "beat_kospi_pct": w["beat_kospi_pct"],
            "median_sharpe": w["median_sharpe"], "worst_return_pct": w["worst_window_return_pct"]}


def build_account(funded: dict | None, as_of: str) -> dict | None:
    """The owner's funded paper account (docs/FUNDED-ACCOUNT.md): holdings and the next open's frozen orders."""
    if not funded:
        return None
    live, combined = funded["segments"]["live"], funded["segments"]["combined"]
    positions = sorted(funded["positions"], key=lambda p: -p["value_krw"])
    marks = sorted({p["quote_date"] for p in positions})
    plans = sorted(filter(None, funded["latest_plans"].values()), key=lambda plan: plan["market"])  # none before the first evening
    nxt = funded["next_contribution"]
    return {
        "id": funded["account_id"], "strategy": funded["strategy"], "live_since": funded["epoch_kst_date"],
        "as_of": marks[-1] if marks else as_of, "stale": bool(marks) and marks[-1] != as_of,
        "principal_krw": round(combined["principal_krw"]), "nav_krw": round(combined["nav_krw"]),
        "pnl_krw": round(combined["investment_pnl_krw"]), "twr_pct": round(combined["twr_pct"], 2),
        "live": {"start_nav_krw": round(live["start_nav_krw"]), "contributions_krw": round(live["contributions_krw"]),
                 "pnl_krw": round(live["investment_pnl_krw"]), "twr_pct": round(live["twr_pct"], 2)},
        "cash_krw": round(funded["performance"]["cash_krw"]), "cash_weight_pct": round(funded["performance"]["cash_weight_pct"], 2),
        "positions": [{
            "ticker": p["ticker"], "market": p["market"], "name": p["name"], "shares": p["shares"],
            "price": p["last_close"], "value_krw": round(p["value_krw"]), "weight_pct": round(p["weight_pct"], 2),
            "pnl_krw": round(p["unrealized_pnl_krw"]), "return_pct": round((p["value_krw"] / p["cost_krw"] - 1) * 100, 2),
            "entry_date": p["entry_date"], "stop": _r(p["stop"]), "exit_pending": p["pending_exit"],
        } for p in positions],
        "orders": [{
            "market": plan["market"], "trading_day": plan["trading_day"], "basis_session": plan["basis_session"],
            "items": [{"side": o["side"], "ticker": o["ticker"], "name": o["name"], "shares": o["est_shares"],
                       "price": o["est_price"], "reason_code": o["reason_code"], "reason": o["reason"]} for o in plan["orders"]],
        } for plan in plans],
        "next_contribution": {"date": nxt["scheduled_date"], "amount_krw": nxt["amount_krw"], "installment": nxt["installment"]}
        if nxt else None,
    }


def build_strategy(model: dict, book: dict, forward: dict, robustness: dict, funded: dict | None = None) -> dict:
    ms = model["multi_strategy"]
    headline = ms["headline_key"]
    keys = [s["key"] for s in ms["strategies"]]
    missing = set(keys) - STRATEGIES.keys()
    if missing:
        raise ValueError(f"strategies missing from strategy_catalog.STRATEGIES: {sorted(missing)}")

    base, cheap = sorted(model["cost_model"]["cases"], key=lambda case: not case["base"])
    wealth_sims = ms["strategy_wealth_sims"]
    strategies = []
    for s in ms["strategies"]:
        last = wealth_sims[s["key"]]["series"][-1]
        name, family, rule = STRATEGIES[s["key"]]
        m = s["metrics"]
        strategies.append({
            "key": s["key"], "name": name, "family": family, "rule": rule,
            "verdict": s["verdict"], "verdict_reason": s["verdict_reason"],
            "full": {**_period(m), "trades": m["trades"], "win_rate_pct": m["win_rate_pct"], "avg_hold_days": m["avg_hold_days"]},
            "in_sample": _period(s["in_sample"]), "out_of_sample": _period(s["out_of_sample"]),
            "low_cost_cagr_pct": cheap["strategies"][s["key"]]["cagr_pct"],
            "vs_dca": {b: round(last["strategy_value"] / last[f"{b}_value"], 3) for b in BENCHMARKS},
            "top_decile_pnl_share_pct": s["top_decile_pnl_share_pct"],
            "best_trade": {"name": s["best_trade_name"], "return_pct": s["max_single_return_pct"]},
            "dsr": s["dsr"]["dsr"], "deflated_significant": s["dsr"]["significant_after_deflation"],
            "walkforward": _walk(s.get("walkforward")),
        })

    months = [p["date"] for p in wealth_sims[headline]["series"]]
    years = sorted({y["year"] for key in keys for y in ms["yearly_by_strategy"][key]})

    positions = sorted(book["positions"], key=lambda p: -p["weight_pct"])
    portfolio = {
        # A book that failed to rebuild keeps yesterday's file; the page says so instead of hiding the section.
        "strategy": book["strategy"], "stale": book["strategy"] != headline or book["as_of"] != model["signals"]["as_of"],
        "as_of": book["as_of"], "start": book["simulation_start"], "initial_krw": book["initial_capital_krw"],
        "nav_krw": book["nav_krw"], "return_pct": book["return_pct"],
        "stocks_weight_pct": round(100 - book["parked_weight_pct"] - book["cash_weight_pct"], 2),
        "parked_weight_pct": book["parked_weight_pct"], "parking_name": book["parking_name"], "cash_weight_pct": book["cash_weight_pct"],
        "slots": book["slots"], "regime": book["regime"],
        "positions": [{
            "ticker": p["ticker"], "market": p["market"], "name": p["name"], "entry_date": p["entry_date"],
            "entry_price": p["entry_price"], "price": p["current_price"], "quote_date": p["quote_date"],
            "weight_pct": round(p["weight_pct"], 2), "return_pct": round(p["return_pct"], 2), "pnl_krw": round(p["pnl_krw"]),
            "stop": _r(p["stop_level"]), "to_stop_pct": _r(p["dist_to_stop_pct"]), "exit_pending": p["exit_pending"],
        } for p in positions],
        "buy_candidates": [{"ticker": b["ticker"], "market": b["market"], "name": b["display_name"],
                            "basis_date": b["entry_basis_date"], "reason": b["entry_reason"]} for b in book["buy_candidates"]],
        "fills": [{
            "date": f["date"], "side": f["side"], "ticker": f["ticker"], "market": f["market"], "name": f["name"],
            "price": f["price"], "entry_date": f["entry_date"], "entry_price": f["entry_price"],
            "return_pct": _r(f["return_pct"]), "pnl_krw": None if f["pnl_krw"] is None else round(f["pnl_krw"]), "reason": f["reason"],
        } for f in book["fills"][-RECENT_FILLS:][::-1]],
        "fills_available": book["fills_available"],
    }

    head = next(s for s in model["multi_strategy"]["strategies"] if s["key"] == headline)
    cost = model["cost_model"]
    return {
        "schema_version": SCHEMA_VERSION,
        "as_of": model["signals"]["as_of"],
        "headline": headline,
        "periods": {"in_sample": model["params"]["is_period"],
                    "out_of_sample": model["params"]["oos_period"].replace("present", "현재")},
        "families": list(FAMILIES),
        "strategies": strategies,
        "wealth": {
            "dates": months,
            "contributed": [p["contributed"] for p in wealth_sims[headline]["series"]],
            "benchmarks": {b: {"label": label, "values": [p[f"{b}_value"] for p in wealth_sims[headline]["series"]]}
                           for b, label in BENCHMARKS.items()},
            "strategies": {key: [p["strategy_value"] for p in wealth_sims[key]["series"]] for key in keys},
            "schedule": model["wealth_sim"]["schedule_desc"].split(".")[0] + ".",
        },
        "yearly": {"years": years, "returns": {key: {str(y["year"]): y["return_pct"] for y in ms["yearly_by_strategy"][key]} for key in keys}},
        "walkforward": [{"start": w["start"], "end": w["end"], "return_pct": w["return_pct"], "kospi_return_pct": w["kospi_return_pct"],
                         "sharpe": w["sharpe"], "oos": w["oos"]} for w in ms["walkforward_by_strategy"][headline]],
        "portfolio": portfolio,
        "account": build_account(funded, model["signals"]["as_of"]),
        "forward": {"summary": forward["summary"], "method": forward["method"],
                    "entries": [{k: e[k] for k in ("signal_date", "ticker", "market", "name", "entry_date", "entry_price",
                                                   "current_price", "return_pct", "peak_pct", "days", "status", "trigger_schools",
                                                   "headline_strategy")} for e in forward["entries"]]},
        "robustness": {
            "as_of": robustness["as_of"], "strategy": robustness["strategy"], "method": robustness["method"],
            "top5_positive_pnl_share_pct": robustness["top5_positive_pnl_share_pct"],
            "scenarios": [{"id": s["id"], "kind": s["kind"], "excluded": s["excluded_tickers"], "delay_sessions": s["extra_entry_sessions"],
                           "cagr_pct": s["metrics"]["cagr_pct"], "sharpe": s["metrics"]["sharpe"],
                           "mdd_pct": s["metrics"]["mdd_pct"], "oos_sharpe": s["out_of_sample"]["sharpe"]}
                          for s in robustness["scenarios"]],
        },
        "notes": {
            "sharpe": head["metrics"]["sharpe_definition"],
            "verdict_rules": ms["verdict_rules"],
            "deflated_sharpe": ms["dsr_note"],
            "overfitting": model["params"]["anti_overfit_note"],
            "costs": (f"팔 때 증권거래세 {cost['sell_tax']:.2%}, 사고팔 때마다 슬리피지와 수수료 {base['friction']:.2%}. "
                      f"슬리피지와 수수료를 {cheap['friction']:.2%}로 낮춘 연복리도 함께 싣는다. "
                      f"유휴 현금 연 {cost['cash_yield_annual_pct']}% 일복리."),
            "low_cost_label": f"비용 {cheap['friction'] * 10_000:.0f}bp 연복리",
            "fx": model["wealth_sim"]["fx_assumption"],
        },
    }


# ── market and lab ───────────────────────────────────────────────────────────

LEADERS = 8
CURVE_POINTS = 180  # per line; enough for a 1,100px chart


def build_market(rs: dict, book: dict) -> tuple[dict, dict]:
    """Industries with the RS of every share in them, the model book's place among them, and the share list."""
    stocks = [{
        "market": r["market"], "ticker": r["ticker"], "name": r["name"], "industry": r["industry"] or None, "rs": round(r["rs"]),
        **{k: None if r[k] is None else round(r[k]) for k in ("rs_month_ago", "rs_weighted", "rs_12m", "rs_6m", "rs_3m", "rs_1m")},
        **{k: _r(r[k], 1) for k in ("return_1m", "return_3m", "return_12m", "from_high")},
    } for r in rs["stocks"]]
    members: dict[tuple, list[dict]] = {}
    for s in stocks:  # already strongest first
        members.setdefault((s["market"], s["industry"]), []).append(s)
    industries = []
    for g in rs["industries"]:
        own = members[g["market"], g["industry"]]
        industries.append({
            "market": g["market"], "name": g["industry"], "stage": g["stage"], "stocks": len(own),
            "rs": _r(g["rs"], 1), "rs_month_ago": _r(g["rs_month_ago"], 1), "return_1m": _r(g["return_1m"], 1),
            "return_3m": _r(g["return_3m"], 1), "strong_pct": _pct(sum(s["rs"] >= 80 for s in own), len(own)),
            "spread": [s["rs"] for s in own],
            "leaders": [{"ticker": s["ticker"], "name": s["name"], "rs": s["rs"]} for s in own[:LEADERS]],
        })
    by_ticker = {(s["market"], s["ticker"]): s for s in stocks}
    stage = {(g["market"], g["name"]): g["stage"] for g in industries}
    positions = []
    for p in sorted(book["positions"], key=lambda p: -p["weight_pct"]):
        s = by_ticker.get((p["market"], p["ticker"]), {})
        positions.append({
            "market": p["market"], "ticker": p["ticker"], "name": s.get("name", p["name"]) if p["name"] == p["ticker"] else p["name"],
            "weight_pct": _r(p["weight_pct"]), "return_pct": _r(p["return_pct"]), "rs": s.get("rs"), "rs_month_ago": s.get("rs_month_ago"),
            "industry": s.get("industry"), "stage": stage.get((p["market"], s.get("industry"))),
        })
    as_of = max(rs["as_of"].values())
    market = {"schema_version": SCHEMA_VERSION, "as_of": as_of, "as_of_by_market": rs["as_of"], "industries": industries,
              "book": {"strategy": book["strategy"], "as_of": book["as_of"], "positions": positions}}
    return market, {"schema_version": SCHEMA_VERSION, "as_of": as_of, "stocks": stocks}


def _curves(test: dict, labels: dict[str, str]) -> dict:
    """Evenly spaced points that keep the first and the last; weekly labels stop at the last priced session."""
    n = len(test["dates"])
    step = max(1, -(-n // CURVE_POINTS))
    keep = sorted({*range(0, n, step), n - 1})
    return {"dates": [min(test["dates"][i], test["end"]) for i in keep],
            "lines": {key: [_r(test["curves"][key][i], 3) for i in keep] for key in labels}}


def build_lab(tests: dict) -> dict:
    """What beat the index of its own market, and the names of what did not. `equal` stays: the other rules are read against it."""
    low, base = tests["costs"]
    rules = {}
    for market, t in tests["rules"].items():
        index = next(r["cagr"] for r in t["rows"] if r["key"] == "index")
        kept = [r for r in t["rows"] if r["key"] in ("equal", "index") or r["cagr"] > index]
        rows = [{"key": r["key"], "name": r["name"], "rule": r["rule"], "cagr_pct": _r(r["cagr"]), "low_cost_cagr_pct": _r(r["cheap_cagr"]),
                 "mdd_pct": _r(r["mdd"]), "sharpe": _r(r["sharpe"]), "gap_month_pct": _r(r["gap_month"]), "t": _r(r["t"]),
                 "beat_years": r["beat"], "turnover_pct": _r(100 * r["turnover"], 0)} for r in kept]
        rules[market] = {"start": t["start"], "end": t["end"], "shares": t["shares"], "rows": rows,
                         "dropped": [{"name": r["name"], "cagr_pct": _r(r["cagr"])} for r in t["rows"] if r not in kept], **_curves(t, {r["key"]: r["name"] for r in rows})}
    slots = {}
    for pool, t in tests["slots"].items():
        index = t["index"]["cagr"]
        rows = [{"key": r["key"], "pile": r["pile"], "margin": r["margin"], "cagr_pct": _r(r["cagr"]), "low_cost_cagr_pct": _r(r["cheap_cagr"]),
                 "mdd_pct": _r(r["mdd"]), "sharpe": _r(r["sharpe"]), "halves_pct": [_r(v) for v in r["halves"]], "names": _r(r["names"], 1),
                 "largest_pct": _r(r["largest"], 0), "turnover_pct": _r(100 * r["turnover"], 0),
                 "shaken_pct": [_r(r["shaken"][0], 1), _r(r["shaken"][2], 1)], "wins": r["wins"]} for r in t["rows"] if r["cagr"] > index]
        slots[pool] = {"start": t["start"], "end": t["end"], "rows": rows,
                       "dropped": [{"pile": r["pile"], "margin": r["margin"], "cagr_pct": _r(r["cagr"])} for r in t["rows"] if r["cagr"] <= index],
                       "index": {"cagr_pct": _r(t["index"]["cagr"]), "mdd_pct": _r(t["index"]["mdd"]), "sharpe": _r(t["index"]["sharpe"])},
                       # Shown whether or not it beat the index: it was added after the other results were seen.
                       "breakout": {"cagr_pct": _r((b := t["breakout"])["cagr"]), "low_cost_cagr_pct": _r(b["cheap_cagr"]), "mdd_pct": _r(b["mdd"]),
                                    "sharpe": _r(b["sharpe"]), "halves_pct": [_r(v) for v in b["halves"]], "names": _r(b["names"], 1),
                                    "turnover_pct": _r(100 * b["turnover"], 0), "shaken_pct": [_r(b["shaken"][0], 1), _r(b["shaken"][2], 1)],
                                    "wins": b["wins"]},
                       "grid": [{"slots": g["slots"], "pile": g["pile"], "margin": g["margin"], "cagr_pct": _r(g["cagr"], 1) if g["cagr"] > index else None} for g in t["grid"]],
                       **_curves(t, {r["key"]: r["key"] for r in rows} | {"index": "index"})}
    rep = tests["reports"]
    return {
        "schema_version": SCHEMA_VERSION, "as_of": max(t["end"] for t in tests["rules"].values()),
        "costs": {"sell_tax_pct": _r(100 * (base["sell"] - base["buy"])), "friction_pct": _r(100 * base["friction"]), "low_friction_pct": _r(100 * low["friction"])},
        "rules": rules, "slots": slots, "draws": {"n": tests["draws"]["n"], "left_out_pct": _r(100 * tests["draws"]["left_out"], 0)},
        "reports": {"days": rep["days"], "n": rep["n"], "rho": _r(rep["rho"], 3), "p": _r(rep["p"], 3),
                    "groups": [{"label": g["label"], "tickers": g["tickers"], "beat_pct": _r(g["beat"], 1),
                                **{k: g[k] for k in ("n", "mean", "median", "lo", "hi")}} for g in rep["groups"]]},
    }


POOL_NAMES = {"REPORTS": "슬롯 교체, 학회 리포트", "KR": "슬롯 교체, 국내 대형", "US": "슬롯 교체, 미국 대형"}


def build_overfit(tests: dict) -> dict:
    """One entry per rule: its settings, how each pair of them changes the result, and the four checks."""
    named = [(key, STRATEGIES[key][0] if key in STRATEGIES else RETIRED[key], t) for key, t in tests["strategies"].items()]
    named += [(key, POOL_NAMES[key], t) for key, t in tests["slots"].items()]
    rules = []
    for key, name, t in named:
        walk = {k: v for k, v in t["walk_forward"].items() if k not in ("picked", "years")}
        rules.append({"key": key, "name": name, "index": BENCHMARKS.get(t["index"], t["index"]), "krw": key in tests["strategies"],
                      **{k: t[k] for k in ("start", "end", "settings", "axes", "cagr", "mdd", "index_cagr", "best", "best_at", "median", "rank",
                                           "beat", "neighbours", "pbo", "bootstrap", "maps", "passed")},
                      "walk_forward": {**walk, "since": t["walk_forward"]["years"][0]}})
    return {"schema_version": SCHEMA_VERSION, "as_of": max(r["end"] for r in rules), "pass": tests["pass"], "rules": rules}


def main() -> int:
    dataset = _load(lake.GOLD_REPORT_DATASET)
    reports, clubs = build_reports(dataset)
    model = _load(lake.GOLD_BACKTEST)
    funded = _load(lake.GOLD_FUNDED_ACCOUNT) if lake.GOLD_FUNDED_ACCOUNT.exists() else None
    book = _load(lake.GOLD_SOTA_PORTFOLIO)
    strategy = build_strategy(model, book, _load(lake.GOLD_FORWARD_RECORD), _load(lake.GOLD_ROBUSTNESS), funded)
    stats = build_stats(_load(lake.GOLD_REPORT_STATS))
    market, stocks = build_market(_load(lake.GOLD_MARKET_RS), book)
    lab = build_lab(_load(lake.GOLD_MARKET_TESTS))
    overfit = build_overfit(_load(lake.GOLD_PARAMETERS))
    ideas = {**_load(lake.GOLD_IDEAS), "schema_version": SCHEMA_VERSION}
    generated_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for name, payload in (("reports.json", reports), ("clubs.json", clubs), ("stats.json", stats), ("strategy.json", strategy),
                          ("market.json", market), ("stocks.json", stocks), ("lab.json", lab), ("overfit.json", overfit), ("ideas.json", ideas)):
        _write(name, {**payload, "generated_at": generated_at})
    return 0


if __name__ == "__main__":
    sys.exit(main())
