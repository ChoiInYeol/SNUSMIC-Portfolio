"""The evening message: what the strategy holds and what changes tonight, as one picture with a short caption.

Sent once per close, when the evening refresh has published. Text replaces a picture that cannot be drawn.

    uv run va orders --dry-run
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from verdict import lake
from verdict.portfolio.idea_record import LIST
from verdict.prices.calendars import market_open, next_trading_day
from verdict.site.catalog import STRATEGIES
from verdict.telegram.delivery import chunk, deliver, pictures, preview

KST = ZoneInfo("Asia/Seoul")
SITE = "https://verdict-archive.vercel.app"
NAME = STRATEGIES[LIST]
EVENING = 16  # from this hour in Seoul the Korean close is in and both opens are ahead
INDEX, PLACE = {"KOSPI": "코스피가", "SP500": "S&P 500이"}, {"KR": "국내", "US": "미국"}
QUIET = re.compile(r"^변경 없음|새로 판단했습니다\.$")  # a line of the decision that asks for no trade; as isQuiet in apps/web/lib/sizing.ts
UNIT, AMOUNT = 100_000_000, "1억원"  # what the shares are counted for; with a tenth of it up to half of them come to less than one. The bot does any other amount
WAITING = 5
COUNTED = "수량은 보유할 전체 수량입니다. 이미 가진 수량과 다른 만큼만 사고파세요. 손절가는 없습니다."
RS = "RS는 최근 1년 주가가 같은 시장의 다른 종목보다 얼마나 강했는지를 1~99로 나타내며, 99가 가장 강합니다."


def day_text(value: str) -> str:
    day = dt.date.fromisoformat(value)
    return f"{day.month}월 {day.day}일({'월화수목금토일'[day.weekday()]})"


def price_text(value: float, market: str) -> str:
    return f"${value:,.2f}" if market == "US" else f"{value:,.0f}원"


def _closes(ideas: dict) -> str:
    """12월 23일(수) 종가, or each market's own day when the list holds American shares."""
    us = [i["quote_date"] for i in ideas["items"] if i["market"] == "US"]
    return f"{day_text(ideas['as_of'])} 종가" if not us or max(us) == ideas["as_of"] else f"한국 {day_text(ideas['as_of'])}, 미국 {day_text(max(us))} 종가"


def _count(item: dict, ideas: dict) -> str:
    shares = int(UNIT * item["weight_pct"] / 100 / (item["price"] * (ideas["usdkrw"] if item["market"] == "US" else 1) * 1.003))
    return f"{shares:,}주" if shares else "1주 미만"


def _todo(ideas: dict) -> str:
    """What there is to do, in a line."""
    trades = any(not QUIET.search(line) for line in ideas["decision"])
    then = f"다음 판단일 {day_text(ideas['trend']['next'])}" if ideas["trend"]["next"] > ideas["as_of"] else "판단에 필요한 자료를 기다립니다."
    return f"매매 {'있음' if trades else '없음'}. {then}"


def _held(ideas: dict) -> str:
    """국내 종목 40%, 미국 종목 35%, 올웨더 25%. A fund has no RS."""
    parts = {f"{place} 종목": sum(i["weight_pct"] for i in ideas["items"] if i["market"] == market and i["rs"] is not None) for market, place in PLACE.items()}
    parts["올웨더"] = sum(i["weight_pct"] for i in ideas["items"] if i["rs"] is None)
    return ", ".join(f"{name} {round(4 * weight) / 4:g}%" for name, weight in parts.items() if weight)


def _state(ideas: dict) -> list[str]:
    """Each country's index beside the average that decides whether its shares may be held, and what comes of it."""
    out, average = [], ideas["trend"]["average"]
    for m in ideas["trend"]["markets"]:
        own, by = f"{PLACE[m['market']]} 종목", f"{INDEX[m['index']]} {average}일선보다 {abs(m['gap']):.1f}%"
        held = any(i["market"] == m["market"] and i["rs"] is not None for i in ideas["items"])
        out.append(f"{by} 높아 {own}을 {'보유합니다' if held else '살 수 있습니다'}." if m["up"] else
                   f"{by} 낮습니다. 판단일 종가에도 낮으면 {own}을 팝니다." if held else f"{by} 낮아 {own}은 사지 않습니다.")
    return out


