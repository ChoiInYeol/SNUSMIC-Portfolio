"""The evening message: what each followed strategy trades next and what it holds, as one picture with a short caption.

Sent once for the newest closes and what was decided on them, when the evening refresh has published. Text replaces a picture
that cannot be drawn.

    uv run va orders --dry-run
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from verdict import lake
from verdict.factory.followed import FOLLOWED, Followed
from verdict.prices.calendars import market_close, market_open
from verdict.site.catalog import STRATEGIES
from verdict.telegram.delivery import chunk, deliver, pictures, preview

KST = ZoneInfo("Asia/Seoul")
SITE = "https://verdict-archive.vercel.app"
TITLE = "오늘 할 일"
EVENING = 16  # from this hour in Seoul the Korean close is in and both opens are ahead
INDEX, PLACE = {"KOSPI": "코스피가", "SP500": "S&P 500이"}, {"KR": "국내", "US": "미국"}
UNIT, AMOUNT = 100_000_000, "1억원"  # what the shares are counted for; with a tenth of it up to half of them come to less than one. The bot does any other amount
FEW, WAITING = 5, 5  # so many shares are listed on an evening without a trade as well; so many names of what comes next
COUNTED = f"수량은 전략마다 {AMOUNT}을 넣을 때의 수량입니다. 손절가는 없습니다."
TRADED, KEPT = "이미 가진 수량과 다른 만큼만 사고파세요.", "수량은 지금 시작할 때 살 수량입니다. 이미 보유하고 있으면 그대로 두세요."  # under a list with and without a trade
UNRANKED = "순위를 계산할 자료가 아직 들어오지 않아 다음에 살 종목을 알 수 없습니다."
RS = "RS는 최근 1년 주가가 같은 시장의 다른 종목보다 얼마나 강했는지를 1~99로 나타내며, 99가 가장 강합니다."

Closes = list[tuple[str, dt.date]]


def day_text(value: str | dt.date) -> str:
    day = dt.date.fromisoformat(value) if isinstance(value, str) else value
    return f"{day.month}월 {day.day}일({'월화수목금토일'[day.weekday()]})"


def price_text(value: float, market: str) -> str:
    return f"${value:,.2f}" if market == "US" else f"{value:,.0f}원"


def _closes(followed: Followed, plan: dict) -> Closes:
    """The market whose close decided first, then the other one it holds shares of, each with the last close seen."""
    return [(m["market"], dt.date.fromisoformat(m["as_of"])) for m in plan["trend"]["markets"]] if plan["trend"] else [(followed.markets[0], dt.date.fromisoformat(plan["as_of"]))]


def _trades(plan: dict, now: dt.datetime) -> list[str]:
    """What to sell and buy, market by market, and when. Empty without a trade, or once the session is over that it was meant for."""
    out = []
    for trade in plan["trades"]:
        market, day = trade["market"], dt.date.fromisoformat(trade["day"])
        if now < market_close(day, market):
            opens = market_open(day, market)
            at = f"{day_text(opens.astimezone(KST).date())} {opens.astimezone(KST):%H:%M}"
            out += [f"{PLACE[market]} {at}에 시가로 사고팝니다." if now < opens else f"{PLACE[market]} 시장이 {at}에 이미 열렸습니다.", *trade["lines"]]
    return out


def _news(plan: dict) -> list[str]:
    """What else a strategy's first evenings have to say."""
    return [plan["news"]] if plan["news"] else []


def _next(followed: Followed, plan: dict) -> str:
    """When it decides next, and the evening that tells it: a close of New York is known here on a later weekday."""
    if plan["next"] <= plan["as_of"]:
        return "판단에 필요한 자료를 기다립니다. 그때까지 보유 종목을 그대로 둡니다."
    day = evening = dt.date.fromisoformat(plan["next"])
    if followed.markets[0] == "US":
        evening += dt.timedelta(days=1)
    while evening.weekday() > 4:
        evening += dt.timedelta(days=1)
    return f"다음 판단일 {day_text(day)}, 결과는 {'그날' if evening == day else day_text(evening)} 저녁"


def _held(plan: dict, trades: list[str]) -> str:
    """보유: 국내 종목 40%, 미국 종목 35%, 올웨더 25%. With trades ahead it is what they lead to. A fund has no RS."""
    parts = {f"{place} 종목": sum(i["weight_pct"] for i in plan["items"] if i["market"] == market and i["rs"] is not None) for market, place in PLACE.items()}
    parts["올웨더"] = sum(i["weight_pct"] for i in plan["items"] if i["rs"] is None)
    return ("매매 뒤 보유: " if trades else "보유: ") + ", ".join(f"{name} {round(4 * weight) / 4:g}%" for name, weight in parts.items() if weight)


