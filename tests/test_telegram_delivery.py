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
    none = {"told": "2026-12-21", "trades": [], "news": None, "items": [], "waiting": [], "signal": None, "leaving": [],
            "sold": {"day": None, "scored": 0, "won": 0, "avg_return_pct": None, "avg_index_pct": None, "picks": []}, "record": {"since": "2026-12-21"}}
    top3 = none | {"as_of": "2026-12-23", "next": "2026-12-24", "trend": None}
    dual = none | {"as_of": "2026-12-24", "next": "2026-12-30",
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
    fund = {"market": "US", "ticker": "SPYM", "name": "SPYM", "price": 100.0, "reason": "미국 주식", "weight_pct": 30, "rs": None, "rank": None, "signal": None}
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
    assert "<b>237주</b>" in first and "지금 1위, S&P 500" in first and "지금 6위 밖에 있는 종목: 사(8위). 리밸런싱일에도 그러면 팝니다." in first and "다음 순위: 3위 아" in first
    assert "다음 리밸런싱일 12월 24일(목), 결과는 12월 25일(금) 저녁" in first
    assert orders.KEPT in first and orders.TRADED not in first and orders.KEPT not in second  # nobody makes three shares equal again on an evening without a trade
    # Funds alone are named in a word until there is something to trade.
    assert "<b>보유: 올웨더 100%" in second and "SPYM" not in second and "다음 리밸런싱일 12월 30일(수), 결과는 그날 저녁" in second
    assert "코스피가 100일선보다 12.9% 낮아 국내 종목은 사지 않습니다." in second and "S&P 500이 100일선보다 1.2% 높아 미국 종목을 살 수 있습니다." in second
    assert "국내 매수 대기 종목: 가나. 리밸런싱일 종가에 코스피가 100일선보다 높으면 순서대로 삽니다." in second and "미국 매수 대기 종목: 라. 리밸런싱일에 새로 살 종목이 필요하면 순서대로 삽니다." in second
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
    assert "매매 후 보유: 국내 종목 5%, 미국 종목 5%, 올웨더 90%" in second and "RS 91, 코스피 200" in second and orders.RS in second and orders.TRADED in second and orders.KEPT not in second
    assert "코스피가 100일선보다 12.9% 낮습니다. 리밸런싱일 종가에도 낮으면 국내 종목을 팝니다." in second and "높아 미국 종목을 보유합니다." in second
    assert "1주 미만" in second and "미국 주식 ETF" in second  # a share at $4,000 costs more than 5% of 1억원

    # Sent late, it says so; once the session is over there is nothing left to trade in that market.
    assert "미국 시장이 12월 24일(목) 23:30에 이미 열렸습니다." in picture(*traded, now="2026-12-25T01:00")[2]
    assert "올웨더를" not in picture(*traded, now="2026-12-25T03:00")[2] and picture(*traded, now="2026-12-29T06:00")[0].startswith("미국 상승률 상위 3종목: 매매 없음\n듀얼 모멘텀: 매매 없음")
    # Without prices nobody knows the ranks: that is said, and not that every share is to be sold.
    unknown = {"items": [{**i, "rank": None} for i in three["items"]], "waiting": []}
    _, first, second = picture(unknown, calm | {"next": "2026-12-24", "waiting": []})
    assert orders.UNRANKED in first and "밖에 있는 종목" not in first and "다음 순위" not in first and "<small>S&P 500</small>" in first
    assert orders.UNRANKED in second and "리밸런싱에 필요한 자료를 기다립니다." in second
    words = "\n".join(orders.text(evening(top3=three, dual=calm), seoul("2026-12-24T19:00")))
    assert "[듀얼 모멘텀] 매매 없음" in words and "마 237주 (33.33%, 지금 1위, S&P 500)" in words


def test_the_message_tells_what_the_shares_have_made_since_they_came_in(monkeypatch):
    monkeypatch.setattr(card, "render", lambda cards: cards)
    monkeypatch.setattr(card, "Photo", lambda png, caption: png)
    bought = {"day": "2026-08-21", "entry_date": "2026-08-24", "price": 142.7, "return_pct": 68.73, "index": "NASDAQ100", "index_pct": -7.57}
    share = {"market": "US", "ticker": "MRNA", "name": "모더나", "price": 250.0, "reason": "S&P 500", "weight_pct": 50, "rs": 99, "rank": 1, "signal": bought}
    waiting = share | {"name": "팔로", "rank": 2, "signal": bought | {"day": "2026-12-23", "entry_date": None, "price": None, "return_pct": None, "index_pct": None}}
    fund = share | {"name": "SPYM", "reason": "미국 주식", "weight_pct": 100, "rs": None, "rank": None, "signal": bought | {"index": "SP500"}}
    indexes = [{"key": "NASDAQ100", "return_pct": -7.57}, {"key": "SP500", "return_pct": None}]
    leaving = [{"name": "찰스 리버", "day": "2026-11-06", "exit_date": None, "return_pct": 3.25}]
    sold = {"day": "2026-03-27", "scored": 8, "won": 5, "avg_return_pct": 34.47, "avg_index_pct": 2.98, "picks": [
        {"name": name, "day": "2026-03-27", "exit_date": day, "return_pct": made} for name, day, made in (*((f"팔린 {i}", "2026-12-21", 10.0 * i) for i in range(6)), ("루멘텀", "2026-12-17", -32.39), ("샌디스크", "2026-12-16", 19.46))]}
    three = {"items": [share, waiting], "waiting": [share], "signal": {"day": "2026-08-21", "entry_date": "2026-08-24", "return_pct": 9.57, "indexes": indexes}, "leaving": leaving, "sold": sold}
    calm = {"items": [fund], "waiting": [share], "signal": {
        "day": "2025-11-20", "entry_date": "2025-11-21", "return_pct": -0.03, "indexes": [{"key": "KOSPI", "return_pct": 11.01}, {"key": "SP500", "return_pct": 2.65}]}}
    ideas, now = evening(top3=three, dual=calm), seoul("2026-12-24T19:00")
    [drawn], [words] = orders.card(ideas, now), orders.text(ideas, now)
    assert '<b class="up">+68.7%</b><small>나스닥 100 ETF -7.6%</small>' in drawn and "08.24 편입, 지금 1위" in drawn and "편입 예정, 지금 2위" in drawn
    assert "모더나 142주 (50%, 08.24 편입, 지금 1위, S&P 500): 현재 수익률 +68.7% (나스닥 100 ETF -7.6%)" in words and "편입 예정, 지금 2위, S&P 500)\n" in words
    # The whole beside its index funds, and what was sold within a year. The words are those of the bot (apps/web/lib/telegram/book.ts).
    assert "누적 수익률 +9.6% (08.24 편입 이후), 벤치마크 -7.6% (나스닥 100 ETF), S&P 500 ETF –, 평균 실현 수익률 +34.5% (최근 1년 편출 8종목), 승률 63% (8종목 중 5종목)" in words
    assert "누적 수익률 0.0% (2025.11.21 편입 이후), 벤치마크 +11.0% (코스피 ETF), S&P 500 ETF +2.6%\n" in words
    assert '<dt>평균 실현 수익률</dt><dd><b class="up">+34.5%</b><small>최근 1년 편출 8종목</small></dd>' in drawn and '<dt>승률</dt><dd><b class="">63%</b><small>8종목 중 5종목</small></dd>' in drawn
    # Of what was sold the last week is news. Six of the seven would be too many to name.
    for said in ("편출 예정 종목의 현재 수익률: 찰스 리버 +3.3%", "최근 1주 편출 종목의 실현 수익률: 팔린 0 0.0%, 팔린 1 +10.0%, 팔린 2 +20.0%, 팔린 3 +30.0%, 팔린 4 +40.0% 외 2종목", orders.BASIS, f"2026.12.21 {orders.EARLY}"):
        assert said in words and said in drawn, said
    # An evening without anything bought says nothing of it. When all shares are sold for others, what they have made is told still.
    quiet = orders.text(evening(top3={"items": [share | {"signal": None}]}), now)[0]
    assert "편입" not in quiet and "수익률" not in quiet
    turned = evening(top3={"items": [waiting], "leaving": leaving})
    [drawn], [words] = orders.card(turned, now), orders.text(turned, now)
    assert "편출 예정 종목의 현재 수익률: 찰스 리버 +3.3%\n" in words and "편입 예정, 지금 2위" in words and ">현재 수익률</th>" not in drawn and orders.EARLY in words
    # Only what was bought before anybody was told is a backtest.
    later = {**share, "signal": bought | {"day": "2026-12-21"}}
    assert orders.EARLY not in orders.text(evening(top3={"items": [later], "signal": three["signal"] | {"day": "2026-12-21"}, "sold": sold | {"day": "2026-12-22"}}), now)[0]


def test_a_long_list_stands_on_a_picture_of_its_own(monkeypatch):
    """Telegram makes a high picture small: twenty-five shares under each other could not be read."""
    monkeypatch.setattr(card, "render", lambda cards: cards)
    bought = {"day": "2026-12-22", "entry_date": "2026-12-23", "price": 90.0, "return_pct": 11.0, "index": "SP500", "index_pct": 1.0}
    share = {"market": "US", "ticker": "A", "name": "가", "price": 100.0, "reason": "S&P 500", "weight_pct": 5, "rs": 99, "rank": 1, "signal": bought}
    coming = {"signal": bought | {"entry_date": None, "price": None, "return_pct": None, "index_pct": None}}
    items = [*(share | {"name": f"미국{n}"} for n in range(5)), share | coming | {"name": "새 종목"}, *(share | coming | {"market": "KR", "name": f"국내{n}"} for n in range(3)), share | {"name": "SPYM", "rs": None, "rank": None, "weight_pct": 55}]

    def pictures(shares):
        dual = {"items": shares, "trades": [trade("US", "2026-12-24", "새로 살 종목: 새 종목")]}
        return orders.card(evening(dual=dual), seoul("2026-12-24T19:00"))
    first, second = pictures(items)
    assert "새로 살 종목: 새 종목" in first.png and "매매 후 보유: 국내 종목 15%, 미국 종목 30%, 올웨더 55%" in first.png and not any(note in first.png for note in ("미국0", orders.RS, orders.TRADED))
    assert "/buy 3000만" in first.caption and second.caption == "듀얼 모멘텀: 매매 후 보유할 종목과 수량"
    assert all(second.png.count(f">{i['name']}</td>") == 1 for i in items) and orders.COUNTED in second.png and orders.TRADED in second.png
    # Each country and the funds by themselves. Where nothing is held yet there is no column of dashes.
    korean, rest = second.png[second.png.index("<h3>국내"):].split("<h3>미국")
    assert korean.startswith("<h3>국내 종목 15%, 3종목 편입 예정</h3>") and orders.RETURN not in korean
    assert rest.startswith(" 종목 30%, 6종목</h3>") and rest.count(">편입 예정</td>") == 1 and '<b class="up">+11.0%</b>' in rest and "<h3>올웨더 55%, 1종목</h3>" in rest
    [only] = pictures(items[2:])  # eight can stand in the first one
    assert "미국2" in only.png and orders.RS in only.png and orders.COUNTED in only.png


def test_a_return_is_rounded_as_the_site_rounds_it():
    assert [orders.pct_text(v) for v in (3.25, -3.25, 1.15, 0.04, -0.04, 1234.56, None)] == ["+3.3%", "-3.3%", "+1.1%", "0.0%", "0.0%", "+1,234.6%", "–"]


def test_a_picture_that_telegram_would_refuse_goes_out_as_text(monkeypatch):
    """Width and height together may come to 10,000 pixels."""
    monkeypatch.undo()  # the real card.render, in a browser
    try:
        assert card.render(["<h1>오늘 할 일</h1>"])[0].startswith(b"\x89PNG")
    except Exception as error:  # noqa: BLE001 - no browser or typeface on this computer
        pytest.skip(str(error)[:80])
    long = "<p>가</p>" * 200
    assert delivery.pictures(lambda: card.render([long]), lambda: ["text"]) == ["text"]
