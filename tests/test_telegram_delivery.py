"""A message is recorded as sent only once it was, and nothing secret is printed or stored."""

import datetime as dt
import json

import pytest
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
    for known in ("orders:kr1", "orders:us1"):
        assert delivery.deliver(["both"], scope=[known], receipt=receipt) == 0 and len(calls) == 1
    assert delivery.deliver(["revised"], scope=["orders:kr2", "orders:us1"], receipt=receipt) == 0 and len(calls) == 2


def evening(**strategies):
    """What the evening left behind: dual momentum on Seoul's close, the three strongest on New York's."""
    top3 = {"as_of": "2026-12-23", "next": "2026-12-24", "told": "2026-12-21", "trades": [], "news": None, "trend": None, "items": [], "waiting": []}
    dual = {"as_of": "2026-12-24", "next": "2026-12-30", "told": "2026-12-21", "trades": [], "news": None, "items": [], "waiting": [],
            "trend": {"average": 100, "parts": [{"next": "2026-12-30", "stocks_pct": 0}] * 4, "markets": [
                {"market": "KR", "index": "KOSPI", "up": False, "gap": -12.9, "as_of": "2026-12-24"}, {"market": "US", "index": "SP500", "up": True, "gap": 1.2, "as_of": "2026-12-23"}]}}
    both = {"top3": top3 | strategies.get("top3", {}), "dual": dual | strategies.get("dual", {})}
    return {"as_of": both["dual"]["as_of"], "usdkrw": 1400, "strategies": both}


def trade(market, day, *lines):
    return {"market": market, "day": day, "lines": list(lines), "sell": [], "buy": []}


def seoul(when):
    return dt.datetime.fromisoformat(when).replace(tzinfo=orders.KST)


def test_the_message_goes_out_on_the_evening_of_a_close_or_a_decision_and_while_there_is_something_to_trade(tmp_path, monkeypatch):
    path = tmp_path / "ideas.json"
    monkeypatch.setattr(lake, "GOLD_IDEAS", path)

    def sent(day, hour):
        return orders.tonight(seoul(f"{day}T{hour:02}:00")) is not None
    path.write_text(json.dumps(evening()), encoding="utf-8")
    assert sent("2026-12-24", 19) and not sent("2026-12-24", 5) and not sent("2026-12-25", 5) and not sent("2026-12-25", 19)
    # What dual momentum has to trade may still go out on Seoul's first session of the new year.
    path.write_text(json.dumps(evening(dual={"as_of": "2026-12-30", "trades": [trade("KR", "2027-01-04", "새로 살 종목: 가")]})), encoding="utf-8")
    assert sent("2026-12-31", 9) and sent("2027-01-04", 15) and not sent("2027-01-04", 16)
    # The three strongest are decided on New York's close of the 31st, which is told on New Year's Day, when Seoul is closed: with a trade or without.
    path.write_text(json.dumps(evening(top3={"as_of": "2026-12-31", "told": "2027-01-01"}, dual={"as_of": "2026-12-30"})), encoding="utf-8")
    assert sent("2027-01-01", 19) and not sent("2027-01-01", 9) and not sent("2027-01-04", 19)
    path.write_text(json.dumps(evening(top3={"as_of": "2026-12-31", "told": "2027-01-01", "trades": [trade("US", "2027-01-04", "새로 살 종목: 마")]}, dual={"as_of": "2026-12-30"})), encoding="utf-8")
    assert sent("2027-01-01", 19) and sent("2027-01-05", 5) and not sent("2027-01-05", 6)  # New York closes at six in the morning
    drawn = []
    monkeypatch.setattr(orders, "pictures", lambda *ways: "picture")
    monkeypatch.setattr(orders, "preview", drawn.append)
    assert orders.main(["--dry-run", "--now", "2027-01-01T19:10"]) == 0 and drawn == ["picture"]  # Seoul's time