def _next(ideas: dict) -> list[str]:
    """The strongest shares of each country that are not held, and when they are bought."""
    names = {m["market"]: ", ".join([i["name"] for i in ideas["waiting"] if i["market"] == m["market"]][:WAITING]) for m in ideas["trend"]["markets"]}
    return [f"{PLACE[m['market']]} 매수 대기 종목: {names[m['market']]}. "
            + ("판단일에 새로 살 종목이 필요하면" if m["up"] else f"판단일 종가에 {INDEX[m['index']]} {ideas['trend']['average']}일선보다 높으면") + " 순서대로 삽니다."
            for m in ideas["trend"]["markets"] if names[m["market"]]]


def _why(item: dict) -> str:
    return f"{item['reason']} ETF" if item["rs"] is None else f"RS {item['rs']}, {item['reason']}"


def _notes(ideas: dict) -> list[str]:
    return [COUNTED, *([RS] if any(i["rs"] is not None for i in ideas["items"]) else [])]


def text(ideas: dict) -> list[str]:
    """The message without a picture."""
    lines = [NAME, f"{_closes(ideas)}, {AMOUNT} 기준", "", _todo(ideas), *ideas["decision"], "", f"보유: {_held(ideas)}", *_state(ideas), "",
             *(f"{i['name']} {_count(i, ideas)} ({i['weight_pct']:g}%, {_why(i)})" for i in ideas["items"]),
             "", *_next(ideas), *_notes(ideas), f"{SITE}/strategy"]
    return chunk(lines, f"{NAME} (계속)\n")


def card(ideas: dict) -> list:
    from verdict.telegram.card import Photo, e, render, table
    body = f'<h1>{NAME}</h1><p class="sub">{_closes(ideas)}, {AMOUNT} 기준</p><p class="lead">{e(_todo(ideas))}</p>'
    body += "".join(f"<p>{e(line)}</p>" for line in ideas["decision"])
    body += f"<h2>보유: {e(_held(ideas))}</h2>" + "".join(f"<p>{e(line)}</p>" for line in _state(ideas))
    body += table([("종목", False), ("비중", True), ("수량", True), ("종가", True)], [
        [f"{e(i['name'])}<small>{e(_why(i))}</small>", f"{i['weight_pct']:g}%",
         f"<b>{_count(i, ideas)}</b>", price_text(i["price"], i["market"])] for i in ideas["items"]])
    body += "".join(f'<p class="muted">{e(line)}</p>' for line in _next(ideas))
    body += f"<footer>{'<br>'.join(e(line) for line in _notes(ideas))}</footer>"
    return [Photo(png, f"{_todo(ideas)}\n금액을 보내면 수량을 계산합니다. 예: 3000만\n{SITE}/strategy") for png in render([body])]


def tonight(now: dt.datetime) -> dict | None:
    """The list on the evening of its own close, never after the opens it is meant for. A decision may still go out until
    Seoul opens: the evening's run can fail, and the year ends with days off."""
    ideas = json.loads(lake.GOLD_IDEAS.read_text(encoding="utf-8"))
    day = dt.date.fromisoformat(ideas["as_of"])
    if ideas["decision"] and now < market_open(next_trading_day(day, "KR"), "KR"):
        return ideas
    return ideas if now.astimezone(KST).hour >= EVENING and day == now.astimezone(KST).date() else None


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="va orders", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true", help="send again even if this close was delivered")
    p.add_argument("--now", help="ISO time, of Seoul unless it names a zone; dry-run only")
    p.add_argument("--receipt", type=Path, default=lake.ROOT / "artifacts" / "telegram" / "orders.json")
    args = p.parse_args(argv)
    if args.now and not args.dry_run:
        p.error("--now is only allowed with --dry-run")
    now = dt.datetime.fromisoformat(args.now) if args.now else dt.datetime.now(KST)
    ideas = tonight(now if now.tzinfo else now.replace(tzinfo=KST))
    if not ideas:
        print("no list of this evening's close; nothing to send")
        return 0
    if args.dry_run:
        preview(pictures(lambda: card(ideas), lambda: text(ideas)))
        return 0
    if not (os.environ.get("TELEGRAM_BOT_TOKEN", "").strip() and os.environ.get("TELEGRAM_CHAT_ID", "").strip()):
        print("::warning::TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set: nothing sent")
        return 0
    return deliver(pictures(lambda: card(ideas), lambda: text(ideas)), scope=f"ideas:{ideas['as_of']}", receipt=args.receipt, force=args.force)


if __name__ == "__main__":
    raise SystemExit(main())
