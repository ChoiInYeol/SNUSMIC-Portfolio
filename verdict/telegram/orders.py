"""The evening message: what each followed strategy trades next and what it holds, as one picture with a short caption, and a second
one for a long list.

Sent once for the newest closes and what was decided on them, when the evening refresh has published. Text replaces a picture
that cannot be drawn.

    uv run va orders --dry-run
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
from decimal import ROUND_HALF_UP, Decimal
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
FUND = {"KOSPI": "코스피 ETF", "SP500": "S&P 500 ETF", "NASDAQ100": "나스닥 100 ETF"}  # what a purchase is compared with, by its index
UNIT, AMOUNT = 100_000_000, "1억원"  # what the shares are counted for; with a tenth of it up to half of them come to less than one. The bot does any other amount
FEW, WAITING, SOLD = 5, 5, 5  # so many shares are listed on an evening without a trade as well; so many names of what comes next, and of what leaves or was sold
LONG = 8  # more shares than these stand in two columns on a picture of their own: Telegram shrinks a high one until it cannot be read
LATELY = dt.timedelta(days=7)
COUNTED = f"수량은 전략마다 {AMOUNT}을 넣을 때의 수량입니다. 손절가는 없습니다."
TRADED, KEPT = "이미 가진 수량과 다른 만큼만 사고파세요.", "수량은 지금 시작할 때 살 수량입니다. 이미 보유하고 있으면 그대로 두세요."  # under a list with and without a trade
UNRANKED = "순위를 계산할 자료가 아직 들어오지 않아 다음에 살 종목을 알 수 없습니다."
RS = "RS는 최근 1년 주가가 같은 시장의 다른 종목보다 얼마나 강했는지를 1~99로 나타내며, 99가 가장 강합니다."
RETURN = "현재 수익률"
BASIS = "수익률은 환율과 거래비용을 반영한 원화 기준입니다. 종목별 수익률에 함께 적은 ETF 수익률은 같은 기간의 벤치마크입니다."
EARLY = "공개 전의 편입과 편출은 같은 규칙을 과거 시세에 적용한 백테스트입니다."

Closes = list[tuple[str, dt.date]]


def day_text(value: str | dt.date) -> str:
    day = dt.date.fromisoformat(value) if isinstance(value, str) else value
    return f"{day.month}월 {day.day}일({'월화수목금토일'[day.weekday()]})"


def price_text(value: float, market: str) -> str:
    return f"${value:,.2f}" if market == "US" else f"{value:,.0f}원"


def seen(value: float, step: str = "0.1") -> Decimal:
    """Rounded as the site does: half away from zero."""
    return Decimal(value).quantize(Decimal(step), ROUND_HALF_UP)


def pct_text(value: float | Decimal | None) -> str:
    """+68.7%, -7.6%, and 0.0% for what rounds to nothing."""
    return "–" if value is None else f"{seen(value):+,}%" if seen(value) else "0.0%"


def _by(day: str, plan: dict) -> str:
    """08.21, or 2025.08.21 for a day of another year than the last close."""
    return day.replace("-", ".")[5 if day[:4] == plan["as_of"][:4] else 0:]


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
        return "리밸런싱에 필요한 자료를 기다립니다. 그때까지 보유 종목을 그대로 둡니다."
    day = evening = dt.date.fromisoformat(plan["next"])
    if followed.markets[0] == "US":
        evening += dt.timedelta(days=1)
    while evening.weekday() > 4:
        evening += dt.timedelta(days=1)
    return f"다음 리밸런싱일 {day_text(day)}, 결과는 {'그날' if evening == day else day_text(evening)} 저녁"


def _parts(plan: dict) -> list[tuple[str, list[dict]]]:
    """What it holds, country by country and then the funds: 국내 종목 40%. A fund has no RS."""
    parts = [(f"{place} 종목", [i for i in plan["items"] if i["market"] == market and i["rs"] is not None]) for market, place in PLACE.items()]
    return [(f"{name} {round(4 * sum(i['weight_pct'] for i in items)) / 4:g}%", items) for name, items in [*parts, ("올웨더", [i for i in plan["items"] if i["rs"] is None])] if items]


def _held(plan: dict, trades: list[str]) -> str:
    """보유: 국내 종목 40%, 미국 종목 35%, 올웨더 25%. With trades ahead it is what they lead to."""
    return ("매매 후 보유: " if trades else "보유: ") + ", ".join(name for name, _ in _parts(plan))


def _state(followed: Followed, plan: dict) -> list[str]:
    """What the next decision hangs on: each country's index beside its average, or the held shares that have slipped."""
    if not plan["trend"]:
        stays = followed.plan.stays
        out = [f"{i['name']}({f'{i["rank"]}위' if i['rank'] else '순위 없음'})" for i in plan["items"] if not i["rank"] or i["rank"] > stays] if plan["waiting"] else []
        return [f"지금 {stays}위 밖에 있는 종목: {', '.join(out)}. 리밸런싱일에도 그러면 팝니다."] if out else []
    lines, average = [], plan["trend"]["average"]
    for m in plan["trend"]["markets"]:
        own, by = f"{PLACE[m['market']]} 종목", f"{INDEX[m['index']]} {average}일선보다 {abs(m['gap']):.1f}%"
        held = any(i["market"] == m["market"] and i["rs"] is not None for i in plan["items"])
        lines.append(f"{by} 높아 {own}을 {'보유합니다' if held else '살 수 있습니다'}." if m["up"] else
                     f"{by} 낮습니다. 리밸런싱일 종가에도 낮으면 {own}을 팝니다." if held else f"{by} 낮아 {own}은 사지 않습니다.")
    return lines


