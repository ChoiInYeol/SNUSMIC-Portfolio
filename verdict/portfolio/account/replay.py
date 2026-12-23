"""From the recorded files alone to cash, positions, fills and returns, and to the silver ledger and gold page file.

A fill exists only once a later session record carries the real open the plan aimed at. Contributions are money from
outside: they raise the principal, never the return (TWR leaves them out).
"""
from __future__ import annotations

import bisect
import copy
import datetime as dt
import json
import math
from fractions import Fraction

from verdict import lake
from verdict.files import replace_atomic
from verdict.portfolio.account.bronze import load_backtest, load_bronze
from verdict.portfolio.account.rules import (
    ACCOUNT_ID, BACKTEST_LABEL, CONTRIBUTION_LEAD, KST, LIVE_LABEL, MARKETS, METHOD, MORE_SHARES, PARKING_EXCLUSION, SCHEMA_VERSION, close_at,
    contribution_amount, contribution_date, contribution_effective, first_installment, parse_instant, schedule_anchor,
)
from verdict.prices.calendars import market_open


def fx_by_day(bronze: dict) -> dict[str, float]:
    rates: dict[str, float] = {}
    for key in sorted(bronze["sessions"], key=lambda k: bronze["sessions"][k]["observed_at"]):
        for row in bronze["sessions"][key]["fx_usdkrw"]:
            if not math.isfinite(row["value"]) or row["value"] <= 0:
                raise ValueError("invalid observed USDKRW")
            rates.setdefault(row["date"], row["value"])
    return rates


def fx_on(rates: dict[str, float], day: str, *, strict: bool, keys: list[str] | None = None) -> float | None:
    keys = keys if keys is not None else sorted(rates)
    i = (bisect.bisect_left if strict else bisect.bisect_right)(keys, day)
    return rates[keys[i - 1]] if i else None


def _signals(bronze: dict) -> dict[str, dict]:
    out = {}
    for s in bronze["genesis"]["bootstrap"] + bronze["signals"]:
        out[s["id"]] = {**s, "status": "queued", "attempts": 0, "outcome": None}
    return out


def _split(ratio: float) -> Fraction | float:
    """New shares for an old one as the small whole numbers of a split, 3 for 1 or 1 for 10: the prices it is read from are rounded."""
    small = Fraction(ratio).limit_denominator(10) if ratio > 1 else 1 / Fraction(1 / ratio).limit_denominator(10)
    return small if abs(float(small) / ratio - 1) < 0.003 else ratio


def _restate(pos: dict, ratio: float) -> float:
    """The position on restated prices, worth the same. Returns the won that shares cannot hold: a fraction of one after a
    split, the whole of a dividend or of rights."""
    worth = pos["shares"] * pos["last_close"] * pos["fx"]
    for key in ("entry_price", "highest", "stop", "last_close"):
        pos[key] /= ratio
    if not 1 < ratio < MORE_SHARES:
        pos["shares"] = math.floor(pos["shares"] * _split(ratio))
    paid = worth - pos["shares"] * pos["last_close"] * pos["fx"]
    pos["cost_krw"] -= paid
    return paid