def test_a_message_is_sent_again_only_when_a_close_or_a_decision_is_new(tmp_path, monkeypatch):
    path, scopes = tmp_path / "ideas.json", []
    path.write_text(json.dumps(evening()), encoding="utf-8")
    monkeypatch.setattr(lake, "GOLD_IDEAS", path)
    monkeypatch.setattr(orders, "tonight", lambda now: json.loads(path.read_text(encoding="utf-8")))
    monkeypatch.setattr(orders, "pictures", lambda *ways: ["picture"])
    monkeypatch.setattr(orders, "deliver", lambda chunks, *, scope, receipt, force: scopes.append(scope) or 0)
    for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.setenv(name, "x")
    assert orders.main([]) == 0
    path.write_text(json.dumps(evening(dual={"next": "2027-01-08"})), encoding="utf-8")  # the first run of the evening could not decide, the second did
    assert orders.main([]) == 0
    assert scopes == [["ideas:top3:2026-12-23:2026-12-24", "ideas:dual:2026-12-24:2026-12-30"], ["ideas:top3:2026-12-23:2026-12-24", "ideas:dual:2026-12-24:2027-01-08"]]


def test_the_picture_tells_both_strategies_what_to_trade_and_when(monkeypatch):
    drawn = []
    monkeypatch.setattr(card, "render", lambda cards: drawn.extend(cards) or [b"png"])
    fund = {"market": "US", "ticker": "SPYM", "name": "SPYM", "price": 100.0, "reason": "미국 주식", "weight_pct": 30, "rs": None, "rank": None}
    korean = {**fund, "market": "KR", "ticker": "000001", "name": "가나", "price": 1000.0, "reason": "코스피 200", "weight_pct": 5, "rs": 91, "rank": 1}
    american = {**korean, "market": "US", "name": "라", "price": 100.0, "reason": "S&P 500"}
    calm = {"items": [fund, {**fund, "name": "TLT", "weight_pct": 70}], "waiting": [korean, american]}
    three = {"items": [{**american, "name": name, "weight_pct": 33.33, "rank": rank} for name, rank in (("마", 1), ("바", 2), ("사", 8))], "waiting": [{**american, "name": "아", "rank": 3}]}

    def picture(top3=three, dual=calm, now="2026-12-24T19:00"):
        photo = orders.card(evening(top3=top3, dual=dual), seoul(now))[0]
        text = drawn[-1].replace("&amp;", "&").replace("&#x27;", "'")
        return photo.caption, *(text[text.index(name):] for name in ("미국 상승률 상위 3종목", "듀얼 모멘텀"))

    caption, first, second = picture()
    first = first[:first.index("듀얼 모멘텀")]
    assert caption.startswith("미국 상승률 상위 3종목: 매매 없음\n듀얼 모멘텀: 매매 없음\n") and "/buy 3000만" in caption  # in a group the bot reads commands alone
    # Three shares are always named with their counts. One that has slipped is told before the day that sells it.
    assert "<b>237주</b>" in first and "지금 1위, S&P 500" in first and "지금 6위 밖에 있는 종목: 사(8위). 판단일에도 그러면 팝니다." in first and "다음 순위: 3위 아" in first
    assert "다음 판단일 12월 24일(목), 결과는 12월 25일(금) 저녁" in first
    assert orders.KEPT in first and orders.TRADED not in first and orders.KEPT not in second  # nobody makes three shares equal again on an evening without a trade
    # Funds alone are named in a word until there is something to trade.
    assert "<b>보유: 올웨더 100%" in second and "SPYM" not in second and "다음 판단일 12월 30일(수), 결과는 그날 저녁" in second
    assert "코스피가 100일선보다 12.9% 낮아 국내 종목은 사지 않습니다." in second and "S&P 500이 100일선보다 1.2% 높아 미국 종목을 살 수 있습니다." in second
    assert "국내 매수 대기 종목: 가나. 판단일 종가에 코스피가 100일선보다 높으면 순서대로 삽니다." in second and "미국 매수 대기 종목: 라. 판단일에 새로 살 종목이 필요하면 순서대로 삽니다." in second
    assert "국내 12월 24일(목), 미국 12월 23일(수) 종가" in drawn[-1] and orders.RS not in second

    new, news = "새로 살 종목: 마, 바, 사", "새로 알리기 시작한 전략입니다."
    traded = (three | {"as_of": "2026-12-24", "next": "2026-12-31", "news": news, "trades": [trade("US", "2026-12-28", new)]}, {
        "items": [korean, {**american, "price": 4000.0}, {**fund, "weight_pct": 90}], "waiting": [korean], "trades": [
            trade("US", "2026-12-24", "올웨더를 100%에서 90%로 줄입니다.", "새로 살 종목: 라"), trade("KR", "2026-12-28", "새로 살 종목: 가나")]})
    caption, first, second = picture(*traded)
    assert caption.startswith("미국 상승률 상위 3종목: 매매 있음\n듀얼 모멘텀: 매매 있음\n")
    assert f"<p>미국 12월 28일(월) 23:30에 시가로 사고팝니다.</p><p>{new}</p>" in first and news in first and "결과는 1월 1일(금) 저녁" in first
    # Each market with its own hour, and what is sold and bought there.
    assert "<p>미국 12월 24일(목) 23:30에 시가로 사고팝니다.</p><p>올웨더를 100%에서 90%로 줄입니다.</p><p>새로 살 종목: 라</p><p>국내 12월 28일(월) 09:00에 시가로 사고팝니다.</p><p>새로 살 종목: 가나</p>" in second
    assert "매매 뒤 보유: 국내 종목 5%, 미국 종목 5%, 올웨더 90%" in second and "RS 91, 코스피 200" in second and orders.RS in second and orders.TRADED in second and orders.KEPT not in second
    assert "코스피가 100일선보다 12.9% 낮습니다. 판단일 종가에도 낮으면 국내 종목을 팝니다." in second and "높아 미국 종목을 보유합니다." in second
    assert "1주 미만" in second and "미국 주식 ETF" in second  # a share at $4,000 costs more than 5% of 1억원

    # Sent late, it says so; once the session is over there is nothing left to trade in that market.
    assert "미국 시장이 12월 24일(목) 23:30에 이미 열렸습니다." in picture(*traded, now="2026-12-25T01:00")[2]
    assert "올웨더를" not in picture(*traded, now="2026-12-25T03:00")[2] and picture(*traded, now="2026-12-29T06:00")[0].startswith("미국 상승률 상위 3종목: 매매 없음\n듀얼 모멘텀: 매매 없음")
    # Without prices nobody knows the ranks: that is said, and not that every share is to be sold.
    unknown = {"items": [{**i, "rank": None} for i in three["items"]], "waiting": []}
    _, first, second = picture(unknown, calm | {"next": "2026-12-24", "waiting": []})
    assert orders.UNRANKED in first and "밖에 있는 종목" not in first and "다음 순위" not in first and "<small>S&P 500</small>" in first
    assert orders.UNRANKED in second and "판단에 필요한 자료를 기다립니다." in second
    words = "\n".join(orders.text(evening(top3=three, dual=calm), seoul("2026-12-24T19:00")))
    assert "[듀얼 모멘텀] 매매 없음" in words and "마 237주 (33.33%, 지금 1위, S&P 500)" in words


def test_a_picture_that_telegram_would_refuse_goes_out_as_text(monkeypatch):
    """Width and height together may come to 10,000 pixels. On an evening with sixty shares to trade they are more."""
    monkeypatch.undo()  # the real card.render, in a browser
    try:
        assert card.render(["<h1>오늘 할 일</h1>"])[0].startswith(b"\x89PNG")
    except Exception as error:  # noqa: BLE001 - no browser or typeface on this computer
        pytest.skip(str(error)[:80])
    long = "<p>가</p>" * 200
    assert delivery.pictures(lambda: card.render([long]), lambda: ["text"]) == ["text"]