def _earned(plan: dict) -> list[tuple[str, str, str]]:
    """What it has made since the first of what it holds now came in, beside its index funds, and what the shares sold within a year have
    brought: label, figure and note."""
    out, signal, sold = [], plan["signal"], plan["sold"]
    if signal:
        first, other = signal["indexes"]
        out += [("누적 수익률", pct_text(signal["return_pct"]), f"{_by(signal['entry_date'], plan)} 편입 이후"),
                ("벤치마크", pct_text(first["return_pct"]), FUND[first["key"]]), ("", pct_text(other["return_pct"]), FUND[other["key"]])]
    if sold["scored"]:
        out += [("평균 실현 수익률", pct_text(sold["avg_return_pct"]), f"최근 1년 편출 {sold['scored']}종목"),
                ("승률", f"{seen(100 * sold['won'] / sold['scored'], '1')}%", f"{sold['scored']}종목 중 {sold['won']}종목")]
    return out


def _gone(plan: dict) -> list[str]:
    """What the shares that leave at the next open have made, and what those sold in the last days have brought."""
    lately = (dt.date.fromisoformat(plan["as_of"]) - LATELY).isoformat()
    return [f"{title}: {', '.join(f'{p["name"]} {pct_text(p["return_pct"])}' for p in which[:SOLD])}{f' 외 {len(which) - SOLD}종목' if len(which) > SOLD else ''}" for title, which in (
        ("편출 예정 종목의 현재 수익률", plan["leaving"]), ("최근 1주 편출 종목의 실현 수익률", [p for p in plan["sold"]["picks"] if p["exit_date"] > lately])) if which]


def _waiting(plan: dict) -> list[str]:
    """The strongest shares that are not held, and when they are bought."""
    if not plan["waiting"]:
        return [UNRANKED]
    if not plan["trend"]:
        return [f"다음 순위: {', '.join(f'{i["rank"]}위 {i["name"]}' for i in plan['waiting'][:WAITING])}"]
    names = {m["market"]: ", ".join([i["name"] for i in plan["waiting"] if i["market"] == m["market"]][:WAITING]) for m in plan["trend"]["markets"]}
    return [f"{PLACE[m['market']]} 매수 대기 종목: {names[m['market']]}. "
            + ("리밸런싱일에 새로 살 종목이 필요하면" if m["up"] else f"리밸런싱일 종가에 {INDEX[m['index']]} {plan['trend']['average']}일선보다 높으면") + " 순서대로 삽니다."
            for m in plan["trend"]["markets"] if names[m["market"]]]


