"""The evening message: what the followed strategies hold and change, then the funded mock account's next-open orders.

One message a day, sent when the evening refresh has published. The buy candidates are one picture, the account's orders
and holdings with their stops the next; each has a short caption, and text replaces a picture that cannot be drawn.

A market's plan goes out only when it is today's: frozen from that market's latest completed session (own cutoff
and holidays) and its targeted open has not started. A plan already delivered before its open needs nothing more.
A missing, older or undelivered late plan means the pipeline or prices are not ready: the picture says so, the
exit code is nonzero, and a stale plan is never re-sent as today's. Each plan revision is delivered at most once
per recipient, and the candidates once per close.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from verdict import lake
from verdict.portfolio.account.rules import ACCOUNT_ID, MARKETS, expected_session, price_text
from verdict.portfolio.book import affordable
from verdict.prices.calendars import market_open, next_trading_day
from verdict.telegram.delivery import chunk, deliver, delivered, pictures, preview


KST = ZoneInfo("Asia/Seoul")
SIDE = {"buy": "매수", "sell": "매도"}
COUNTRY = {"KR": "한국", "US": "미국"}
SITE = "https://verdict-archive.vercel.app"
EVENING = 16  # from this hour in Seoul the Korean close is in and both opens are ahead
UNIT = 10_000_000  # the candidates count shares per 1,000만원; the bot does any other amount
TREND_TITLES = {"steady": "리포트 종목", "KOSPI200": "코스피 200", "KOSDAQ150": "코스닥 150"}
NAMES = {"steady": "리포트 듀얼 모멘텀", "KOSPI200": "코스피 200 듀얼 모멘텀"}
IDEA_ROWS = 5


def validate(doc: dict) -> None:
    if doc.get("schema_version") != "1.0" or doc.get("mode") != "forward_paper_funded" or doc.get("account_id") != ACCOUNT_ID:
        raise ValueError("expected the funded forward-paper account artifact")
    perf = doc["performance"]
    start = doc["seed"]["principal_krw"] if doc.get("seed") else perf["initial_capital_krw"]
    if abs(start + sum(c["amount_krw"] for c in doc["contributions"]) - perf["principal_krw"]) > 0.01:
        raise ValueError("principal does not reconcile with contributions")
    if abs(perf["cash_krw"] + sum(p["value_krw"] for p in doc["positions"]) - perf["nav_krw"]) > 1:
        raise ValueError("NAV does not reconcile with cash and positions")


def todays_plans(doc: dict, now: dt.datetime, receipt: Path | None = None) -> tuple[list[dict], list[str]]:
    plans, problems = [], []
    for market in MARKETS:
        expected = expected_session(market, now).isoformat()
        plan = doc["latest_plans"].get(market)
        seeded = ((doc.get("segments") or {}).get("backtest") or {}).get("marks", {}).get(market)
        if plan is None and seeded and seeded >= expected:
            continue  # opened after this close: the first plan follows the market's next one
        if plan is None or plan["basis_session"] < expected:
            problems.append(f"{market}: {expected} 종가 기준 계획 없음, 전송하지 않음")
        elif market_open(dt.date.fromisoformat(plan["trading_day"]), market) <= now:
            if receipt is not None and delivered(f"orders:{plan['plan_id']}", receipt):
                continue  # the morning refresh runs in the Korean session, after the evening one sent this plan
            problems.append(f"{market}: {plan['trading_day']} 시가가 이미 지남, 재전송하지 않음")
        else:
            plans.append(plan)
    return plans, problems


def day_text(value: str) -> str:
    day = dt.date.fromisoformat(value)
    return f"{day.month}월 {day.day}일({'월화수목금토일'[day.weekday()]})"


def _summary(plan: dict) -> str:
    """매수 1건, 매도 2건"""
    if plan["status"] == "cancelled":
        return "계획 취소"
    counts = [(SIDE[side], sum(o["side"] == side for o in plan["orders"])) for side in ("sell", "buy")]
    return ", ".join(f"{name} {n}건" for name, n in counts if n) or "주문 없음"


def _skipped(plan: dict) -> str:
    """Signals the account passed over, except what it already owns."""
    names = dict.fromkeys(f"{x['name']} {x['reason']}" for x in plan["excluded"] if x["reason_code"] != "already_held")
    return "매수 제외: " + ", ".join(names) if names else ""


def _snapshot(plans: list[dict]) -> dict:
    """The account after every plan: the later plan has set aside the earlier one's money."""
    return min((p["account_snapshot"] for p in plans), key=lambda s: s["cash_after_plan_est_krw"])


def _holdings(doc: dict) -> list[dict]:
    return sorted(doc["positions"], key=lambda p: (not p["pending_exit"], -p["value_krw"]))


