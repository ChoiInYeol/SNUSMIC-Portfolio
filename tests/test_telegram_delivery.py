"""A message is recorded as sent only once it was, and nothing secret is printed or stored."""

import datetime as dt
import json

import requests

from verdict import lake
from verdict.portfolio import ideas
from verdict.telegram import card, delivery, orders


def test_a_receipt_stops_repeats_and_a_failure_leaves_none(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "secret-test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test-chat")
    receipt = tmp_path / "delivery.json"

    def fail(*a, **kw):
        raise requests.ConnectionError("token-bearing-url-secret-test-token")
    monkeypatch.setattr(requests, "post", fail)
    assert delivery.deliver(["text"], scope="day", receipt=receipt) == 1
    assert not receipt.exists() and "secret-test-token" not in capsys.readouterr().out

    class Response:
        status_code = 200

        def json(self):
            return {"ok": True}
    calls = []
    monkeypatch.setattr(requests, "post", lambda *a, **kw: calls.append(kw) or Response())
    assert delivery.deliver(["one", "two"], scope="day", receipt=receipt) == 0 and len(calls) == 2
    assert delivery.deliver(["one", "two"], scope="day", receipt=receipt) == 0 and len(calls) == 2
    assert delivery.deliver(["one"], scope="next day", receipt=receipt) == 0 and len(calls) == 3
    assert "test-chat" not in receipt.read_text()


def test_one_message_covers_several_plans_and_only_a_new_one_sends_again(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "c")

    class Response:
        status_code = 200

        def json(self):
            return {"ok": True}
    calls = []
    monkeypatch.setattr(requests, "post", lambda *a, **kw: calls.append(kw) or Response())
    receipt = tmp_path / "delivery.json"
    assert delivery.deliver(["both"], scope=["orders:kr1", "orders:us1"], receipt=receipt) == 0
    assert delivery.delivered("orders:kr1", receipt) and delivery.delivered("orders:us1", receipt)
    assert delivery.deliver(["both"], scope=["orders:us1"], receipt=receipt) == 0 and len(calls) == 1
    assert delivery.deliver(["revised"], scope=["orders:kr2", "orders:us1"], receipt=receipt) == 0 and len(calls) == 2


def test_the_picture_goes_out_only_on_the_evening_of_its_close(tmp_path, monkeypatch):
    path = tmp_path / "ideas.json"
    path.write_text(json.dumps({"as_of": "2026-12-21", "decision": []}), encoding="utf-8")
    monkeypatch.setattr(lake, "GOLD_IDEAS", path)

    def sent(day, hour):
        return orders.tonight(dt.datetime(2026, 12, day, hour, tzinfo=orders.KST)) is not None
    assert sent(21, 19) and not sent(21, 5) and not sent(22, 5) and not sent(22, 19)
    path.write_text(json.dumps({"as_of": "2026-12-30", "decision": ["변경 없음."]}), encoding="utf-8")
    assert sent(31, 9)  # the month's decision still goes out before Seoul opens on the 4th
    assert orders.tonight(dt.datetime(2027, 1, 4, 11, tzinfo=orders.KST)) is None
    drawn = []
    monkeypatch.setattr(orders, "pictures", lambda *ways: "picture")
    monkeypatch.setattr(orders, "preview", drawn.append)
    assert orders.main(["--dry-run", "--now", "2026-12-30T19:10"]) == 0 and drawn == ["picture"]  # Seoul's time


def test_the_picture_says_what_to_hold_and_what_changes(monkeypatch):
    drawn = []
    monkeypatch.setattr(card, "render", lambda cards: drawn.extend(cards) or [b"png"])
    fund = {"market": "US", "ticker": "SPYM", "name": "SPYM", "price": 100.0, "quote_date": "2026-12-21", "reason": "미국 주식", "weight_pct": 30, "rs": None}
    share = {**fund, "market": "KR", "ticker": "000001", "name": "가나", "price": 1000.0, "reason": "코스피 200", "weight_pct": 5, "rs": 91}
    kospi, sp500 = {"market": "KR", "index": "KOSPI", "up": False, "gap": -12.9}, {"market": "US", "index": "SP500", "up": True, "gap": 1.2}
    doc = {"as_of": "2026-12-22", "usdkrw": 1400, "decision": [], "items": [fund, {**fund, "name": "TLT", "weight_pct": 70}], "waiting": [share, {**share, "market": "US", "name": "라"}],
           "trend": {"average": 100, "next": "2026-12-30", "markets": [kospi, sp500], "parts": [{"next": "2026-12-30", "stocks_pct": 0}] * 4}}

    def picture(**changes):
        orders.card({**doc, **changes})
        return drawn[-1].replace("&amp;", "&")
    quiet = picture()
    assert "매매 없음. 다음 판단일 12월 30일(수)" in quiet and "보유: 올웨더 100%" in quiet and "한국 12월 22일(화), 미국 12월 21일(월) 종가" in quiet
    assert "코스피가 100일선보다 12.9% 낮아 국내 종목은 사지 않습니다." in quiet and "S&P 500이 100일선보다 1.2% 높아 미국 종목을 살 수 있습니다." in quiet
    assert "국내 매수 대기 종목: 가나. 판단일 종가에 코스피가 100일선보다 높으면 순서대로 삽니다." in quiet and "미국 매수 대기 종목: 라. 판단일에 새로 살 종목이 필요하면 순서대로 삽니다." in quiet
    assert "<b>213주</b>" in quiet and "미국 주식 ETF" in quiet and orders.RS not in quiet  # 3,000만원 at $100 and 1,400 won, costs included
    assert "SPYM 213주 (30%, 미국 주식 ETF)" in orders.text(doc)[0]

    held = picture(items=[share, {**share, "market": "US", "name": "라", "price": 4000.0}, {**fund, "weight_pct": 90}], waiting=[], decision=["자금의 25%를 새로 판단했습니다.", "새로 살 종목: 가나"])
    assert "매매 있음." in held and "새로 살 종목: 가나" in held and "보유: 국내 종목 5%, 미국 종목 5%, 올웨더 90%" in held and "매수 대기" not in held
    assert "코스피가 100일선보다 12.9% 낮습니다. 판단일 종가에도 낮으면 국내 종목을 팝니다." in held and "높아 미국 종목을 보유합니다." in held
    assert "RS 91, 코스피 200" in held and orders.RS in held and "1주 미만" in held  # a share at $4,000 costs more than 5% of 1억원
    assert "매매 없음." in picture(decision=["자금의 25%를 새로 판단했습니다.", "변경 없음. 올웨더를 계속 보유합니다."])
    assert "매매 없음. 판단에 필요한 자료를 기다립니다." in picture(decision=[ideas.WAITS], trend={**doc["trend"], "next": "2026-12-22"})


def test_the_site_and_the_message_agree_on_what_asks_for_a_trade():
    assert f"/{orders.QUIET.pattern}/" in (lake.ROOT / "apps" / "web" / "lib" / "sizing.ts").read_text(encoding="utf-8")