def _listed(plan: dict, trades: list[str]) -> bool:
    """Whether each share is named with its count: when there is something to trade, or when they are few."""
    return bool(trades) or len(plan["items"]) <= FEW and all(i["rs"] is not None for i in plan["items"])


def _why(item: dict, plan: dict) -> str:
    place = f"{item['reason']} ETF" if item["rs"] is None else f"RS {item['rs']}, {item['reason']}" if plan["trend"] else ", ".join(filter(None, [item["rank"] and f"지금 {item['rank']}위", item["reason"]]))
    signal = item["signal"]
    return ", ".join(filter(None, [signal and (f"{_by(signal['entry_date'], plan)} 편입" if signal["entry_date"] else "편입 예정"), place]))


def _returned(item: dict) -> tuple[str, str]:
    """What a share has made since it came in, and the ETF of its index meanwhile."""
    signal = item["signal"]
    return (pct_text(signal["return_pct"]), f"{FUND[signal['index']]} {pct_text(signal['index_pct'])}") if signal and signal["return_pct"] is not None else ("–", "")


def _count(item: dict, usdkrw: float) -> str:
    shares = int(UNIT * item["weight_pct"] / 100 / (item["price"] * (usdkrw if item["market"] == "US" else 1) * 1.003))
    return f"{shares:,}주" if shares else "1주 미만"


def _each(ideas: dict, now: dt.datetime) -> list[tuple[Followed, dict, list[str]]]:
    return [(f, plan := ideas["strategies"][f.key], _trades(plan, now)) for f in FOLLOWED]


def _early(plan: dict) -> bool:
    """Whether one of the purchases it tells of was made before anybody was told."""
    days = [*(i["signal"] and i["signal"]["day"] for i in plan["items"]), *(p["day"] for p in plan["leaving"]), plan["sold"]["day"]]
    return any(day and day < plan["record"]["since"] for day in days)


def _notes(each: list[tuple[Followed, dict, list[str]]], most: float = float("inf")) -> list[str]:
    """`most`: a longer list stands elsewhere."""
    shown, early = [plan for _, plan, trades in each if _listed(plan, trades) and len(plan["items"]) <= most], [plan["record"]["since"] for _, plan, _ in each if _early(plan)]
    return [line for line, wanted in (
        (COUNTED, shown), (BASIS, any(_earned(plan) for _, plan, _ in each)), (f"{max(early, default='').replace('-', '.')} {EARLY}", early),
        (RS, any(plan["trend"] and i["rs"] is not None for plan in shown for i in plan["items"]))) if wanted]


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
            for i in plan["items"]:
                made, beside = _returned(i)
                lines.append(f"{i['name']} {_count(i, ideas['usdkrw'])} ({i['weight_pct']:g}%, {_why(i, plan)})" + (f": {RETURN} {made} ({beside})" if beside else ""))
            lines.append(TRADED if trades else KEPT)
        earned = ", ".join(f"{label or beside} {figure}" + (f" ({beside})" if label and beside else "") for label, figure, beside in _earned(plan))
        lines += [*([_held(plan, trades)] if plan["trend"] else []), *_state(f, plan), *_news(plan), *([earned] if earned else []), *_gone(plan), *_waiting(plan), _next(f, plan)]
    return chunk([*lines, "", *_notes(each), SITE], f"{TITLE} (계속)\n")


def _coloured(made: str, beside: str) -> str:
    """Red for a gain, blue for a loss, over what it is compared with."""
    return f'<b class="{ {"+": "up", "-": "down"}.get(made[0], "") }">{made}</b>' + (f"<small>{html.escape(beside)}</small>" if beside else "")