def _stop(p: dict) -> str:
    return "매도 대기" if p["pending_exit"] else "-" if p["stop"] is None else price_text(p["stop"], p["market"])


def messages(doc: dict, plans: list[dict], missing: list[str] = ()) -> list[str]:
    """The orders as text, for when the picture cannot be drawn."""
    snap = _snapshot(plans)
    lines = ["오늘의 주문 (모의 계좌)", f"평가액 {snap['nav_est_krw']:,.0f}원, 주문 후 현금 {snap['cash_after_plan_est_krw']:,.0f}원"]
    for plan in plans:
        revised = " (정정)" if plan["revision"] > 1 else ""
        lines += ["", f"{COUNTRY[plan['market']]} {day_text(plan['trading_day'])} 시가{revised}: {_summary(plan)}"]
        if plan["status"] != "cancelled":
            lines += [f"{SIDE[o['side']]} {o['name']} {o['est_shares']:,}주, 약 {abs(o['est_cash_flow_krw']):,.0f}원. {o['reason']}" for o in plan["orders"]]
        lines += [text for text in (_skipped(plan),) if text]
        lines += [f"입금 {c['amount_krw']:,.0f}원 반영" for c in plan["contributions"]]
    lines += [f"\n{COUNTRY[m]}: 계획 없음, 주문 보류" for m in missing]
    lines += ["", f"보유 {len(doc['positions'])}종목", *(f"{p['name']} {p['shares']:,}주, 손절가 {_stop(p)}" for p in _holdings(doc))]
    lines += ["", "수량은 종가 기준이며 시가에 따라 바뀝니다.", f"{SITE}/portfolio#account"]
    return chunk(lines, "오늘의 주문 (계속)\n")


def card(doc: dict, plans: list[dict], missing: list[str] = ()) -> list:
    """Every plan of the evening and the holdings with their stops, as one picture."""
    from verdict.telegram.card import Photo, e, pct, render, stats, table, tone, won
    snap = _snapshot(plans)
    gain = snap["nav_est_krw"] - snap["principal_krw"]
    body = '<h1>오늘의 주문</h1><p class="sub">모의 계좌, 실제 주문 아님</p>' + stats([
        ("평가액", won(snap["nav_est_krw"]), ""), ("누적 손익", won(gain, sign=True), tone(gain)), ("주문 후 현금", won(snap["cash_after_plan_est_krw"]), "")])
    for plan in plans:
        revised = " (정정)" if plan["revision"] > 1 else ""
        body += f'<h2>{COUNTRY[plan["market"]]} {day_text(plan["trading_day"])} 시가{revised}</h2>'
        if plan["orders"] and plan["status"] != "cancelled":
            body += table([("", False), ("종목", False), ("수량", True), ("금액", True)], [
                [f'<b class="{"up" if o["side"] == "buy" else "down"}">{SIDE[o["side"]]}</b>', f"{e(o['name'])}<small>{e(o['reason'])}</small>",
                 f"<b>{o['est_shares']:,}주</b>", won(abs(o["est_cash_flow_krw"]))] for o in plan["orders"]])
        else:
            body += f'<p class="muted">{_summary(plan)}</p>'
        if skipped := _skipped(plan):
            body += f'<p class="muted">{e(skipped)}</p>'
        for c in plan["contributions"]:
            body += f'<p class="muted">입금 {won(c["amount_krw"])} 반영</p>'
    for market in missing:
        body += f'<h2>{COUNTRY[market]}</h2><p class="muted">계획 없음, 주문 보류</p>'
    rows = [[f"{e(p['name'])}", f"{p['shares']:,}주", f'<span class="{tone(p["value_krw"] - p["cost_krw"])}">{pct((p["value_krw"] / p["cost_krw"] - 1) * 100, 1)}</span>',
             price_text(p["last_close"], p["market"]), _stop(p)] for p in _holdings(doc)]
    if rows:
        body += f"<h2>보유 {len(rows)}종목</h2>" + table([("종목", False), ("수량", True), ("수익률", True), ("현재가", True), ("손절가", True)], rows)
    body += "<footer>수량은 종가 기준이며 시가에 따라 바뀝니다.</footer>"
    caption = ", ".join([*(f"{COUNTRY[p['market']]} {_summary(p)}" for p in plans), *(f"{COUNTRY[m]} 계획 없음" for m in missing)])
    return [Photo(png, f"{caption}\n{SITE}/portfolio#account") for png in render([body])]


