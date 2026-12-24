"""A message is recorded as sent only once it was, and nothing secret is printed or stored."""

import datetime as dt
import json

import requests

from verdict import lake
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


def test_the_picture_says_what_to_hold_and_what_changes(monkeypatch):
    drawn = []
    monkeypatch.setattr(card, "render", lambda cards: drawn.extend(cards) or [b"png"])
    fund = {"market": "US", "ticker": "SPYM", "name": "SPYM", "price": 100.0, "quote_date": "2026-12-21", "reason": "미국 주식", "weight_pct": 30, "rs": None}
    share = {**fund, "market": "KR", "ticker": "000001", "name": "가나", "price": 1000.0, "reason": "STAR 매수 리포트", "rs": 91}
    part = {"up": False, "next": "2026-12-30"}
    doc = {"as_of": "2026-12-22", "usdkrw": 1400, "decision": [], "items": [fund], "waiting": [share],
           "trend": {"up": False, "next": "2026-12-30", "gap": -12.9, "as_of": "2026-12-22", "average": 100, "parts": [part] * 4}}
    orders.card(doc)
    assert "오늘 할 일 없음. 다음 판단 12월 30일(수)" in drawn[0] and "올웨더 보유. 코스피는 100일선보다 12.9% 낮음" in drawn[0] and "미국 12월 21일(월) 종가" in drawn[0]
    assert "<b>21주</b>" in drawn[0] and "상승장이 되면 살 종목" in drawn[0] and "가나" in drawn[0]  # 300만원 at $100 and 1,400 won, costs included
    assert "SPYM 21주" in orders.text(doc)[0]
    orders.card({**doc, "decision": ["팔 종목: 가나"], "waiting": [], "trend": {**doc["trend"], "parts": [part, part, part, {**part, "up": True}]}})
    assert "매매할 것이 있습니다." in drawn[1] and "팔 종목: 가나" in drawn[1] and "자금의 4분의 1은 RS 상위 종목" in drawn[1] and "상승장이 되면" not in drawn[1]
    orders.card({**doc, "trend": {**doc["trend"], "next": "2026-12-21"}})
    assert "자료 갱신을 기다립니다" in drawn[2]
