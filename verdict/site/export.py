"""Write the website's page models from the gold layer.

The only writer of apps/web/data/. Each file is shaped for one page, carries schema_version,
and is parsed with zod by the web build (apps/web/lib/schemas.ts), so a bad file fails the build.

  reports.json   every report, one compact row each (home archive, club pages)
  clubs.json     club scorecards and yearly results
  stats.json     what the reports looked like before they doubled
  strategy.json  headline strategy, all variants, model portfolio, the owner's funded account, forward record, robustness
  nav.json       daily value of every strategy and index, and of the funded account beside what was paid in
  market.json    industries by relative strength, where the model book sits among them
  stocks.json    every ranked share, one compact row each
  sectors.json   three years of weeks per industry, and how the clubs' calls on its shares did
  universe.json  every share with a page, ranked or reported: what the search looks through and prices are asked for
  rs-history.json  a year of weekly ranks per share
  lab.json       backtests of relative-strength rules and slot rotation (not the published strategies)

Run after the pipeline: uv run python -m verdict.site.export
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import statistics
import sys

from verdict import lake
from verdict.factory import spec
from verdict.prices import marcap
from verdict.prices.store import replace_atomic
from verdict.site.catalog import (
    BENCHMARKS, CLUBS, FACTORY_PARTS, FAMILIES, GOALS, INDEXES, PARKED, RETIRED, RS_RULES, SIGNAL_AXES, SIGNAL_TAGS, STRATEGIES,
)

SCHEMA_VERSION = "1"
MODERN_START = "2019-07-01"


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


def build_reports(dataset: dict) -> tuple[dict, dict, list[dict]]:
    unknown = {r["school"] for r in dataset["records"]} - CLUBS.keys()
    if unknown:
        raise ValueError(f"clubs missing from site.catalog.CLUBS: {sorted(unknown)}")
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
                     "all": scorecard(rows), "clubs": clubs}, rows


# ── stats ────────────────────────────────────────────────────────────────────

def build_stats(stats: dict) -> dict:
    return {"schema_version": SCHEMA_VERSION, **{k: v for k, v in stats.items() if k != "generated_at"}}


# ── strategy ─────────────────────────────────────────────────────────────────

def _period(m: dict) -> dict:
    return {"start": m["start"], "end": m["end"], "total_return_pct": m["total_return_pct"], "cagr_pct": m["cagr_pct"],
            "sharpe": m["sharpe"], "mdd_pct": m["mdd_pct"]}


# What the engines write for a sale (verdict/backtest/parking.py), in the words of the site.
FILL_REASON = {"prior_close_stop": "손절가 이탈", "quotes_stopped": "시세 중단"}


def _report_reason(buy: dict) -> str:
    """The newest report behind a signal: 성균관대 STAR 매수 리포트 2026.12.21."""
    latest = max(buy["trigger_reports"], key=lambda r: r["report_date"])
    return f"{CLUBS.get(latest['school'], latest['school'])} 매수 리포트 {latest['report_date'].replace('-', '.')}"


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
        # Signals the next evening's plan will decide on; empty orders alone would read as "nothing to buy".
        "waiting": [s["name"] for s in funded["signals"] if s["status"] == "queued"],
        "next_contribution": {"date": nxt["scheduled_date"], "amount_krw": nxt["amount_krw"], "installment": nxt["installment"]}
        if nxt else None,
    }


def build_strategy(model: dict, book: dict, forward: dict, robustness: dict, funded: dict | None = None) -> dict:
    ms = model["multi_strategy"]
    headline = ms["headline_key"]
    keys = [s["key"] for s in ms["strategies"]]
    missing = set(keys) - STRATEGIES.keys()
    if missing:
        raise ValueError(f"strategies missing from site.catalog.STRATEGIES: {sorted(missing)}")

    base, cheap = sorted(model["cost_model"]["cases"], key=lambda case: not case["base"])
    wealth_sims = ms["strategy_wealth_sims"]
    strategies = []
    for s in ms["strategies"]:
        last = wealth_sims[s["key"]]["series"][-1]
        name, family, rule = STRATEGIES[s["key"]]
        m = s["metrics"]
        strategies.append({
            "key": s["key"], "name": name, "family": family, "rule": rule,
            "full": {**_period(m), "trades": m["trades"], "win_rate_pct": m["win_rate_pct"], "avg_hold_days": m["avg_hold_days"]},
            "in_sample": _period(s["in_sample"]), "out_of_sample": _period(s["out_of_sample"]),
            "vs_dca": {b: round(last["strategy_value"] / last[f"{b}_value"], 3) for b in BENCHMARKS},
            "deflated_significant": s["dsr"]["significant_after_deflation"],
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
        "slots": book["slots"],
        "positions": [{
            "ticker": p["ticker"], "market": p["market"], "name": p["name"], "entry_date": p["entry_date"],
            "entry_price": p["entry_price"], "price": p["current_price"], "quote_date": p["quote_date"],
            "weight_pct": round(p["weight_pct"], 2), "return_pct": round(p["return_pct"], 2), "pnl_krw": round(p["pnl_krw"]),
            "stop": _r(p["stop_level"]), "to_stop_pct": _r(p["dist_to_stop_pct"]), "exit_pending": p["exit_pending"],
        } for p in positions],
        "buy_candidates": [{"ticker": b["ticker"], "market": b["market"], "name": b["display_name"],
                            "basis_date": b["entry_basis_date"], "reason": _report_reason(b)} for b in book["buy_candidates"]],
        "fills": [{
            "date": f["date"], "side": f["side"], "ticker": f["ticker"], "market": f["market"], "name": f["name"],
            "price": f["price"], "entry_date": f["entry_date"], "entry_price": f["entry_price"],
            "return_pct": _r(f["return_pct"]), "pnl_krw": None if f["pnl_krw"] is None else round(f["pnl_krw"]),
            "reason": "매수 리포트" if f["side"] == "buy" else FILL_REASON.get(f["reason"], "매도"),
        } for f in book["fills"][::-1]],
        "fills_available": book["fills_available"],
    }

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
        },
        "yearly": {"years": years, "returns": {key: {str(y["year"]): y["return_pct"] for y in ms["yearly_by_strategy"][key]} for key in keys}},
        "portfolio": portfolio,
        "account": build_account(funded, model["signals"]["as_of"]),
        "forward": {"summary": forward["summary"],
                    "entries": [{k: e[k] for k in ("signal_date", "ticker", "market", "name", "entry_date", "entry_price",
                                                   "current_price", "return_pct", "peak_pct", "days", "status", "trigger_schools",
                                                   "headline_strategy")} for e in forward["entries"]]},
        "robustness": {
            "as_of": robustness["as_of"], "strategy": robustness["strategy"],
            "top5_positive_pnl_share_pct": robustness["top5_positive_pnl_share_pct"],
            "scenarios": [{"id": s["id"], "kind": s["kind"], "excluded": s["excluded_tickers"], "delay_sessions": s["extra_entry_sessions"],
                           "cagr_pct": s["metrics"]["cagr_pct"], "sharpe": s["metrics"]["sharpe"],
                           "mdd_pct": s["metrics"]["mdd_pct"], "oos_sharpe": s["out_of_sample"]["sharpe"]}
                          for s in robustness["scenarios"]],
        },
        "costs": {"sell_tax_pct": _r(100 * cost["sell_tax"]), "friction_pct": _r(100 * base["friction"]), "cash_yield_pct": cost["cash_yield_annual_pct"]},
    }


def build_nav(nav: dict, funded: dict | None) -> dict:
    """Daily lines for the charts. Strategies and indices stand at 100 the day before the first session; the account is in won,
    one value per session date: the last close of that date, which is New York's when both markets were open."""
    unknown = nav["strategies"].keys() - STRATEGIES.keys() | nav["benchmarks"].keys() - BENCHMARKS.keys()
    if unknown:
        raise ValueError(f"lines without a name in site/catalog.py: {sorted(unknown)}")
    account = None
    if funded:
        days = {h["session"]: h for h in sorted(funded["history"], key=lambda h: dt.datetime.fromisoformat(h["at"])) if h["session"]}
        dates = sorted(days)
        account = {"dates": dates, "value": [round(days[d]["nav_krw"]) for d in dates], "principal": [round(days[d]["principal_krw"]) for d in dates],
                   "live_since": funded["epoch_kst_date"]}
    return {"schema_version": SCHEMA_VERSION, "as_of": nav["dates"][-1], "dates": nav["dates"],
            "lines": [{"key": key, "name": names[key], "kind": kind, "values": values}
                      for kind, names, group in (("strategy", {k: v[0] for k, v in STRATEGIES.items()}, nav["strategies"]), ("index", BENCHMARKS, nav["benchmarks"]))
                      for key, values in group.items()],
            "account": account}