def _closes(ideas: dict) -> str:
    """12월 23일(수) 종가, or each market's own day when a list holds American shares."""
    us = [i["quote_date"] for g in ideas["lists"] for i in g["items"] if i["market"] == "US"]
    return f"{day_text(ideas['as_of'])} 종가" if not us or max(us) == ideas["as_of"] else f"한국 {day_text(ideas['as_of'])}, 미국 {day_text(max(us))} 종가"


def _decision(ideas: dict) -> list[str]:
    """What is to be sold and bought tonight, list by list."""
    changed = [g for g in ideas.get("lists", []) if g.get("decision")]
    return [f"{NAMES[g['key']]}: {line}" if n == 0 and len(changed) > 1 else line for g in changed for n, line in enumerate(g["decision"])]


def _parked(ideas: dict) -> list[dict]:
    """Lists whose index does not trend up hold the same funds: one table for all, but for one still waiting for its data."""
    return [g for g in ideas["lists"] if g["trend"] and not g["trend"]["up"] and g["trend"]["next"] >= ideas["as_of"]]


def _count(item: dict, ideas: dict) -> int:
    return int(UNIT * item["weight_pct"] / 100 / (item["price"] * (ideas["usdkrw"] if item["market"] == "US" else 1) * 1.003))


def _signal_note(ideas: dict) -> str:
    """The model itself buys a new signal only while it has money left."""
    book = json.loads(lake.GOLD_SOTA_PORTFOLIO.read_text(encoding="utf-8"))
    if book["as_of"] != ideas["as_of"]:
        return ""  # the book did not rebuild tonight: it knows neither the signal nor what money is left
    funded = affordable(book)
    left = [i["name"] for g in ideas["lists"] if not g["trend"] for i in g["items"] if i["ticker"] not in funded]
    return f"모델은 남은 자금이 없어 매수하지 않음: {', '.join(left)}" if left else ""


def ideas_text(ideas: dict) -> list[str]:
    """The candidates as text, for when the picture cannot be drawn."""
    lines = ["매수 후보", f"{_closes(ideas)}, 목록별 1,000만원 기준"]
    if words := _decision(ideas):
        lines += ["", "오늘 판단", *words]
    parked = _parked(ideas)
    for group in [g for g in ideas["lists"] if g not in parked[1:]]:
        same = parked if group in parked else [group]
        lines += ["", "매수 신호" if not group["trend"] else ", ".join(TREND_TITLES[g["key"]] for g in same) + (" 추세장" if group["trend"]["up"] else " 하락장")]
        lines += [f"{i['name']} {_count(i, ideas):,}주" for i in group["items"]] or ["해당 없음"]
        lines += [note] if not group["trend"] and (note := _signal_note(ideas)) else []
    return chunk([*lines, "", f"{SITE}/ideas"], "매수 후보 (계속)\n")


def ideas_card(ideas: dict) -> list:
    """What could be bought at the next open: the signals, then the strongest of each list."""
    from verdict.telegram.card import Photo, e, render, table
    body = f'<h1>매수 후보</h1><p class="sub">{_closes(ideas)}, 목록별 1,000만원 기준</p>'
    if lines := _decision(ideas):
        body += "<h2>오늘 판단</h2>" + "".join(f"<p>{e(line)}</p>" for line in lines)
    parked = _parked(ideas)
    for group in [g for g in ideas["lists"] if g not in parked[1:]]:
        same = parked if group in parked else [group]
        rows = []
        for i in group["items"][:IDEA_ROWS if group["key"] in ("KOSPI200", "KOSDAQ150") else None]:
            shares = _count(i, ideas)
            stop = "" if i["stop"] is None else f"<small class=down>손절가 {price_text(i['stop'], i['market'])}</small>"
            rows.append([f"{e(i['name'])}{' <span class=muted>모델 보유</span>' if i['held'] else ''}<small>{f'RS {i['rs']}, ' if i['rs'] else ''}{e(i['reason'])}</small>",
                         f"<b>{shares:,}주</b>" if shares else "<span class=muted>1주 미만</span>",
                         f"{price_text(i['price'], i['market'])}{stop}"])
        if trend := group["trend"]:
            title = ", ".join(TREND_TITLES[g["key"]] for g in same) + (" 추세장" if trend["up"] else " 하락장")
            line = "이동평균선" if len({g["trend"]["average"] for g in same}) > 1 else f"{trend['average']}일선"
            note = f"지수가 {line} {'위라 RS 상위 종목' if trend['up'] else '아래라 올웨더'} 보유. "
            note += "변경 없음. " if group["key"] == "steady" and not _decision(ideas) and trend["next"] > ideas["as_of"] else ""
            note += f"다음 판단 {day_text(min(g['trend']['next'] for g in same))}" if trend["next"] >= ideas["as_of"] else "판단일이 지나 자료 갱신 대기 중"
        else:
            title, note = "매수 신호", _signal_note(ideas)
        body += f"<h2>{e(title)}</h2>" + (f'<p class="muted">{e(note)}</p>' if note else "") + (table([("종목", False), ("수량", True), ("현재가", True)], rows) if rows else '<p class="muted">해당 없음</p>')
        for g in same if group["trend"] else ():
            if g["waiting"]:
                body += f'<h2>상승장이 되면 살 {TREND_TITLES[g["key"]]}</h2><p class="muted">{day_text(trend["next"])} 종가에 {"코스피 200이" if g["key"] == "KOSPI200" else "코스피가"} {g["trend"]["average"]}일선 위면 매수</p>'
                body += table([("종목", False), ("RS", True), ("현재가", True)], [[f"{e(i['name'])}<small>{e(i['reason'])}</small>", f"<b>{i['rs'] or '-'}</b>", price_text(i["price"], i["market"])] for i in g["waiting"][:IDEA_ROWS]])
    body += "<footer>손절가가 있으면 종가가 그 아래일 때 다음 거래일 시가에 매도. 수량은 전체 목표이며 보유 수량과 다른 만큼만 주문</footer>"
    return [Photo(png, f"금액을 보내면 수량을 계산합니다. 예: 3000만\n{SITE}/ideas") for png in render([body])]