def _facts(earned: list[tuple[str, str, str]]) -> str:
    return '<dl class="facts">' + "".join(f"<div><dt>{label}</dt><dd>{_coloured(figure, note)}</dd></div>" for label, figure, note in earned) + "</dl>" if earned else ""


def _list(name: str, plan: dict, usdkrw: float) -> str:
    """The shares of a long list with their counts, for the second picture. What comes in at the next open has no return yet."""
    from verdict.telegram.card import e, table
    body = f'<h1>{e(name)}</h1><p class="sub">매매 후 보유할 종목과 수량</p>'
    for part, items in _parts(plan):
        coming = [bool(i["signal"]) and not i["signal"]["entry_date"] for i in items]
        entered = any(_returned(i)[1] for i in items)
        rows = [[e(i["name"]), f"{i['weight_pct']:g}%", f"<b>{_count(i, usdkrw)}</b>", *(["편입 예정" if new else _coloured(_returned(i)[0], "")] if entered else [])] for i, new in zip(items, coming, strict=True)]
        half, heads = (len(rows) + 1) // 2, [("종목", False), ("비중", True), ("수량", True), *([(RETURN, True)] if entered else [])]
        body += f'<h3>{part}, {len(items)}종목{" 편입 예정" if all(coming) else ""}</h3><div class="pair">{"".join(table(heads, column) for column in (rows[:half], rows[half:]) if column)}</div>'
    return f'{body}<p class="muted">{TRADED}</p><footer>{COUNTED}</footer>'


def card(ideas: dict, now: dt.datetime) -> list:
    from verdict.telegram.card import Photo, e, render, table
    each, lists = _each(ideas, now), []
    body = f'<h1>{TITLE}</h1><p class="sub">{_seen(each)}</p>'
    for f, plan, trades in each:
        body += f'<section><h2>{e(STRATEGIES[f.key])}<span class="{"" if trades else "muted"}">{_word(trades)}</span></h2>'
        if trades:
            body += '<div class="todo">' + "".join(f"<p>{e(line)}</p>" for line in trades) + "</div>"
        if plan["trend"]:
            body += f"<p><b>{e(_held(plan, trades))}</b></p>"
        body += "".join(f"<p>{e(line)}</p>" for line in [*_state(f, plan), *_news(plan)]) + _facts(_earned(plan))
        if _listed(plan, trades) and len(plan["items"]) > LONG:
            lists.append((_list(STRATEGIES[f.key], plan, ideas["usdkrw"]), f"{STRATEGIES[f.key]}: 매매 후 보유할 종목과 수량"))
        elif _listed(plan, trades):
            entered = any(_returned(i)[1] for i in plan["items"])
            body += table([("종목", False), ("비중", True), ("수량", True), ("종가", True), *([(RETURN, True)] if entered else [])], [
                [f"{e(i['name'])}<small>{e(_why(i, plan))}</small>", f"{i['weight_pct']:g}%",
                 f"<b>{_count(i, ideas['usdkrw'])}</b>", price_text(i["price"], i["market"]), *([_coloured(*_returned(i))] if entered else [])] for i in plan["items"]])
            body += f'<p class="muted">{TRADED if trades else KEPT}</p>'
        body += "".join(f'<p class="muted">{e(line)}</p>' for line in [*_gone(plan), *_waiting(plan)]) + f"<p>{e(_next(f, plan))}</p></section>"
    notes = _notes(each, LONG)
    if notes:
        body += f"<footer>{'<br>'.join(e(line) for line in notes)}</footer>"
    caption = "\n".join([*(f"{STRATEGIES[f.key]}: {_word(trades)}" for f, _, trades in each), "내 금액에 맞춘 수량: /buy 3000만", SITE])
    return [Photo(png, words) for png, words in zip(render([body, *(drawn for drawn, _ in lists)]), [caption, *(words for _, words in lists)], strict=True)]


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
