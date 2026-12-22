"""Daily SOTA summary and canonical ledger link.

Default source is the current research winner, explicitly labelled as a backtest model, sent as one
picture with a two-line caption (telegram_card); the text below it is the fallback when no picture can be drawn.
--source paper retains the separate forward-paper account digest.

Dry-run sends nothing. Successful delivery is checkpointed per recipient/KST date. Missing secrets,
invalid data or API failures return nonzero. Network exceptions never print token-bearing URLs.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

import lake
from lake_prices import replace_atomic

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def messages(doc: dict, report_day: str) -> list[str]:
    if doc.get("schema_version") not in ("1.0", "2.0") or doc.get("mode") != "forward_paper":
        raise ValueError("expected forward paper portfolio")
    if abs(sum(p["weight_pct"] for p in doc["positions"]) + doc["cash_weight_pct"] - 100) > 0.01:
        raise ValueError("portfolio weights do not reconcile")
    start = dt.datetime.fromisoformat(doc["started_at"]).astimezone(ZoneInfo("Asia/Seoul")).date().isoformat()
    lines = [f"📊 전략 모의 포트폴리오 · {report_day}", f"전략: {doc['strategy']}",
             f"평가 기준일: {doc['as_of']} · 기록 시작(KST): {start}",
             f"평가액 {doc['nav_krw']:,.0f}원 / 원금 {doc['initial_capital_krw']:,.0f}원",
             f"기록 이후 {doc['return_pct']:+.2f}% / 전 평가 대비 {doc['daily_return_pct']:+.2f}%",
             f"누적 모의 거래비용 {doc['fees_krw']:,.0f}원", "", "보유 비중 · 평가손익 · 시세일"]
    for p in sorted(doc["positions"], key=lambda p: -p["weight_pct"]):
        ret = f"{p['return_pct']:+.2f}%" if p["return_pct"] is not None else "미집계"
        lines.append(f"· {p['name']} ({p['id']}) {p['weight_pct']:.2f}% / {ret} / {p['quote_date']}")
    lines += [f"· 현금 {doc['cash_weight_pct']:.2f}% ({doc['cash_krw']:,.0f}원)", "",
              "첫 기록 후 다음 시가 체결 대기 중입니다 (KR·US·FX 완료 일봉 평가)." if doc["status"].startswith("awaiting_") else "완료 일봉·환율 기준 모의 평가입니다.",
              "휴장일에는 최근 평가를 반복 표시합니다. 시세 기준일을 확인하세요.",
              doc["method"], "https://verdict-archive.vercel.app/portfolio/paper"]
    if doc["status"].startswith("awaiting_"):
        lines += ["", "다음 진입 후보 · 종목당 기본 비중 (슬롯·잔고 제한)"]
        lines.extend(f"· {p['name']} ({p['id']}) {p['weight_pct']:.2f}%" for p in doc["target_positions"])
    return chunk(lines, "📊 포트폴리오 (계속)\n")


def sota_messages(doc: dict, report_day: str) -> list[str]:
    from sota_portfolio import validate
    validate(doc)
    lag = (dt.date.fromisoformat(report_day) - dt.date.fromisoformat(doc["as_of"])).days
    if lag < 0:
        raise ValueError("SOTA evaluation date is in the future")
    lines = ["SOTA 운용 원장", doc["strategy"], f"평가 {doc['as_of']} 종가",
             f"평가액 {doc['nav_krw']:,.0f}원 / 수익률 {doc['return_pct']:+.2f}%", f"보유 {len(doc['positions'])}종목"]
    if lag > 3:
        lines.append(f"평가일이 {lag}일 이전입니다. 기준일을 확인하세요.")
    lines += ["", "https://verdict-archive.vercel.app/portfolio"]
    return ["\n".join(lines)]


def sota_card(doc: dict, report_day: str) -> list:
    """The model book as a picture: value, return and every holding by weight."""
    from strategy_catalog import STRATEGIES
    from telegram_card import Photo, e, pct, render, stats, table, tone, won
    validate_lag = sota_messages(doc, report_day)  # validates and keeps the stale-date warning in one place
    stale = "기준일을 확인하세요" in validate_lag[0]
    rows = [[f"{e(p['name'])}<small>{e(p['ticker']) + ' ' if p['ticker'] != p['name'] else ''}{e(p['entry_date'])} 진입</small>", f"{p['weight_pct']:.1f}%",
             f'<span class="{tone(p["return_pct"])}">{pct(p["return_pct"], 1)}</span>'] for p in sorted(doc["positions"], key=lambda p: -p["weight_pct"])]
    body = (f"<h1>SOTA 운용 원장</h1><p class=\"sub\">{e(STRATEGIES.get(doc['strategy'], (doc['strategy'],))[0])}  {e(doc['as_of'])} 종가</p>"
            + stats([("평가액", won(doc["nav_krw"]), ""), (f"{doc['simulation_start'][:4]}년부터", pct(doc["return_pct"]), tone(doc["return_pct"])),
                     ("보유", f"{len(doc['positions'])}종목", "")])
            + table([("종목", False), ("비중", True), ("수익률", True)], rows)
            + "<footer>소수 주식 백테스트 모델입니다. 실제 계좌가 아닙니다.</footer>")
    caption = f"SOTA 운용 원장 {doc['as_of']} 종가 {pct(doc['return_pct'])}" + ("\n평가일이 오래됐습니다. 기준일을 확인하세요." if stale else "")
    return [Photo(png, f"{caption}\nhttps://verdict-archive.vercel.app/strategy#portfolio") for png in render([body])]


UNIT = 10_000_000  # the picture counts shares per 1,000만원; the bot does any other amount
IDEA_TITLES = {"signal": "신호 종목", "reports": "학회가 꼽은 강한 종목", "us": "미국 강한 종목"}
IDEA_ROWS = 5


def ideas_card(ideas: dict) -> list:
    """What could be bought at the next open, as one picture: the signals, then the strongest of each list."""
    from telegram_card import Photo, e, render, table
    body = f"<h1>살 종목</h1><p class=\"sub\">{e(ideas['as_of'])} 종가, 방법마다 1,000만원을 쓸 때</p>"
    for group in ideas["lists"]:
        rows = []
        for i in group["items"][:IDEA_ROWS if group["key"] != "signal" else None]:
            us = i["market"] == "US"
            shares = int(UNIT * group["weight_pct"] / 100 / (i["price"] * (ideas["usdkrw"] if us else 1) * 1.003))
            money = (lambda v: f"${v:,.2f}") if us else (lambda v: f"{v:,.0f}원")
            rows.append([f"{e(i['name'])}{' <span class=muted>모델 보유</span>' if i['held'] else ''}<small>{f'RS {i['rs']}, ' if i['rs'] else ''}{e(i['reason'])}</small>",
                         f"<b>{shares:,}주</b>" if shares else "<span class=muted>1주보다 작음</span>", f"{money(i['price'])}<small class=down>손절 {money(i['stop'])}</small>"])
        body += f"<h2>{e(IDEA_TITLES[group['key']])}</h2>" + (table([("종목", False), ("몇 주", True), ("현재가", True)], rows) if rows else '<p class="muted">없습니다</p>')
    body += "<footer>정해 둔 규칙의 계산이며 수익을 보장하지 않습니다.</footer>"
    return [Photo(png, "봇에게 금액을 보내면 그 돈으로 몇 주인지 다시 계산합니다. 예: 3000만\nhttps://verdict-archive.vercel.app/ideas") for png in render([body])]


def chunk(lines: list[str], continuation: str) -> list[str]:
    """Keep paragraphs together in short mobile pages, measured in UTF-16 units."""
    remaining = "\n".join(lines).replace("—", " ").replace("·", " ")
    chunks = []
    while remaining:
        units = 0
        end = 0
        items = list(re.finditer(r"(?:^|\n\n)\d+\. ", remaining))
        item_limit = items[5].start() + 2 if len(items) > 5 else len(remaining)
        for char in remaining:
            size = 2 if ord(char) > 0xFFFF else 1
            if units + size > 1400 or end >= item_limit:
                break
            units += size
            end += 1
        if end < len(remaining):
            paragraph = remaining.rfind("\n\n", 0, end)
            line = remaining.rfind("\n", 0, end)
            end = paragraph + 2 if paragraph > 0 else line + 1 if line > 0 else end
        chunks.append(remaining[:end].strip())
        remaining = remaining[end:]
    if len(chunks) <= 1:
        return chunks
    return [f"{continuation if i else ''}{text}\n\n📄 {i + 1}/{len(chunks)}" for i, text in enumerate(chunks)]


def _receipts(receipt: Path) -> dict:
    return json.loads(receipt.read_text(encoding="utf-8")) if receipt.exists() else {"schema_version": "1.0", "delivered": []}


def _receipt_key(scope: str) -> str:
    return hashlib.sha256(f"{scope}:{os.environ.get('TELEGRAM_CHAT_ID', '').strip()}".encode()).hexdigest()


def delivered(scope: str, receipt: Path) -> bool:
    return _receipt_key(scope) in _receipts(receipt)["delivered"]


def deliver(chunks: list, *, scope: str, receipt: Path, force: bool = False) -> int:
    """Send once per recipient and `scope`; store a hashed receipt only after every chunk succeeded.
    A chunk is text or a telegram_card.Photo."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(); chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID required. See docs/PORTFOLIO.md."); return 1
    key = _receipt_key(scope)
    receipts = _receipts(receipt)
    if key in receipts["delivered"] and not force:
        print("Already delivered for this recipient and scope."); return 0
    for item in chunks:
        try:
            if isinstance(item, str):
                text = item.replace("—", " ").replace("·", " ")
                response = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat, "text": text, "disable_web_page_preview": True}, timeout=30)
            else:
                response = requests.post(f"https://api.telegram.org/bot{token}/sendPhoto", data={"chat_id": chat, "caption": item.caption.replace("—", " ").replace("·", " ")},
                                         files={"photo": ("card.png", item.png, "image/png")}, timeout=60)
            if response.status_code != 200 or response.json().get("ok") is not True:
                print(f"Telegram delivery failed (HTTP {response.status_code})."); return 1
        except (requests.RequestException, ValueError):
            print("Telegram delivery failed; check connection and bot settings."); return 1
    receipts["delivered"].append(key)
    replace_atomic(receipt, lambda fh: json.dump(receipts, fh))
    print(f"Delivered {len(chunks)} message(s) for {scope}."); return 0


