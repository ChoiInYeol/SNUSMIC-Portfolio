"""The evening message: what the strategy holds and what changes tonight, as one picture with a short caption.

Sent once per close, when the evening refresh has published. Text replaces a picture that cannot be drawn.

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
from verdict.prices.calendars import market_open, next_trading_day
from verdict.telegram.delivery import chunk, deliver, pictures, preview

KST = ZoneInfo("Asia/Seoul")
SITE = "https://verdict-archive.vercel.app"
NAME = "리포트 듀얼 모멘텀"
EVENING = 16  # from this hour in Seoul the Korean close is in and both opens are ahead
UNIT = 10_000_000  # the shares are counted per 1,000만원; the bot does any other amount
WAITING = 5


def day_text(value: str) -> str:
    day = dt.date.fromisoformat(value)
    return f"{day.month}월 {day.day}일({'월화수목금토일'[day.weekday()]})"


def price_text(value: float, market: str) -> str:
    return f"${value:,.2f}" if market == "US" else f"{value:,.0f}원"


def _closes(ideas: dict) -> str:
    """12월 23일(수) 종가, or each market's own day when the list holds American shares."""
    us = [i["quote_date"] for i in ideas["items"] if i["market"] == "US"]
    return f"{day_text(ideas['as_of'])} 종가" if not us or max(us) == ideas["as_of"] else f"한국 {day_text(ideas['as_of'])}, 미국 {day_text(max(us))} 종가"


def _count(item: dict, ideas: dict) -> int:
    return int(UNIT * item["weight_pct"] / 100 / (item["price"] * (ideas["usdkrw"] if item["market"] == "US" else 1) * 1.003))


def _todo(ideas: dict) -> str:
    """What there is to do, in a line."""
    trend = ideas["trend"]
    if trend["next"] < ideas["as_of"]:
        return "판단일이 지나 자료 갱신을 기다립니다."
    return f"{'매매할 것이 있습니다.' if ideas['decision'] else '오늘 할 일 없음.'} 다음 판단 {day_text(trend['next'])}"


def _state(trend: dict) -> str:
    up = sum(p["up"] for p in trend["parts"])
    held = "올웨더" if not up else "RS 상위 종목" if up == len(trend["parts"]) else f"자금의 {len(trend['parts'])}분의 {up}은 RS 상위 종목, 나머지는 올웨더"
    return f"{held} 보유. 코스피는 {trend['average']}일선보다 {abs(trend['gap']):.1f}% {'높음' if trend['gap'] > 0 else '낮음'}"


def text(ideas: dict) -> list[str]:
    """The message without a picture."""
    lines = [NAME, f"{_closes(ideas)}, 1,000만원 기준", "", _todo(ideas), *ideas["decision"], "", _state(ideas["trend"]),
             *(f"{i['name']} {_count(i, ideas):,}주" for i in ideas["items"]), "", f"{SITE}/strategy"]
    return chunk(lines, f"{NAME} (계속)\n")


def card(ideas: dict) -> list:
    from verdict.telegram.card import Photo, e, render, table
    body = f'<h1>{NAME}</h1><p class="sub">{_closes(ideas)}, 1,000만원 기준</p><p class="lead">{e(_todo(ideas))}</p>'
    body += "".join(f"<p>{e(line)}</p>" for line in ideas["decision"])
    body += f'<h2>보유 비중</h2><p class="muted">{e(_state(ideas["trend"]))}</p>'
    body += table([("종목", False), ("비중", True), ("수량", True), ("종가", True)], [
        [f"{e(i['name'])}<small>{f'RS {i['rs']}, ' if i['rs'] else ''}{e(i['reason'])}</small>", f"{i['weight_pct']:g}%",
         f"<b>{shares:,}주</b>" if (shares := _count(i, ideas)) else "<span class=muted>1주 미만</span>", price_text(i["price"], i["market"])] for i in ideas["items"]])
    if ideas["waiting"]:
        body += f'<h2>상승장이 되면 살 종목</h2><p class="muted">{day_text(ideas["trend"]["next"])} 종가에 코스피가 {ideas["trend"]["average"]}일선 위면 매수</p>'
        body += table([("종목", False), ("RS", True), ("종가", True)], [
            [f"{e(i['name'])}<small>{e(i['reason'])}</small>", f"<b>{i['rs'] or '-'}</b>", price_text(i["price"], i["market"])] for i in ideas["waiting"][:WAITING]])
    body += "<footer>수량은 전체 목표입니다. 보유 수량과 다른 만큼만 주문하세요.</footer>"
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
    p.add_argument("--now", help="ISO instant, dry-run only")
    p.add_argument("--receipt", type=Path, default=lake.ROOT / "artifacts" / "telegram" / "orders.json")
    args = p.parse_args(argv)
    if args.now and not args.dry_run:
        p.error("--now is only allowed with --dry-run")
    ideas = tonight(dt.datetime.fromisoformat(args.now) if args.now else dt.datetime.now(dt.timezone.utc))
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
