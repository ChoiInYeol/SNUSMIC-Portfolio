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


def test_candidates_go_out_only_on_the_evening_of_their_close(tmp_path, monkeypatch):
    path = tmp_path / "ideas.json"
    path.write_text(json.dumps({"as_of": "2026-12-21"}), encoding="utf-8")
    monkeypatch.setattr(lake, "GOLD_IDEAS", path)

    def sent(day, hour):
        return orders.todays_ideas(dt.datetime(2026, 12, day, hour, tzinfo=orders.KST)) is not None
    assert sent(21, 19) and not sent(21, 5) and not sent(22, 5) and not sent(22, 19)
    path.write_text(json.dumps({"as_of": "2026-12-30", "lists": [{"key": "steady", "decision": ["변경 없음."]}]}), encoding="utf-8")
    assert sent(31, 9)  # the month's decision still goes out before Seoul opens on the 4th
    assert orders.todays_ideas(dt.datetime(2027, 1, 4, 11, tzinfo=orders.KST)) is None


def test_indexes_that_hold_the_same_funds_share_one_table(monkeypatch):
    drawn = []
    monkeypatch.setattr(card, "render", lambda cards: drawn.extend(cards) or [b"png"])
    fund = {"market": "US", "ticker": "SPY", "name": "SPY", "price": 700.0, "quote_date": "2026-12-21", "stop": None, "reason": "미국 주식, 비중 30%", "weight_pct": 30, "rs": None, "held": False}
    down = {"up": False, "decided": "2026-11-30", "next": "2026-12-30", "gap": -20, "as_of": "2026-12-22", "average": 200}
    share = {**fund, "market": "KR", "ticker": "000001", "name": "가나", "price": 1000.0, "reason": "STAR 매수 리포트", "rs": 91}
    doc = {"as_of": "2026-12-22", "usdkrw": 1400, "lists": [
        {"key": "steady", "trend": {**down, "average": 100}, "items": [fund], "waiting": [share]},
        {"key": "KOSPI200", "trend": down, "items": [fund], "waiting": []}, {"key": "KOSDAQ150", "trend": down, "items": [fund], "waiting": []}]}
    orders.ideas_card(doc)
    assert drawn[0].count("SPY") == 1 and "리포트 종목, 코스피 200, 코스닥 150 하락장" in drawn[0] and "이동평균선 아래라 올웨더" in drawn[0] and "손절가 " not in drawn[0].split("<footer>")[0]
    assert "상승장이 되면 살 리포트 종목" in drawn[0] and "가나" in drawn[0]
    assert "변경 없음. 다음 판단" in drawn[0] and "미국 12월 21일(월) 종가" in drawn[0] and "SPY" in orders.ideas_text(doc)[0]
    doc["lists"][0]["decision"] = ["팔 종목: 가나"]
    orders.ideas_card(doc)
    assert "팔 종목: 가나" in drawn.pop() and "팔 종목: 가나" in orders.ideas_text(doc)[0]
    doc["lists"][2] = {"key": "KOSDAQ150", "trend": {**down, "up": True, "next": "2026-11-30"}, "items": [fund], "waiting": []}
    orders.ideas_card(doc)
    assert "코스닥 150 추세장" in drawn[1] and "자료 갱신 대기" in drawn[1]


def test_only_tonights_book_says_there_is_no_money_left(tmp_path, monkeypatch):
    monkeypatch.setattr(orders.lake, "GOLD_SOTA_PORTFOLIO", tmp_path / "sota.json")
    ideas = {"as_of": "2026-12-24", "lists": [{"trend": None, "items": [{"ticker": "AAA", "name": "가나"}]}]}
    book = {"as_of": "2026-12-24", "nav_krw": 1e8, "parked_krw": 0, "cash_krw": 0, "positions": [], "buy_candidates": [{"ticker": "AAA", "market": "KR"}]}
    (tmp_path / "sota.json").write_text(json.dumps(book), encoding="utf-8")
    assert "가나" in orders._signal_note(ideas)
    (tmp_path / "sota.json").write_text(json.dumps({**book, "as_of": "2026-12-23"}), encoding="utf-8")
    assert orders._signal_note(ideas) == ""  # a book that failed to rebuild knows neither the signal nor the money
