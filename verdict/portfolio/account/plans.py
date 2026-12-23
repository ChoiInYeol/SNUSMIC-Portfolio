"""Next-open order plans: decided from a market's last completed close, frozen before the open they aim at.

A plan never sees that open. Share counts from the close are estimates: it freezes a budget in won, and the fill works out
whole shares at the real open within it.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import math
from pathlib import Path

from verdict.portfolio.account.bronze import bronze_folder, load_bronze, publish_json, read_json
from verdict.portfolio.account.replay import fx_by_day, fx_on, run_events
from verdict.portfolio.account.rules import (
    ACCOUNT_ID, POLICY_VERSION, SCHEMA_VERSION, contribution_effective, instrument, parse_instant, price_text,
)
from verdict.prices.calendars import market_open, next_trading_day, skipped_closures


def _pending_plans(bronze: dict, now: dt.datetime, before: dt.datetime, skip: tuple[str, str]) -> list[dict]:
    """Active plans that execute after `now` and before `before`: their cash/slots are already committed."""
    latest = {}
    for plan in bronze["plans"]:
        latest[(plan["market"], plan["trading_day"])] = plan
    return [p for key, p in latest.items() if key != skip and p["status"] == "active" and key not in bronze["sessions"]
            and now < market_open(dt.date.fromisoformat(p["trading_day"]), p["market"]) < before]


def build_plan(bronze: dict, market: str, now: dt.datetime) -> dict | None:
    """Next-open plan for `market` from its last recorded close. Never reads the targeted open."""
    cfg = bronze["genesis"]["config"]
    recorded = sorted(d for m, d in bronze["sessions"] if m == market)
    if not recorded:
        return None
    basis = recorded[-1]
    target = next_trading_day(dt.date.fromisoformat(basis), market)
    opens_at = market_open(target, market)
    if opens_at <= now:
        return None  # cutoff passed: a late plan is never created for an open already in progress
    st = run_events(bronze, until=now)
    cost = cfg["cost_per_side"]
    session = bronze["sessions"][(market, basis)]
    rates = fx_by_day(bronze)
    fx_est = 1.0 if market == "KR" else fx_on(rates, target.isoformat(), strict=True)
    incoming = [c for c in bronze["contributions"] if now < contribution_effective(c) <= opens_at]
    pending = _pending_plans(bronze, now, opens_at, (market, target.isoformat()))
    reserved = sum(o["budget_krw"] for p in pending for o in p["orders"] if o["side"] == "buy") - \
        sum(o["est_cash_flow_krw"] for p in pending for o in p["orders"] if o["side"] == "sell")
    slot_delta = sum((1 if o["side"] == "buy" else -1) for p in pending for o in p["orders"])
    nav_est = st["nav"] + sum(c["amount_krw"] for c in incoming)
    budget_target = nav_est * cfg["position_weight"]
    orders, excluded = [], []
    sells = [p for p in st["positions"].values() if p["market"] == market and p["pending_exit"]]
    for pos in sorted(sells, key=lambda p: p["ticker"]):
        gross = pos["shares"] * pos["last_close"] * pos["fx"]
        orders.append({"side": "sell", "ticker": pos["ticker"], "market": market, "name": pos["name"],
                       "instrument": pos["instrument"], "signal_id": None, "reason_code": "chandelier_stop",
                       "reason": f"손절가 이탈 (종가 {price_text(pos['last_close'], market)} / 손절가 {price_text(pos['stop'], market)})",
                       "budget_krw": None, "est_price": pos["last_close"], "est_fx": pos["fx"], "est_shares": pos["shares"],
                       "est_gross_krw": round(gross, 2), "est_cost_krw": round(gross * cost, 2),
                       "est_cash_flow_krw": round(gross * (1 - cost), 2),
                       "current_weight_pct": gross / nav_est * 100, "planned_weight_pct": 0.0, "atr_prior": None,
                       "conditions": ["보유 전량을 시가에 매도(수량 확정, 금액은 종가 기준 추정)",
                                      "시가 없음·거래정지 시 미체결, 다음 거래일 계획에서 재시도"]})
    sell_proceeds = sum(o["est_cash_flow_krw"] for o in orders)
    available = st["cash"] + sum(c["amount_krw"] for c in incoming) - reserved + sell_proceeds
    slots = cfg["max_positions"] - len(st["positions"]) + len(orders) - slot_delta
    eligible = [s for s in st["signals"].values() if s["status"] == "queued" and s["market"] == market
                and parse_instant(s["observed_at"]) <= now and s["report_date"] < target.isoformat()]
    for s in sorted(eligible, key=lambda s: (s["report_date"], -s.get("clubs", 1), s["ticker"])):
        inst, why = instrument(s["ticker"], market)
        skip = lambda code, reason, final: excluded.append(
            {"ticker": s["ticker"], "name": s["name"], "signal_id": s["id"], "reason_code": code, "reason": reason, "final": final})
        bar = session["bars"].get(s["ticker"])
        if inst is None:
            skip("not_orderable", why, True); continue
        if s["ticker"] in st["positions"]:
            skip("already_held", "이미 보유 중", True); continue
        if slots <= 0:
            skip("slots_full", f"최대 {cfg['max_positions']}종목 보유 중", True); continue
        if bar is None:
            skip("no_close", f"{basis} 종가 없음, 다음 거래일 재확인", False); continue
        if fx_est is None:
            skip("missing_fx", "환율 없음, 다음 거래일 재확인", False); continue
        budget = min(budget_target, available)
        if budget < budget_target * cfg["min_fill_fraction"]:
            skip("insufficient_cash", f"현금 부족 (가용 {max(available, 0):,.0f}원)", True); continue
        est_shares = math.floor(budget / (bar["close"] * fx_est * (1 + cost)) * (1 - 1e-12))
        if est_shares < 1:
            skip("below_one_share", f"1주 가격이 예산 {budget:,.0f}원 초과", True); continue
        gross = est_shares * bar["close"] * fx_est
        bootstrap = s["source"] == "bootstrap-published-holding"
        conditions = [f"수량은 {basis} 종가 기준 추정치. 실제 수량은 시가로 재계산(주문 예산 한도, 정수 내림)",
                      "갭상승으로 시가 기준 1주 미만이면 미체결(신호 소멸)",
                      f"시가 없음·거래정지 시 미체결, 최대 {cfg['missing_open_retry_sessions']}회 계획까지 재시도",
                      "실행 시 현금이 예산의 50% 미만이면 매수 생략"]
        if market == "US":
            conditions.append(f"환율 {fx_est:,.2f}원(직전 관측) 기준 추정, 실제 환전율로 정산")
        orders.append({"side": "buy", "ticker": s["ticker"], "market": market, "name": s["name"], "instrument": inst,
                       "signal_id": s["id"], "reason_code": "bootstrap_published_holding" if bootstrap else "new_report",
                       "reason": (f"모델 포트폴리오 보유 종목 ({s['report_date']})" if bootstrap else
                                  f"매수 리포트 {s['report_date']}, 학회 {s.get('clubs', 1)}곳"),
                       "budget_krw": round(budget, 2), "est_price": bar["close"], "est_fx": fx_est, "est_shares": est_shares,
                       "est_gross_krw": round(gross, 2), "est_cost_krw": round(gross * cost, 2),
                       "est_cash_flow_krw": round(-gross * (1 + cost), 2),
                       "current_weight_pct": 0.0, "planned_weight_pct": gross / nav_est * 100,
                       "atr_prior": bar.get("atr"), "conditions": conditions})
        available -= budget; slots -= 1
    for seq, order in enumerate(orders, 1):
        order["seq"] = seq
    reasons = []
    if not orders:
        reasons.append("스탑 매도 신호 없음" if not sells else "스탑 매도 대상 있음")
        reasons.append("신규 매수 신호 없음" if not eligible else f"매수 후보 {len(eligible)}건 모두 제외(사유 참조)")
    contributions = [{"installment": c["installment"], "amount_krw": c["amount_krw"], "scheduled_date": c["scheduled_date"],
                      "effective_at": contribution_effective(c).isoformat(), "label": cfg["contribution_day"]["label"]} for c in incoming]
    return {
        "schema_version": SCHEMA_VERSION, "account_id": ACCOUNT_ID, "policy_version": cfg["policy_version"],
        "market": market, "trading_day": target.isoformat(), "open_at": opens_at.isoformat(),
        "basis_session": basis, "basis_observed_at": session["observed_at"],
        "skipped_closures": skipped_closures(dt.date.fromisoformat(basis), target, market),
        "quantity_basis": "estimate_from_close",
        "account_snapshot": {
            "nav_est_krw": round(nav_est, 2), "cash_krw": round(st["cash"], 2),
            "incoming_contributions_krw": sum(c["amount_krw"] for c in incoming),
            "reserved_for_earlier_plans_krw": round(reserved, 2), "est_sell_proceeds_krw": round(sell_proceeds, 2),
            "cash_after_plan_est_krw": round(available, 2), "target_budget_krw": round(budget_target, 2),
            "position_count": len(st["positions"]), "slots_free": slots, "marks": st["marks"],
            "principal_krw": round(st["principal"] + sum(c["amount_krw"] for c in incoming), 2)},
        "contributions": contributions, "orders": orders, "excluded": excluded,
        "no_trade_reason": " · ".join(reasons) if reasons else None,
        "nav_timing_note": "계정 평가액은 시장별 최근 종가(KR·US 기준일이 다를 수 있음)로 계산한 추정치",
    }


def decision(plan: dict) -> list:
    """The decision: a few won of NAV drift (float budgets) must not cause a revision or a re-send."""
    return [plan["status"], sorted((o["side"], o["ticker"], o["est_shares"]) for o in plan["orders"]),
            sorted(c["installment"] for c in plan["contributions"]),
            sorted((e["ticker"], e["reason_code"]) for e in plan["excluded"])]


def _plan_dir(market: str, day: str) -> Path:
    return bronze_folder() / "plans" / market / day / POLICY_VERSION


def freeze_plan(body: dict, now: dt.datetime, *, status: str = "active", reason: str | None = None,
                uncancel: bool = False) -> dict:
    """Write revision 1, or an explicit next revision when the decision changed before the open.

    A cancelled latest revision is final: a routine rebuild never reactivates it, only `uncancel=True`.
    """
    folder = _plan_dir(body["market"], body["trading_day"])
    existing = [read_json(p) for p in sorted(folder.glob("r*.json"))]
    latest = existing[-1] if existing else None
    candidate = {**body, "status": status}
    if latest and latest["status"] == "cancelled" and status == "active" and not uncancel:
        return latest
    if uncancel and not (latest and latest["status"] == "cancelled"):
        raise ValueError("only a cancelled plan can be un-cancelled")
    if latest and decision(latest) == decision(candidate):
        return latest  # same decision: no new revision, no duplicate alert
    if now >= market_open(dt.date.fromisoformat(body["trading_day"]), body["market"]):
        raise ValueError("plans are immutable once the targeted open has passed")
    plan = finalize_plan(candidate, latest, now, reason)
    publish_json(folder / f"r{plan['revision']:02d}.json", plan)
    return plan


def finalize_plan(candidate: dict, latest: dict | None, now: dt.datetime, reason: str | None = None) -> dict:
    """Assign revision, ids and freeze time (shared by live Bronze plans and the in-memory backtest)."""
    revision = latest["revision"] + 1 if latest else 1
    plan_id = hashlib.sha256(f"{ACCOUNT_ID}|{candidate['market']}|{candidate['trading_day']}|{POLICY_VERSION}|r{revision}".encode()).hexdigest()[:16]
    orders = [{**order, "order_id": f"{plan_id}-{seq:02d}"} for seq, order in enumerate(candidate["orders"], 1)]
    return {**candidate, "orders": orders, "plan_id": plan_id, "revision": revision, "frozen_at": now.isoformat(),
            "supersedes": latest["plan_id"] if latest else None,
            "revision_reason": reason or ("새 관측으로 결정이 바뀌어 개정" if latest else None)}


def cancel_plan(market: str, day: str, reason: str, now: dt.datetime) -> dict:
    folder = _plan_dir(market, day)
    existing = [read_json(p) for p in sorted(folder.glob("r*.json"))]
    if not existing:
        raise ValueError("no plan to cancel")
    body = {k: v for k, v in existing[-1].items() if k not in ("plan_id", "revision", "frozen_at", "supersedes", "revision_reason", "status")}
    return freeze_plan({**body, "orders": [], "no_trade_reason": f"취소: {reason}"}, now, status="cancelled", reason=f"취소: {reason}")


def uncancel_plan(market: str, day: str, reason: str, now: dt.datetime) -> dict:
    """Explicitly reactivate a cancelled plan by rebuilding it from the data available now (before its open)."""
    body = build_plan(load_bronze(), market, now)
    if body is None or body["trading_day"] != day:
        raise ValueError("the cancelled plan's open has passed or its basis session changed; nothing to reactivate")
    return freeze_plan(body, now, reason=f"취소 해제: {reason}", uncancel=True)
