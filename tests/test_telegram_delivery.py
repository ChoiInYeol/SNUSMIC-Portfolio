"""A message is recorded as sent only once it was, and nothing secret is printed or stored."""
import datetime as dt
import json

import requests

import send_telegram_orders as orders
import telegram_delivery as sender


def test_a_receipt_stops_repeats_and_a_failure_leaves_none(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "secret-test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test-chat")
    receipt = tmp_path / "delivery.json"

    def fail(*a, **kw):
        raise requests.ConnectionError("token-bearing-url-secret-test-token")
    monkeypatch.setattr(sender.requests, "post", fail)
    assert sender.deliver(["text"], scope="day", receipt=receipt) == 1
    assert not receipt.exists() and "secret-test-token" not in capsys.readouterr().out

    class Response:
        status_code = 200

        def json(self):
            return {"ok": True}
    calls = []
    monkeypatch.setattr(sender.requests, "post", lambda *a, **kw: calls.append(kw) or Response())
    assert sender.deliver(["one", "two"], scope="day", receipt=receipt) == 0 and len(calls) == 2
    assert sender.deliver(["one", "two"], scope="day", receipt=receipt) == 0 and len(calls) == 2
    assert sender.deliver(["one"], scope="next day", receipt=receipt) == 0 and len(calls) == 3
    assert "test-chat" not in receipt.read_text()


def test_one_message_covers_several_plans_and_only_a_new_one_sends_again(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "c")

    class Response:
        status_code = 200

        def json(self):
            return {"ok": True}
    calls = []
    monkeypatch.setattr(sender.requests, "post", lambda *a, **kw: calls.append(kw) or Response())
    receipt = tmp_path / "delivery.json"
    assert sender.deliver(["both"], scope=["orders:kr1", "orders:us1"], receipt=receipt) == 0
    assert sender.delivered("orders:kr1", receipt) and sender.delivered("orders:us1", receipt)
    assert sender.deliver(["both"], scope=["orders:us1"], receipt=receipt) == 0 and len(calls) == 1
    assert sender.deliver(["revised"], scope=["orders:kr2", "orders:us1"], receipt=receipt) == 0 and len(calls) == 2


def test_candidates_go_out_only_on_the_evening_of_their_close(tmp_path, monkeypatch):
    path = tmp_path / "ideas.json"
    path.write_text(json.dumps({"as_of": "2026-12-21"}), encoding="utf-8")
    monkeypatch.setattr(orders.lake, "GOLD_IDEAS", path)

    def sent(day, hour):
        return orders.todays_ideas(dt.datetime(2026, 12, day, hour, tzinfo=orders.KST)) is not None
    assert sent(21, 19) and not sent(21, 5) and not sent(22, 5) and not sent(22, 19)


def test_indexes_that_hold_the_same_funds_share_one_table(monkeypatch):
    import telegram_card
    drawn = []
    monkeypatch.setattr(telegram_card, "render", lambda cards: drawn.extend(cards) or [b"png"])
    fund = {"market": "US", "ticker": "SPY", "name": "SPY", "price": 700.0, "stop": None, "reason": "미국 주식, 비중 30%", "weight_pct": 30, "rs": None, "held": False}
    down = {"up": False, "decided": "2026-11-30", "next": "2026-12-30", "gap": -20, "as_of": "2026-12-22"}
    doc = {"as_of": "2026-12-22", "usdkrw": 1400, "lists": [{"key": "KOSPI200", "trend": down, "items": [fund]}, {"key": "KOSDAQ150", "trend": down, "items": [fund]}]}
    orders.ideas_card(doc)
    assert drawn[0].count("SPY") == 1 and "코스피 200, 코스닥 150 하락장" in drawn[0] and "손절가 " not in drawn[0].split("<footer>")[0]
    doc["lists"][1] = {"key": "KOSDAQ150", "trend": {**down, "up": True, "next": "2026-11-30"}, "items": [fund]}
    orders.ideas_card(doc)
    assert "코스닥 150 추세장" in drawn[1] and "자료 갱신 대기" in drawn[1]