# ── market and lab ───────────────────────────────────────────────────────────

LEADERS = 8
STANDINGS = ("size", "earnings", "book", "roe", "growth", "foreign", "dividend")  # market.naver.standings()


def build_market(rs: dict, book: dict) -> tuple[dict, dict]:
    """Industries with the RS of every share in them, the model book's place among them, and the share list."""
    stocks = [{
        "market": r["market"], "ticker": r["ticker"], "name": r["name"], "industry": r["industry"] or None, "rs": round(r["rs"]),
        **{k: None if r[k] is None else round(r[k]) for k in ("rs_month_ago", "rs_weighted", "rs_12m", "rs_6m", "rs_3m", "rs_1m", *STANDINGS)},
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


def build_universe(rs: dict, stocks: list[dict], rows: list[dict], boards: dict[str, str], funds: list[dict]) -> dict:
    """Every share with a page, and the funds the site recommends. `symbol` is what Yahoo calls it; a Korean share
    without one is no longer listed."""
    written: dict[tuple, list[dict]] = {}
    for r in rows:
        written.setdefault((r["market"], r["ticker"]), []).append(r)
    ranked = {(s["market"], s["ticker"]): s for s in stocks}
    small = {(s["market"], s["ticker"]): s for s in rs["unranked"]}
    shares = []
    for market, ticker in [*ranked, *sorted(written.keys() - ranked.keys())]:
        calls = written.get((market, ticker), [])
        known = ranked.get((market, ticker)) or small.get((market, ticker)) or {"name": calls[0]["name"], "industry": None}
        suffix = marcap.YAHOO_SUFFIX.get(boards.get(ticker, ""), None) if market == "KR" else ""
        shares.append({
            "market": market, "ticker": ticker, "name": known["name"], "industry": known["industry"], "symbol": None if suffix is None else ticker + suffix,
            "rs": known.get("rs"), "reports": len(calls), "since": min((c["date"] for c in calls if c["date"]), default=None),
        })
    known = {s["ticker"] for s in shares}
    shares += [{"market": "US", "ticker": t, "name": name, "industry": None, "symbol": t, "rs": None, "reports": 0, "since": None}
               for t, name in sorted({f["ticker"]: f["name"] for f in funds}.items()) if t not in known]
    if len({s["ticker"] for s in shares}) != len(shares):
        raise ValueError("a ticker stands for two shares: pages are addressed by ticker alone")
    return {"schema_version": SCHEMA_VERSION, "as_of": max(rs["as_of"].values()), "shares": shares}


def build_sectors(history: dict, industries: list[dict], shares: list[dict], rows: list[dict]) -> dict:
    """Index levels start at 100 and grow by the mean weekly return of the members, equally weighted."""
    def level(changes: list) -> list:
        out, at = [], None
        for change in changes:
            at = at * (1 + change / 100) if at is not None and change is not None else 100.0 if at is None and change is not None else at
            out.append(_r(at, 1))
        return out

    place = {s["ticker"]: (s["market"], s["industry"]) for s in shares}
    written: dict[tuple, list[dict]] = {}
    for r in rows:
        written.setdefault(place[r["ticker"]], []).append(r)
    out = []
    for g in industries:
        past = history[g["market"]]["industries"].get(g["name"])
        if past is None:
            continue
        out.append({"market": g["market"], "name": g["name"], "rs": past["rs"], "breadth": past["breadth"], "index": level(past["change"]),
                    "score": scorecard(written.get((g["market"], g["name"]), []))})
    return {"schema_version": SCHEMA_VERSION, "as_of": max(h["dates"][-1] for h in history.values()),
            "weeks": {m: h["dates"] for m, h in history.items()}, "all": {m: level(h["market"]) for m, h in history.items()}, "industries": out}


def build_rs_history(history: dict) -> dict:
    """Two digits a week per share, "00" for a week without a rank."""
    return {"schema_version": SCHEMA_VERSION, "as_of": max(h["dates"][-1] for h in history.values()),
            "weeks": {m: h["shares"]["dates"] for m, h in history.items()}, "shares": {t: line for h in history.values() for t, line in h["shares"]["rs"].items()}}


def build_lab(tests: dict) -> dict:
    """The swap, breakout and monthly rules, each beside the index of its own market."""
    base = tests["costs"][-1]
    rules = {}
    for market, t in tests["rules"].items():
        rules[market] = {"start": t["start"], "end": t["end"], "rows": [
            {"key": r["key"], "name": RS_RULES.get(r["key"], (r["name"],))[0], "rule": RS_RULES.get(r["key"], ("", ""))[1], "cagr_pct": _r(r["cagr"]), "mdd_pct": _r(r["mdd"]), "t": _r(r["t"])}
            for r in t["rows"]]}
    slots = {}
    for pool, t in tests["slots"].items():
        index = t["index"]["cagr"]
        slots[pool] = {
            "start": t["start"], "end": t["end"],
            "rows": [{"pile": r["pile"], "margin": r["margin"], "cagr_pct": _r(r["cagr"]), "mdd_pct": _r(r["mdd"])} for r in t["rows"]],
            "index": {"cagr_pct": _r(index), "mdd_pct": _r(t["index"]["mdd"])},
            "breakout": {"cagr_pct": _r(t["breakout"]["cagr"]), "mdd_pct": _r(t["breakout"]["mdd"])},
            "tried": len(t["grid"]), "beat_index": sum(g["cagr"] > index for g in t["grid"]),
        }
    rep = tests["reports"]
    return {
        "schema_version": SCHEMA_VERSION, "as_of": max(t["end"] for t in tests["rules"].values()),
        "costs": {"sell_tax_pct": _r(100 * (base["sell"] - base["buy"])), "friction_pct": _r(100 * base["friction"])},
        "rules": rules, "slots": slots, "reports": {"n": rep["n"], "rho": _r(rep["rho"], 3), "p": _r(rep["p"], 3)},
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
                "start": t["start"], "end": t["end"], "invested_pct": _r(t["invested"], 0), "switches": t["switches"],
                "rows": [{"key": k, "name": name, "cagr_pct": _r(rows[k]["cagr"]), "mdd_pct": _r(rows[k]["mdd"]), "gap": _r(rows[k]["gap"]),
                          "low": _r(rows[k]["low"]), "high": _r(rows[k]["high"])} for k, name in TREND_ROWS.items()],
                "late_gap": _r(rows["rule"]["late_gap"]), "sweep": {"tried": t["sweep"]["tried"], "beat": t["sweep"]["beat"], "median_pct": _r(t["sweep"]["median"])},
                "years": [{k: v if k == "year" else _r(v) for k, v in y.items()} for y in t["years"]],
                "dates": t["dates"], "on": t["on"], "curves": {k: [_r(v, 3) for v in values] for k, values in t["curves"].items()},
            },
        })
    return {"schema_version": SCHEMA_VERSION, "as_of": max(i["as_of"] for i in indexes), "indexes": indexes,
            "parked": [{"ticker": ticker, "name": PARKED[ticker], "weight_pct": _r(100 * weight)} for ticker, weight in now["parked"].items()]}