def todays_ideas(now: dt.datetime) -> dict | None:
    """The candidate lists on the evening of their own close, never after the opens they are meant for. The month's
    decision may still go out until Seoul opens: the evening's run can fail, and the year ends with days off."""
    if not lake.GOLD_IDEAS.exists():
        return None
    ideas = json.loads(lake.GOLD_IDEAS.read_text(encoding="utf-8"))
    day = dt.date.fromisoformat(ideas["as_of"])
    if _decision(ideas) and now < market_open(next_trading_day(day, "KR"), "KR"):
        return ideas
    return ideas if now.astimezone(KST).hour >= EVENING and day == now.astimezone(KST).date() else None


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="va orders", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dry-run", action="store_true"); p.add_argument("--force", action="store_true")
    p.add_argument("--ideas-only", action="store_true", help="the mock account did not pass its check: send the candidates alone, and fail")
    p.add_argument("--data", type=Path, default=lake.GOLD_FUNDED_ACCOUNT)
    p.add_argument("--now", help="ISO instant, dry-run only (render a past day's plans)")
    p.add_argument("--receipt", type=Path, default=lake.ROOT / "artifacts" / "telegram" / "orders.json")
    args = p.parse_args(argv)
    if args.now and not args.dry_run:
        p.error("--now is only allowed with --dry-run")
    now = dt.datetime.fromisoformat(args.now) if args.now else utc_now()
    doc, plans, problems = None, [], []
    if args.ideas_only:
        problems = ["모의 계좌 검사 실패, 주문은 전송하지 않음"]
    elif not args.data.exists():
        print(f"{ACCOUNT_ID} has not started (no {args.data.name}); nothing to send."); return 0
    else:
        doc = json.loads(args.data.read_text(encoding="utf-8"))
        validate(doc)
        plans, problems = todays_plans(doc, now, args.receipt)
    for problem in problems:
        print(problem)
    unsent = [plan for plan in plans if args.force or args.dry_run or not delivered(f"orders:{plan['plan_id']}", args.receipt)]
    ideas = todays_ideas(now)
    if not unsent and not ideas:
        return 1 if problems else 0
    if not args.dry_run and not (os.environ.get("TELEGRAM_BOT_TOKEN", "").strip() and os.environ.get("TELEGRAM_CHAT_ID", "").strip()):
        # Not configured is not a failure of today's pipeline: warn (visible in Actions) and skip.
        print("::warning::TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set — skipping delivery (nothing sent).")
        return 1 if problems else 0
    status = 0
    if ideas:
        chunks = pictures(lambda: ideas_card(ideas), lambda: ideas_text(ideas))
        if args.dry_run:
            preview(chunks)
        elif chunks:
            status = deliver(chunks, scope=f"ideas:{ideas['as_of']}", receipt=args.receipt, force=args.force)
    if unsent:
        missing = [problem[:2] for problem in problems]
        chunks = pictures(lambda: card(doc, unsent, missing), lambda: messages(doc, unsent, missing))
        if args.dry_run:
            preview(chunks)
        else:
            status = max(status, deliver(chunks, scope=[f"orders:{plan['plan_id']}" for plan in unsent], receipt=args.receipt, force=args.force))
    return 1 if problems else status


if __name__ == "__main__":
    raise SystemExit(main())