def _state(followed: Followed, plan: dict) -> list[str]:
    """What the next decision hangs on: each country's index beside its average, or the held shares that have slipped."""
    if not plan["trend"]:
        stays = followed.plan.stays
        out = [f"{i['name']}({f'{i["rank"]}위' if i['rank'] else '순위 없음'})" for i in plan["items"] if not i["rank"] or i["rank"] > stays] if plan["waiting"] else []
        return [f"지금 {stays}위 밖에 있는 종목: {', '.join(out)}. 판단일에도 그러면 팝니다."] if out else []
    lines, average = [], plan["trend"]["average"]
    for m in plan["trend"]["markets"]:
        own, by = f"{PLACE[m['market']]} 종목", f"{INDEX[m['index']]} {average}일선보다 {abs(m['gap']):.1f}%"
        held = any(i["market"] == m["market"] and i["rs"] is not None for i in plan["items"])
        lines.append(f"{by} 높아 {own}을 {'보유합니다' if held else '살 수 있습니다'}." if m["up"] else
                     f"{by} 낮습니다. 판단일 종가에도 낮으면 {own}을 팝니다." if held else f"{by} 낮아 {own}은 사지 않습니다.")
    return lines


def _waiting(plan: dict) -> list[str]:
    """The strongest shares that are not held, and when they are bought."""
    if not plan["waiting"]:
        return [UNRANKED]
    if not plan["trend"]:
        return [f"다음 순위: {', '.join(f'{i["rank"]}위 {i["name"]}' for i in plan['waiting'][:WAITING])}"]
    names = {m["market"]: ", ".join([i["name"] for i in plan["waiting"] if i["market"] == m["market"]][:WAITING]) for m in plan["trend"]["markets"]}
    return [f"{PLACE[m['market']]} 매수 대기 종목: {names[m['market']]}. "
            + ("판단일에 새로 살 종목이 필요하면" if m["up"] else f"판단일 종가에 {INDEX[m['index']]} {plan['trend']['average']}일선보다 높으면") + " 순서대로 삽니다."
            for m in plan["trend"]["markets"] if names[m["market"]]]


def _listed(plan: dict, trades: list[str]) -> bool:
    """Whether each share is named with its count: when there is something to trade, or when they are few."""
    return bool(trades) or len(plan["items"]) <= FEW and all(i["rs"] is not None for i in plan["items"])


def _why(item: dict, plan: dict) -> str:
    if item["rs"] is None:
        return f"{item['reason']} ETF"
    return f"RS {item['rs']}, {item['reason']}" if plan["trend"] else ", ".join(filter(None, [item["rank"] and f"지금 {item['rank']}위", item["reason"]]))


def _count(item: dict, usdkrw: float) -> str:
    shares = int(UNIT * item["weight_pct"] / 100 / (item["price"] * (usdkrw if item["market"] == "US" else 1) * 1.003))
    return f"{shares:,}주" if shares else "1주 미만"


def _each(ideas: dict, now: dt.datetime) -> list[tuple[Followed, dict, list[str]]]:
    return [(f, plan := ideas["strategies"][f.key], _trades(plan, now)) for f in FOLLOWED]


def _notes(each: list[tuple[Followed, dict, list[str]]]) -> list[str]:
    shown = [plan for _, plan, trades in each if _listed(plan, trades)]
    return ([COUNTED] if shown else []) + ([RS] if any(plan["trend"] and i["rs"] is not None for plan in shown for i in plan["items"]) else [])


def _seen(each: list[tuple[Followed, dict, list[str]]]) -> str:
    """국내 12월 28일(월), 미국 12월 24일(목) 종가: the newest close of each market."""
    last = {market: max(day for f, plan, _ in each for of, day in _closes(f, plan) if of == market) for market in PLACE}
    return ", ".join(f"{PLACE[market]} {day_text(day)}" for market, day in last.items()) + " 종가"


def _word(trades: list[str]) -> str:
    return "매매 있음" if trades else "매매 없음"


