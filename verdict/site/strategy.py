"""strategy.json and nav.json: the strategies, the model portfolio, the funded account, and their daily lines."""
from __future__ import annotations

import datetime as dt

from verdict.backtest import costs
from verdict.backtest.config import CASH_YIELD_ANNUAL
from verdict.portfolio.book import affordable
from verdict.site.catalog import BENCHMARKS, STRATEGIES
from verdict.site.page import num


def _period(m: dict) -> dict:
    return {k: m[k] for k in ("start", "cagr_pct", "mdd_pct")}


# What the engines write for a sale (verdict/backtest/parking.py), in the words of the site.
FILL_REASON = {"prior_close_stop": "손절가 이탈", "quotes_stopped": "시세 중단"}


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
        "strategy": funded["strategy"], "live_since": funded["epoch_kst_date"],
        "as_of": marks[-1] if marks else as_of, "stale": bool(marks) and marks[-1] != as_of,
        "principal_krw": round(combined["principal_krw"]), "nav_krw": round(combined["nav_krw"]),
        "pnl_krw": round(combined["investment_pnl_krw"]), "twr_pct": round(combined["twr_pct"], 2),
        "live": {"pnl_krw": round(live["investment_pnl_krw"]), "twr_pct": round(live["twr_pct"], 2)},
        "cash_krw": round(funded["performance"]["cash_krw"]), "cash_weight_pct": round(funded["performance"]["cash_weight_pct"], 2),
        "positions": [{
            "ticker": p["ticker"], "market": p["market"], "name": p["name"], "shares": p["shares"],
            "price": p["last_close"], "value_krw": round(p["value_krw"]), "weight_pct": round(p["weight_pct"], 2),
            "pnl_krw": round(p["unrealized_pnl_krw"]), "return_pct": round((p["value_krw"] / p["cost_krw"] - 1) * 100, 2),
            "entry_date": p["entry_date"], "stop": num(p["stop"]), "exit_pending": p["pending_exit"],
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

    strategies = []
    for s in ms["strategies"]:
        name, rule = STRATEGIES[s["key"]]
        m = s["metrics"]
        strategies.append({
            "key": s["key"], "name": name, "rule": rule,
            "full": {**_period(m), "trades": m["trades"], "win_rate_pct": m["win_rate_pct"], "avg_hold_days": m["avg_hold_days"]},
            "in_sample": _period(s["in_sample"]), "out_of_sample": _period(s["out_of_sample"]),
        })

    positions, can_buy = sorted(book["positions"], key=lambda p: -p["weight_pct"]), affordable(book)
    portfolio = {
        # A book that failed to rebuild keeps yesterday's file; the page says so instead of hiding the section.
        "strategy": book["strategy"], "stale": book["strategy"] != headline or book["as_of"] != model["signals"]["as_of"],
        "as_of": book["as_of"], "start": book["simulation_start"], "initial_krw": book["initial_capital_krw"],
        "nav_krw": book["nav_krw"], "return_pct": book["return_pct"],
        "stocks_weight_pct": round(100 - book["parked_weight_pct"] - book["cash_weight_pct"], 2),
        "parked_weight_pct": book["parked_weight_pct"], "parking_name": book["parking_name"], "cash_weight_pct": book["cash_weight_pct"],
        "usdkrw": next((p["fx"] for p in positions if p["market"] == "US"), None),  # what its US shares were valued at
        "positions": [{
            "ticker": p["ticker"], "market": p["market"], "name": p["name"], "entry_date": p["entry_date"],
            "entry_price": p["entry_price"], "price": p["current_price"], "quote_date": p["quote_date"],
            "weight_pct": round(p["weight_pct"], 2), "return_pct": round(p["return_pct"], 2),
            "stop": num(p["stop_level"]), "to_stop_pct": num(p["dist_to_stop_pct"]), "exit_pending": p["exit_pending"],
        } for p in positions],
        "buy_candidates": [{"ticker": b["ticker"], "market": b["market"], "name": b["display_name"], "funded": b["ticker"] in can_buy} for b in book["buy_candidates"]],
        "fills": [{
            "date": f["date"], "side": f["side"], "ticker": f["ticker"], "market": f["market"], "name": f["name"],
            "price": f["price"], "entry_date": f["entry_date"], "entry_price": f["entry_price"],
            "return_pct": num(f["return_pct"]), "pnl_krw": None if f["pnl_krw"] is None else round(f["pnl_krw"]),
            "reason": "매수 리포트" if f["side"] == "buy" else FILL_REASON.get(f["reason"], "매도"),
        } for f in book["fills"][::-1]],
    }

    return {
        "as_of": model["signals"]["as_of"],
        "headline": headline,
        "strategies": strategies,
        "portfolio": portfolio,
        "account": build_account(funded, model["signals"]["as_of"]),
        "forward": {"summary": {k: forward["summary"][k] for k in ("n_signals", "n_tracking", "n_unavailable", "n_pending", "avg_return_pct", "win_rate_pct",
                                                                   "best_pct", "worst_pct", "first_snapshot")},
                    "entries": [{k: e[k] for k in ("signal_date", "ticker", "market", "name", "entry_price", "return_pct", "status", "trigger_schools")}
                                for e in forward["entries"]]},
        "robustness": {
            "top5_positive_pnl_share_pct": robustness["top5_positive_pnl_share_pct"],
            "scenarios": [{"id": s["id"], "kind": s["kind"], "cagr_pct": s["metrics"]["cagr_pct"], "mdd_pct": s["metrics"]["mdd_pct"]} for s in robustness["scenarios"]],
        },
        "costs": {"sell_tax_pct": num(100 * costs.SELL_TAX), "friction_pct": num(100 * costs.BASE.buy), "cash_yield_pct": num(100 * CASH_YIELD_ANNUAL)},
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
    return {"as_of": nav["dates"][-1], "dates": nav["dates"],
            "lines": [{"key": key, "name": names[key], "kind": kind, "values": values}
                      for kind, names, group in (("strategy", {k: v[0] for k, v in STRATEGIES.items()}, nav["strategies"]), ("index", BENCHMARKS, nav["benchmarks"]))
                      for key, values in group.items()],
            "account": account}