def build_overfit(tests: dict) -> dict:
    """One entry per rule: how many settings were run, the ones in use against the index, and the four checks."""
    named = [(key, STRATEGIES[key][0] if key in STRATEGIES else RETIRED[key], t) for key, t in tests["strategies"].items()]
    named += [(key, POOL_NAMES[key], t) for key, t in tests["slots"].items()]
    rules = [{"key": key, "name": name, "index": BENCHMARKS.get(t["index"], t["index"]), "end": t["end"],
              **{k: t[k] for k in ("settings", "cagr", "index_cagr", "neighbours", "pbo", "bootstrap", "passed")},
              "walk_forward": {"plateau": t["walk_forward"]["plateau"], "index": t["walk_forward"]["index"], "since": t["walk_forward"]["years"][0]}}
             for key, name, t in named]
    return {"schema_version": SCHEMA_VERSION, "as_of": max(r["end"] for r in rules), "pass": tests["pass"], "rules": rules}


FACTORY_LISTS = {"combo-reports": "REPORTS", "combo-kospi200": "KOSPI200", "combo-kosdaq150": "KOSDAQ150"}


def build_factory(found: dict) -> dict:
    """What each part was worth in the three combination spaces, and every strategy file's verdict."""
    rows = {r["key"]: r for r in found["strategies"]}
    effects: dict[tuple[str, str], dict] = {}
    for key, pool in FACTORY_LISTS.items():
        for path, (group, names) in FACTORY_PARTS.items():
            own = [p for p in rows[key]["parts"] if p["part"] == path]
            if not own:
                continue
            # A switch is measured against being off, a choice against the average of its choices.
            off = next((p for p in own if p["value"] is False), None) if path.startswith("filters.") else None
            for p in own:
                name = names.get(str(p["value"]))
                if name is None or p is off:
                    continue
                gap = {w: p[w] - (off[w] if off else sum(q[w] for q in own) / len(own)) for w in ("seen", "later")}
                effects.setdefault((group, name), {})[pool] = {w: _r(v, 1) for w, v in gap.items()}
    strategies = [{
        "key": r["key"], "name": spec.load(r["key"]).doc["name"], "source": re.sub(r" ?\([\w/]+\.py\)", "", r["source"]), "idea": r["idea"], "universe": r["universe"], "start": r["start"], "cut": r["cut"], "tried": r["tried"], "made": r["made"],
        **{f"{w}_{k}": _r(r["choice"][w][k], 1) for w in ("all", "later") for k in ("cagr", "index_cagr", "mdd", "gap", "timing", "list", "pick")},
        "gates": {k: None if g["value"] is None else g["passed"] for k, g in r["gates"].items()},
    } for r in found["strategies"] if (spec.FOLDER / f"{r['key']}.toml").exists()]
    strategies.sort(key=lambda s: (s["made"] is not None, -sum(v is True for v in s["gates"].values()), -s["later_gap"]))
    return {"schema_version": SCHEMA_VERSION, "as_of": max(r["end"] for r in found["strategies"]), "tried": found["tried"], "space": sum(rows[k]["space"] for k in FACTORY_LISTS),
            "effects": [{"group": group, "name": name, "lists": lists} for (group, name), lists in effects.items()], "strategies": strategies}