def run_events(bronze: dict, until: dt.datetime | None = None) -> dict:
    g = bronze["genesis"]; cfg = g["config"]
    cost = cfg["cost_per_side"]; mult = cfg["atr_mult"]
    epoch = parse_instant(g["epoch_at"])
    active = {}
    for plan in bronze["plans"]:
        active[(plan["market"], plan["trading_day"])] = plan  # sorted by revision: latest wins
    seed = g.get("seed")
    events = [] if seed else [(epoch, 0, "cash", {"kind": "initial", "amount_krw": cfg["initial_capital_krw"]})]
    events += [(contribution_effective(c), 0, "cash", {"kind": "contribution", **c}) for c in bronze["contributions"]]
    for market, day in bronze["sessions"]:
        d = dt.date.fromisoformat(day)
        events.append((max(market_open(d, market), epoch), 1, "restated", (market, day)))
        if market_open(d, market) > epoch:
            events.append((market_open(d, market), 2, "open", (market, day)))
        events.append((max(close_at(d, market), epoch), 3, "close", (market, day)))
    events.sort(key=lambda e: (e[0], e[1], str(e[3].get("installment", "")) if isinstance(e[3], dict) else e[3]))
    if until is not None:
        events = [e for e in events if e[0] <= until]
    rates = fx_by_day(bronze); keys = sorted(rates)
    signals = _signals(bronze)
    st = {"cash": 0.0, "principal": 0.0, "fees": 0.0, "realized": 0.0, "positions": {}, "fills": [],
          "history": [], "applied": [], "marks": {"KR": None, "US": None}, "issues": [], "signals": signals,
          "executed_plans": set()}
    twr = {"factor": 1.0, "prev_nav": 0.0, "pending_cf": 0.0}
    if seed:  # the live segment starts from the backtest's end state; its P&L and TWR start at zero here
        st.update(cash=seed["cash_krw"], principal=seed["principal_krw"], marks=dict(seed["marks"]),
                  positions={p["ticker"]: copy.deepcopy(p) for p in seed["positions"]})
        twr["prev_nav"] = seed["nav_krw"]

    def nav():
        return st["cash"] + sum(p["shares"] * p["last_close"] * p["fx"] for p in st["positions"].values())

    def value(at, market, session):
        current = nav()
        base = twr["prev_nav"] + twr["pending_cf"]
        if base > 0:
            twr["factor"] *= current / base
        twr["prev_nav"] = current; twr["pending_cf"] = 0.0
        st["history"].append({"at": at.isoformat(), "market": market, "session": session,
                              "nav_krw": round(current, 2), "cash_krw": round(st["cash"], 2),
                              "principal_krw": round(st["principal"], 2),
                              "investment_pnl_krw": round(current - st["principal"], 2),
                              "twr_pct": round((twr["factor"] - 1) * 100, 6)})

    def retry(signal, reason):
        signal["attempts"] += 1
        expired = signal["attempts"] >= cfg["missing_open_retry_sessions"]
        signal["status"] = "expired" if expired else "queued"
        signal["outcome"] = f"{reason}{' → 신호 만료' if expired else ''}"

    def drop(signal, reason):
        signal["status"] = "dropped"; signal["outcome"] = reason

    for at, _, kind, payload in events:
        if kind == "cash":
            st["cash"] += payload["amount_krw"]; st["principal"] += payload["amount_krw"]
            twr["pending_cf"] += payload["amount_krw"]
            if payload["kind"] == "contribution":
                st["applied"].append({"installment": payload["installment"], "amount_krw": payload["amount_krw"],
                                      "scheduled_date": payload["scheduled_date"], "effective_at": at.isoformat(),
                                      "recorded_at": payload["recorded_at"],
                                      "late": at > market_open(dt.date.fromisoformat(payload["scheduled_date"]), "KR") - CONTRIBUTION_LEAD})
            else:
                value(at, None, None)
            continue
        market, day = payload
        session = bronze["sessions"][(market, day)]
        bars, restated = session["bars"], session.get("restated", {})
        if kind == "restated":
            for ticker in restated.keys() & st["positions"].keys():
                pos = st["positions"][ticker]
                st["cash"] += _restate(pos, restated[ticker])
                if not pos["shares"]:  # less than one share after a reverse split: all of it was paid out
                    st["realized"] -= pos["cost_krw"]; del st["positions"][ticker]
            continue
        if kind == "open":
            plan = active.get((market, day))
            if plan is None:
                continue
            st["executed_plans"].add(plan["plan_id"])
            if plan["status"] == "cancelled":
                continue
            fx_fill = 1.0 if market == "KR" else fx_on(rates, day, strict=True, keys=keys)
            for order in plan["orders"]:
                ticker = order["ticker"]; bar = bars.get(ticker)
                opening = bar.get("open") if bar else None
                halted = not opening or opening <= 0 or (bar.get("volume") == 0)
                fill = {"fill_id": order["order_id"], "plan_id": plan["plan_id"], "order_id": order["order_id"],
                        "trading_day": day, "market": market, "ticker": ticker, "side": order["side"],
                        "status": "unfilled", "reason_code": None, "price": None, "fx": None, "shares": 0,
                        "gross_krw": 0.0, "fees_krw": 0.0, "cash_flow_krw": 0.0}
                signal = signals.get(order.get("signal_id"))
                if order["side"] == "sell":
                    pos = st["positions"].get(ticker)
                    if pos is None:
                        fill["reason_code"] = "no_position"
                    elif halted or fx_fill is None:
                        fill["reason_code"] = "halt_or_missing_open"  # the exit stays pending for the next plan
                    else:
                        gross = pos["shares"] * opening * fx_fill; fee = gross * cost
                        st["cash"] += gross - fee; st["fees"] += fee; st["realized"] += gross - fee - pos["cost_krw"]
                        fill.update(status="filled", price=opening, fx=fx_fill, shares=pos["shares"], gross_krw=round(gross, 2),
                                    fees_krw=round(fee, 2), cash_flow_krw=round(gross - fee, 2),
                                    realized_pnl_krw=round(gross - fee - pos["cost_krw"], 2))
                        del st["positions"][ticker]
                elif ticker in st["positions"]:
                    fill["reason_code"] = "already_held"; drop(signal, "이미 보유")
                elif len(st["positions"]) >= cfg["max_positions"]:
                    fill["reason_code"] = "slots_full"; drop(signal, "슬롯 부족")
                elif halted or fx_fill is None:
                    fill["reason_code"] = "halt_or_missing_open" if halted else "missing_fx"
                    retry(signal, "시가 없음·거래정지")
                else:
                    budget = min(order["budget_krw"], st["cash"])
                    shares = math.floor(budget / (opening * fx_fill * (1 + cost)) * (1 - 1e-12))
                    if budget < order["budget_krw"] * cfg["min_fill_fraction"]:
                        fill["reason_code"] = "insufficient_cash"; drop(signal, "현금 부족")
                    elif shares < 1:
                        fill["reason_code"] = "below_one_share_at_open"; drop(signal, "시가 기준 1주 미만(갭상승)")
                    else:
                        gross = shares * opening * fx_fill; fee = gross * cost
                        st["cash"] -= gross + fee; st["fees"] += fee
                        atr = (order.get("atr_prior") or 0) / restated.get(ticker, 1)
                        st["positions"][ticker] = {
                            "ticker": ticker, "market": market, "name": order["name"], "instrument": order["instrument"],
                            "shares": shares, "cost_krw": gross + fee, "entry_price": opening, "entry_date": day,
                            "highest": opening, "stop": opening - mult * atr if atr > 0 else opening * 0.75,
                            "last_close": opening, "quote_date": day, "fx": fx_fill, "halted": False,
                            "pending_exit": False, "signal_id": order["signal_id"]}
                        fill.update(status="filled", price=opening, fx=fx_fill, shares=shares, gross_krw=round(gross, 2),
                                    fees_krw=round(fee, 2), cash_flow_krw=round(-(gross + fee), 2))
                        signal["status"] = "filled"; signal["outcome"] = f"{day} 시가 체결"
                st["fills"].append(fill)
            for item in plan["excluded"]:
                signal = signals.get(item.get("signal_id"))
                if signal is None or signal["status"] != "queued":
                    continue
                if item["final"]:
                    drop(signal, item["reason"])
                else:
                    retry(signal, item["reason"])
            continue
        # close: marks, stops, valuation
        fx_mark = 1.0 if market == "KR" else fx_on(rates, day, strict=False, keys=keys)
        for pos in st["positions"].values():
            if pos["market"] != market:
                continue
            bar = bars.get(pos["ticker"])
            if bar is None or (market == "US" and fx_mark is None):
                pos["halted"] = True
                continue
            pos.update(halted=False, last_close=bar["close"], quote_date=day, fx=fx_mark,
                       highest=max(pos["highest"], bar["close"]))
            if bar.get("atr") and bar["atr"] > 0:
                pos["stop"] = max(pos["stop"], pos["highest"] - mult * bar["atr"])
            if bar["close"] < pos["stop"]:
                pos["pending_exit"] = True
        st["marks"][market] = day
        value(at, market, day)
    if seed and not st["history"]:
        value(epoch, None, None)
    st["nav"] = nav(); st["twr_factor"] = twr["factor"]
    return st