def text(ideas: dict, now: dt.datetime) -> list[str]:
    """The message without a picture."""
    each = _each(ideas, now)
    lines = [TITLE, _seen(each)]
    for f, plan, trades in each:
        lines += ["", f"[{STRATEGIES[f.key]}] {_word(trades)}", *trades]
        if _listed(plan, trades):
            lines += [*(f"{i['name']} {_count(i, ideas['usdkrw'])} ({i['weight_pct']:g}%, {_why(i, plan)})" for i in plan["items"]), TRADED if trades else KEPT]
        lines += [*([_held(plan, trades)] if plan["trend"] else []), *_state(f, plan), *_news(plan), *_waiting(plan), _next(f, plan)]
    return chunk([*lines, "", *_notes(each), SITE], f"{TITLE} (계속)\n")


def card(ideas: dict, now: dt.datetime) -> list:
    from verdict.telegram.card import Photo, e, render, table
    each = _each(ideas, now)
    body = f'<h1>{TITLE}</h1><p class="sub">{_seen(each)}</p>'
    for f, plan, trades in each:
        body += f'<section><h2>{e(STRATEGIES[f.key])}<span class="{"" if trades else "muted"}">{_word(trades)}</span></h2>'
        if trades:
            body += '<div class="todo">' + "".join(f"<p>{e(line)}</p>" for line in trades) + "</div>"
        if plan["trend"]:
            body += f"<p><b>{e(_held(plan, trades))}</b></p>"
        body += "".join(f"<p>{e(line)}</p>" for line in [*_state(f, plan), *_news(plan)])
        if _listed(plan, trades):
            body += table([("종목", False), ("비중", True), ("수량", True), ("종가", True)], [
                [f"{e(i['name'])}<small>{e(_why(i, plan))}</small>", f"{i['weight_pct']:g}%",
                 f"<b>{_count(i, ideas['usdkrw'])}</b>", price_text(i["price"], i["market"])] for i in plan["items"]])
            body += f'<p class="muted">{TRADED if trades else KEPT}</p>'
        body += "".join(f'<p class="muted">{e(line)}</p>' for line in _waiting(plan)) + f"<p>{e(_next(f, plan))}</p></section>"
    notes = _notes(each)
    if notes:
        body += f"<footer>{'<br>'.join(e(line) for line in notes)}</footer>"
    caption = [f"{STRATEGIES[f.key]}: {_word(trades)}" for f, _, trades in each]
    return [Photo(png, "\n".join([*caption, "내 금액에 맞춘 수량: /buy 3000만", SITE])) for png in render([body])]


def tonight(now: dt.datetime) -> dict | None:
    """Both strategies on the evening of a new Korean close, or of a decision told today, for Seoul may be closed when New York is not.
    What one of them has to trade goes out until the session is over that it is meant for: the evening's run can fail."""
    ideas = json.loads(lake.GOLD_IDEAS.read_text(encoding="utf-8"))
    each, here = _each(ideas, now), now.astimezone(KST)
    if any(trades for _, _, trades in each):
        return ideas
    return ideas if here.hour >= EVENING and here.date().isoformat() in {ideas["as_of"], *(plan["told"] for _, plan, _ in each)} else None


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="va orders", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true", help="send again even if this was delivered")
    p.add_argument("--now", help="ISO time, of Seoul unless it names a zone; dry-run only")
    p.add_argument("--receipt", type=Path, default=lake.ROOT / "artifacts" / "telegram" / "orders.json")
    args = p.parse_args(argv)
    if args.now and not args.dry_run:
        p.error("--now is only allowed with --dry-run")
    now = dt.datetime.fromisoformat(args.now) if args.now else dt.datetime.now(KST)
    now = now if now.tzinfo else now.replace(tzinfo=KST)
    ideas = tonight(now)
    if not ideas:
        print("nothing new this evening; nothing to send")
        return 0
    if args.dry_run:
        preview(pictures(lambda: card(ideas, now), lambda: text(ideas, now)))
        return 0
    if not (os.environ.get("TELEGRAM_BOT_TOKEN", "").strip() and os.environ.get("TELEGRAM_CHAT_ID", "").strip()):
        print("::warning::TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set: nothing sent")
        return 0
    scope = [f"ideas:{f.key}:{plan['as_of']}:{plan['next']}" for f, plan, _ in _each(ideas, now)]  # `next` moves on when a later run of the same evening decides
    return deliver(pictures(lambda: card(ideas, now), lambda: text(ideas, now)), scope=scope, receipt=args.receipt, force=args.force)


if __name__ == "__main__":
    raise SystemExit(main())