def build_growth(graph: dict, growth: dict, signals: dict, patterns: dict, trials: list[dict]) -> dict:
    """The report strategy's family tree: every way its signals combine, what was tried on it, and how each broad group behaved."""
    import tomllib
    windows = ("seen", "later", "old")
    ideas = tomllib.loads((lake.ROOT / "strategies" / "growth" / f"{growth['key']}.toml").read_text(encoding="utf-8"))["idea"]
    names = {(i["path"], json.dumps(i["values"])): i["label"] for i in ideas}

    def called(path: str, values: list) -> str:
        if (path, json.dumps(values)) in names:
            return names[path, json.dumps(values)]
        axis, words = SIGNAL_AXES[path]
        return f"{axis}: {words.get(str(values[0]), values[0])}"

    def tag(t: dict) -> str:
        path, value = t["part"], str(t["value"])
        axis, words = SIGNAL_AXES[path]
        return SIGNAL_TAGS[path][value] if path in SIGNAL_TAGS else f"{axis} {words[value]}" if path in ("bio", "tech", "industry", "consumer") else words[value]
    nodes = []
    for n in graph["nodes"]:
        own = {"x": n["x"], "y": n["y"], "r": n["r"], "parent": n["parent"], "kind": n.get("kind") or n["mark"] or "setting"}
        if "trial" in n:
            own |= {"name": called(n["trial"]["path"], n["trial"]["values"]), **{w: _r(n["trial"][w], 1) for w in windows}, "t": _r(n["trial"]["t"], 1)}
        else:
            own |= {"at": n["at"], "size": n["size"], "steps": n["steps"], "alike": _r(n["alike"], 2), **{w: _r(n[w], 1) for w in windows}}
        nodes.append(own)

    def row(name: str, stand: dict, key: str) -> dict:
        return {"key": key, "name": name, **{w: {k: _r(stand[w][k], 1) for k in ("cagr", "index_cagr", "mdd", "index_mdd", "gap", "timing", "list", "pick")} for w in ("all", *windows)}}
    grown = growth["line"][-1]
    latest = trials[-1].get("engine", 1), trials[-1].get("panel")
    trials = [t for t in trials if (t.get("engine", 1), t.get("panel")) == latest]  # what older engines or data said stays on record only
    return {
        "schema_version": SCHEMA_VERSION, "as_of": growth["data"], "since": grown["since"], "settings": graph["settings"], "links": graph["links"], "families_total": graph["families_total"],
        "runs": signals["tests"] + sum(t["settings"] for t in trials), "periods": signals["periods"], "average": {w: _r(graph["average"][w], 1) for w in windows}, "agree": {k: _r(v, 2) for k, v in signals["agree"].items()},
        "axes": [{"name": SIGNAL_AXES[a["part"]][0], "values": [SIGNAL_AXES[a["part"]][1][str(v)] for v in a["values"]]} for a in graph["axes"]], "nodes": nodes, "bridges": graph["bridges"],
        "families": [{"root": next(k for k, n in enumerate(graph["nodes"]) if n["parent"] is None and n["family"] == place), "share": _r(f["share"], 0), "tags": [tag(t) for t in f["traits"][:3]]} for place, f in enumerate(graph["families"])],
        "covered": _r(graph["covered"], 0),
        "deciles": [{w: _r(d[w], 1) for w in windows} for d in graph["deciles"]],
        "goals": [{"name": GOALS[g["metric"], g["window"]], "need": g["value"], "now": None if g["now"] is None else _r(g["now"], 1), "reached": g["reached"]} for g in growth["goals"]],
        "tried": len(trials), "kept": len(growth["line"]) - 1,
        "effects": [{"axis": SIGNAL_AXES[p["part"]][0], "value": SIGNAL_AXES[p["part"]][1][str(p["value"])], "chosen": p["chosen"], **{w: _r(p[w], 1) for w in windows}} for p in signals["parts"]],
        "bundles": [{"signals": b["signals"], **{w: _r(b[w], 1) for w in windows}} for b in signals["good"]],
        "top": {w: _r(signals["top"][w], 1) for w in windows},
        "strategies": [row("리포트 신호 묶음", grown["standing"], growth["key"]), *(row(spec.load(p["key"]).doc["name"], p["standing"], p["key"]) for p in growth["peers"] if (spec.FOLDER / f"{p['key']}.toml").exists())],
        "groups": [{"key": g, "name": "전체" if g == "all" else patterns["names"][g], **{era: {k: _r(patterns["eras"][era]["groups"][g][k], 0) for k in ("reports", "hit", "peak", "after", "hold", "target", "trend")} for era in ("old", "new")}} for g in ("all", *patterns["names"])],
    }