def xirr(flows: list[tuple[dt.datetime, float]]) -> float | None:
    """Annualised money-weighted return; None when the span is too short to annualise meaningfully."""
    if len(flows) < 2 or (flows[-1][0] - flows[0][0]).days < 30:
        return None
    t0 = flows[0][0]
    npv = lambda r: sum(cf / (1 + r) ** ((t - t0).days / 365) for t, cf in flows)
    lo, hi = -0.99, 10.0
    if npv(lo) * npv(hi) > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        if npv(lo) * npv(mid) <= 0: hi = mid
        else: lo = mid
    return (lo + hi) / 2 * 100


def _horizon(bronze: dict) -> dt.datetime:
    """Latest instant any Bronze record was written: the replay never applies events after it."""
    stamps = [bronze["genesis"]["epoch_at"]] + [d["observed_at"] for d in bronze["sessions"].values()] + \
        [c["recorded_at"] for c in bronze["contributions"]] + [p["frozen_at"] for p in bronze["plans"]] + \
        [s["observed_at"] for s in bronze["signals"]]
    return max(parse_instant(t) for t in stamps)


def replay(bronze: dict) -> dict:
    g = bronze["genesis"]; cfg = g["config"]
    horizon = _horizon(bronze)
    st = run_events(bronze, until=horizon)  # a deposit landing tomorrow 08:30 is scheduled, not applied
    nav = st["nav"]
    positions = sorted(({
        "id": f"{p['market']}:{p['ticker']}", "ticker": p["ticker"], "market": p["market"], "name": p["name"],
        "instrument": p["instrument"], "shares": p["shares"], "last_close": p["last_close"], "fx": p["fx"],
        "quote_date": p["quote_date"], "value_krw": round(p["shares"] * p["last_close"] * p["fx"], 2),
        "weight_pct": p["shares"] * p["last_close"] * p["fx"] / nav * 100, "cost_krw": round(p["cost_krw"], 2),
        "unrealized_pnl_krw": round(p["shares"] * p["last_close"] * p["fx"] - p["cost_krw"], 2),
        "entry_date": p["entry_date"], "entry_price": p["entry_price"], "stop": p["stop"],
        "halted": p["halted"], "pending_exit": p["pending_exit"]} for p in st["positions"].values()),
        key=lambda p: -p["value_krw"])
    epoch = parse_instant(g["epoch_at"]); epoch_day = epoch.astimezone(KST).date()
    seed = g.get("seed")
    upcoming = first_installment(g) + len(bronze["contributions"])
    try:
        next_day = contribution_date(upcoming, schedule_anchor(g), cfg).isoformat()
    except ValueError:
        next_day = None  # beyond the holiday table; capture fails loudly before it is due
    start_nav = seed["nav_krw"] if seed else float(cfg["initial_capital_krw"])
    start_principal = seed["principal_krw"] if seed else float(cfg["initial_capital_krw"])
    live_contrib = sum(c["amount_krw"] for c in st["applied"])
    flows = [(epoch, -start_nav)] + \
        [(dt.datetime.fromisoformat(c["effective_at"]), -float(c["amount_krw"])) for c in st["applied"]]
    if st["history"]:
        flows.append((dt.datetime.fromisoformat(st["history"][-1]["at"]), nav))
    live_twr = (st["twr_factor"] - 1) * 100
    live = {"label": LIVE_LABEL, "start_at": g["epoch_at"], "start_nav_krw": round(start_nav, 2),
            "start_principal_krw": round(start_principal, 2), "contributions_krw": live_contrib,
            "installments_applied": len(st["applied"]), "nav_krw": round(nav, 2),
            "investment_pnl_krw": round(nav - start_nav - live_contrib, 2) if seed else round(nav - st["principal"], 2),
            "twr_pct": round(live_twr, 6), "xirr_pct": xirr(flows)}
    backtest = None; history = []
    if seed:
        bt = load_backtest(seed)
        summary = bt["summary"]
        backtest = {"label": BACKTEST_LABEL, "availability": bt["availability"], "start_at": bt["start_at"],
                    "end_at": bt["end_at"], "marks": bt["marks"], "run_id": bt["run_id"],
                    "artifact_sha256": seed["artifact_sha256"], **{k: summary[k] for k in (
                        "principal_krw", "nav_krw", "investment_pnl_krw", "twr_pct", "installments_applied",
                        "fees_krw", "xirr_pct")}}
        history = [{**row, "segment": "backtest"} for row in bt["history"]]
    bt_factor = 1 + backtest["twr_pct"] / 100 if backtest else 1.0
    combined = {"label": "백테스트+실전 합산" if seed else LIVE_LABEL, "principal_krw": round(st["principal"], 2),
                "nav_krw": round(nav, 2), "investment_pnl_krw": round(nav - st["principal"], 2),
                "twr_pct": round((bt_factor * st["twr_factor"] - 1) * 100, 6)}
    history += [{**row, "segment": "live"} for row in st["history"]]
    fills_by_plan: dict[str, list] = {}
    for fill in st["fills"]:
        fills_by_plan.setdefault(fill["plan_id"], []).append(fill)
    latest = {}
    for plan in bronze["plans"]:
        latest[plan["market"]] = plan  # sorted by market, day, revision
    def outcome(plan):
        if plan["status"] == "cancelled":
            return "cancelled"
        return "executed" if plan["plan_id"] in st["executed_plans"] else "awaiting_open"
    superseded = {p["supersedes"] for p in bronze["plans"] if p.get("supersedes")}
    return {
        "schema_version": SCHEMA_VERSION, "account_id": ACCOUNT_ID, "policy_version": cfg["policy_version"],
        "mode": "forward_paper_funded", "strategy": cfg["strategy"], "started_at": g["epoch_at"],
        "epoch_kst_date": epoch_day.isoformat(), "config": cfg, "marks": st["marks"],
        # Whole-account balances. With a backtest seed, principal/P&L/TWR here span both segments
        # (scope says so); the live-only track record is segments.live.
        "performance": {
            "scope": "combined_backtest_and_live" if seed else "live",
            "initial_capital_krw": cfg["initial_capital_krw"],
            "contributions_krw": round(st["principal"] - cfg["initial_capital_krw"], 2),
            "installments_applied": first_installment(g) - 1 + len(st["applied"]),
            "principal_krw": round(st["principal"], 2),
            "nav_krw": round(nav, 2), "cash_krw": round(st["cash"], 2),
            "cash_weight_pct": st["cash"] / nav * 100 if nav else 100.0,
            "investment_pnl_krw": round(nav - st["principal"], 2),
            # combined scope: the backtest's fees/realized P&L are part of the account totals too
            "realized_pnl_krw": round(st["realized"] + (bt["summary"]["realized_pnl_krw"] if seed else 0), 2),
            "fees_krw": round(st["fees"] + (bt["summary"]["fees_krw"] if seed else 0), 2),
            "twr_pct": combined["twr_pct"], "xirr_pct": live["xirr_pct"] if not seed else None},
        "segments": {"backtest": backtest, "live": live, "combined": combined},
        "seed": ({k: seed[k] for k in ("source", "artifact", "artifact_sha256", "run_id", "availability",
                                       "start_at", "end_at", "principal_krw", "nav_krw", "cash_krw",
                                       "installments_applied", "marks")} if seed else None),
        "positions": positions,
        "as_of": horizon.isoformat(),
        "contributions": st["applied"],
        "scheduled_contributions": [
            {"installment": c["installment"], "amount_krw": c["amount_krw"], "scheduled_date": c["scheduled_date"],
             "effective_at": contribution_effective(c).isoformat(), "label": cfg["contribution_day"]["label"]}
            for c in bronze["contributions"][len(st["applied"]):]],
        "recorded_contributions": len(bronze["contributions"]),
        "next_contribution": {"installment": upcoming, "amount_krw": contribution_amount(upcoming, cfg),
                              "scheduled_date": next_day, "label": cfg["contribution_day"]["label"]},
        "latest_plans": {m: ({**latest[m], "outcome": outcome(latest[m]), "fills": fills_by_plan.get(latest[m]["plan_id"], [])}
                             if m in latest else None) for m in MARKETS},
        "plans": [{"plan_id": p["plan_id"], "market": p["market"], "trading_day": p["trading_day"],
                   "revision": p["revision"], "status": "superseded" if p["plan_id"] in superseded else p["status"],
                   "supersedes": p.get("supersedes"), "frozen_at": p["frozen_at"], "basis_session": p["basis_session"],
                   "orders": len(p["orders"]), "outcome": "superseded" if p["plan_id"] in superseded else outcome(p)}
                  for p in bronze["plans"]],
        "fills": st["fills"],
        "signals": [{"id": s["id"], "ticker": s["ticker"], "market": s["market"], "name": s["name"],
                     "report_date": s["report_date"], "observed_at": s["observed_at"], "status": s["status"],
                     "outcome": s["outcome"]} for s in st["signals"].values()],
        "history": history,
        "excluded_instruments": [PARKING_EXCLUSION],
        "data_issues": st["issues"],
        "method": METHOD,
    }


# ── silver / gold ───────────────────────────────────────────────────────────

def write(check: bool = False) -> dict | None:
    bronze = load_bronze()
    targets = (lake.SILVER_FUNDED_LEDGER, lake.GOLD_FUNDED_ACCOUNT)
    if bronze is None:
        if any(t.exists() for t in targets):
            raise ValueError("funded account artifacts exist without a genesis record")
        return None
    result = replay(bronze)
    if check:
        for target in targets:
            if not target.exists() or json.loads(target.read_text(encoding="utf-8")) != result:
                raise ValueError(f"funded account drift: {target.name}")
        return result
    for target in targets:
        replace_atomic(target, lambda fh: json.dump(result, fh, ensure_ascii=False, indent=1, allow_nan=False))
    return result