def pictures(card, text) -> list:
    """The picture, or the text when it cannot be drawn (no browser or typeface): a message always goes out."""
    try:
        return card()
    except Exception as error:  # noqa: BLE001 - any drawing failure falls back to text
        print(f"::warning::picture not drawn ({type(error).__name__}: {error}); sending text")
        return text()


def preview(chunks: list) -> None:
    """Dry run: print text and captions, save pictures under artifacts/telegram/preview."""
    folder = lake.ROOT / "artifacts" / "telegram" / "preview"
    for i, item in enumerate(chunks):
        if isinstance(item, str):
            print(item, end="\n\n"); continue
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{dt.datetime.now():%H%M%S}-{i}.png"
        path.write_bytes(item.png)
        print(f"[{path}]\n{item.caption}", end="\n\n")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dry-run", action="store_true"); p.add_argument("--force", action="store_true")
    p.add_argument("--source", choices=("sota", "paper"), default="sota")
    p.add_argument("--receipt", type=Path, default=lake.ROOT / "artifacts" / "telegram" / "delivery.json")
    args = p.parse_args(argv)
    day = dt.datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat()
    if args.source == "sota":
        from sota_portfolio import validate
        doc = json.loads(lake.GOLD_SOTA_PORTFOLIO.read_text(encoding="utf-8"))
        model = json.loads(lake.GOLD_BACKTEST.read_text(encoding="utf-8"))
        validate(doc, model)
        chunks = pictures(lambda: sota_card(doc, day), lambda: sota_messages(doc, day))
        ideas = json.loads(lake.GOLD_IDEAS.read_text(encoding="utf-8")) if lake.GOLD_IDEAS.exists() else None
        if ideas and ideas["as_of"] == doc["as_of"]:  # yesterday's list beside today's book would mislead
            chunks += pictures(lambda: ideas_card(ideas), list)
    else:
        doc = json.loads(lake.GOLD_PAPER_PORTFOLIO.read_text(encoding="utf-8"))
        chunks = messages(doc, day)
    if args.dry_run:
        preview(chunks); return 0
    scope = f"sota:{day}" if args.source == "sota" else day
    return deliver(chunks, scope=scope, receipt=args.receipt, force=args.force)


if __name__ == "__main__":
    raise SystemExit(main())