def main() -> int:
    dataset = _load(lake.GOLD_REPORT_DATASET)
    reports, clubs, rows = build_reports(dataset)
    model = _load(lake.GOLD_BACKTEST)
    funded = _load(lake.GOLD_FUNDED_ACCOUNT) if lake.GOLD_FUNDED_ACCOUNT.exists() else None
    book = _load(lake.GOLD_SOTA_PORTFOLIO)
    strategy = build_strategy(model, book, _load(lake.GOLD_FORWARD_RECORD), _load(lake.GOLD_ROBUSTNESS), funded)
    stats = build_stats(_load(lake.GOLD_REPORT_STATS))
    rs, history = _load(lake.GOLD_MARKET_RS), _load(lake.GOLD_MARKET_HISTORY)
    market, stocks = build_market(rs, book)
    lab = build_lab(_load(lake.GOLD_MARKET_TESTS))
    overfit = build_overfit(_load(lake.GOLD_PARAMETERS))
    trend = build_trend(_load(lake.GOLD_INDEX_TREND), _load(lake.GOLD_MARKET_TESTS))
    factory = build_factory(_load(lake.GOLD_FACTORY))
    growth = build_growth(_load(lake.GOLD_REPORT_GRAPH), _load(lake.GOLD_REPORT_GROWTH), _load(lake.GOLD_REPORT_SIGNALS), _load(lake.GOLD_REPORT_PATTERNS),
                          [json.loads(line) for line in lake.GOLD_REPORT_TRIALS.read_text(encoding="utf-8").splitlines()])
    ideas = {**_load(lake.GOLD_IDEAS), "schema_version": SCHEMA_VERSION}
    ideas["lists"] = [{"decision": [], **group} for group in ideas["lists"]]
    funds = [*trend["parked"], *(i for group in ideas["lists"] for i in (*group["items"], *group["waiting"]) if i["market"] == "US")]
    universe = build_universe(rs, stocks["stocks"], rows, marcap.boards(), funds)
    sectors = build_sectors(history, market["industries"], universe["shares"], rows)
    generated_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for name, payload in (("reports.json", reports), ("clubs.json", clubs), ("stats.json", stats), ("strategy.json", strategy), ("nav.json", build_nav(_load(lake.GOLD_NAV), funded)),
                          ("market.json", market), ("stocks.json", stocks), ("universe.json", universe), ("sectors.json", sectors), ("rs-history.json", build_rs_history(history)),
                          ("lab.json", lab), ("overfit.json", overfit), ("ideas.json", ideas), ("trend.json", trend), ("factory.json", factory), ("growth.json", growth)):
        _write(name, {**payload, "generated_at": generated_at})
    return 0


if __name__ == "__main__":
    sys.exit(main())
