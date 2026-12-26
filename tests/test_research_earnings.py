"""verdict/research: what was known on an evening, who is judged on it, and how the money moves. Companies here are made up."""
from __future__ import annotations

import datetime as dt
import json
import zipfile
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from verdict.factory import live, spec
from verdict.factory.engine import engine
from verdict.research import earnings, evening, filings, tilt

DAYS = pd.bdate_range("2024-01-01", "2025-12-31").drop(pd.to_datetime(["2024-05-15", "2025-01-01", "2025-01-28", "2025-01-29", "2025-01-30"]))


def day(text: str) -> pd.Timestamp:
    return pd.Timestamp(text)


# ── Filings ──────────────────────────────────────────────────────────────────

def report(code="000001", end="2024-03-31", quarter=1, three=None, total=None, three_ago=None, total_ago=None, **more) -> dict:
    return {"code": code, "group": True, "end": end, "quarter": quarter, "money": "KRW", "label": "영업이익(손실)", "finance": False, "file": "f", "three": three, "total": total,
            "three_ago": three_ago, "total_ago": total_ago, **more}


def test_a_fourth_quarter_is_the_year_less_nine_months_of_the_same_company():
    nine, year = report(end="2024-09-30", quarter=3, three=10, total=30, three_ago=8, total_ago=50), report(end="2024-12-31", quarter=4, total=45, total_ago=58)
    found = filings.quarters(pd.DataFrame([nine, year])).set_index("quarter")
    assert (found.at[4, "now"], found.at[4, "before"], found.at[4, "why"]) == (15, 8, "")
    assert (found.at[3, "now"], found.at[3, "before"]) == (10, 8)
    alone = filings.quarters(pd.DataFrame([year, nine | {"code": "000002"}])).set_index(["code", "quarter"])["why"]
    assert alone["000001", 4] == filings.NO_NINE
    mixed = filings.quarters(pd.DataFrame([nine | {"money": "USD"}, year])).set_index("quarter")["why"]
    assert mixed[4] == filings.OTHER_MONEY


@pytest.mark.parametrize("rows, why", [
    ([report(three=5, total=5, three_ago=4, total_ago=4), report(three=6, total=6, three_ago=4, total_ago=4)], filings.TWO), ([report(three=5, total=5)], filings.NO_YEAR_AGO),
    ([report(total=5, finance=True)], filings.SINCE_JANUARY), ([report(three=5, total=5, three_ago=4, total_ago=4, group=False)], filings.NO_GROUP),
    ([report(three=5, total=5, three_ago=4, total_ago=4, label="III. 영업손실")], filings.SIGN)])
def test_a_quarter_that_cannot_be_used_says_why(rows, why):
    assert filings.quarters(pd.DataFrame(rows))["why"].tolist() == [why]


@pytest.mark.parametrize("end, quarter, last_day, known", [
    ("2024-03-31", 1, "2024-05-16", "2024-05-17"),   # the 45th day is a holiday
    ("2024-12-31", 4, "2025-03-31", "2025-04-01"), ("2024-06-30", 2, "2024-08-14", "2024-08-15"), ("2025-09-30", 3, "2025-11-14", "2025-11-17")])
def test_a_report_counts_from_the_session_after_its_deadline(end, quarter, last_day, known):
    news = pd.Series([filings.deadline(day(end), quarter, DAYS)])
    days = filings.around(news, DAYS).iloc[0]
    assert (news[0], days["known"]) == (day(last_day), day(known))
    assert days["last"] < news[0]


def fact(start, end, val, filed, accn="1", form="10-Q") -> dict:
    return {"start": start, "end": end, "val": val, "filed": filed, "accn": accn, "form": form}


def test_american_quarters_are_taken_as_first_filed():
    facts = filings.first_filed({"units": {"USD": [
        fact("2023-01-01", "2023-03-31", 10, "2023-05-01"), fact("2024-01-01", "2024-03-31", 12, "2024-05-01"), fact("2023-01-01", "2023-03-31", 99, "2024-05-01", "2"),  # a year later it is told anew
        fact("2024-01-01", "2024-09-30", 40, "2024-11-01"), fact("2024-01-01", "2024-12-31", 65, "2025-02-20", form="10-K")]}})
    quarters = filings.year_before(filings.alone(facts)).set_index("end")
    first = quarters.loc[day("2024-03-31")]
    assert (first["now"], first["before"], first["news"], first["why"]) == (12, 10, day("2024-05-01"), "")
    assert quarters.at[day("2024-12-31"), "now"] == 25 and quarters.at[day("2024-12-31"), "news"] == day("2025-02-20")


def test_a_fourth_quarter_waits_for_the_later_of_its_two_figures():
    facts = filings.first_filed({"units": {"USD": [fact("2024-01-01", "2024-12-31", 65, "2025-02-20", form="10-K"), fact("2024-01-01", "2024-09-30", 40, "2025-03-10")]}})
    fourth = filings.alone(facts).set_index("end").loc[day("2024-12-31")]
    assert (fourth["val"], fourth["filed"]) == (25, day("2025-03-10"))


def test_a_year_ago_first_told_later_was_not_known():
    facts = filings.first_filed({"units": {"USD": [fact("2024-01-01", "2024-03-31", 12, "2024-05-01"), fact("2023-01-01", "2023-03-31", 10, "2025-05-01")]}})
    row = filings.year_before(filings.alone(facts)).set_index("end").loc[day("2024-03-31")]
    assert row["why"] == filings.NOT_YET and pd.isna(row["before"])


@pytest.mark.parametrize("accepted, last, known", [
    ("2024-02-01 16:05", "2024-02-01", "2024-02-02"), ("2024-02-01 07:30", "2024-01-31", "2024-02-01"), ("2024-02-01 11:00", "2024-01-31", "2024-02-02"), ("2024-02-03 09:00", "2024-02-02", "2024-02-05")])
def test_results_are_measured_over_the_first_whole_session_with_them(accepted, last, known):
    assert filings.clock(dt.datetime.fromisoformat(accepted), DAYS) == (day(last), day(known))


OWN = "연결재무제표기준영업(잠정)실적(공정공시)"


def disclosed(folder, monkeypatch, told=(), filed=()):
    """A made-up list of disclosures: code, day of receipt, title."""
    for kind, papers in (("told", told), ("filed", filed)):
        (folder / kind).mkdir()
        rows = [{"stock_code": code, "rcept_dt": received.replace("-", ""), "report_nm": title} for code, received, title in papers]
        (folder / kind / "2024Q2_001.json").write_text(json.dumps({"status": "000", "list": rows}), encoding="utf-8")
    monkeypatch.setattr(filings, "LISTS", folder)
    monkeypatch.setattr(filings, "load_kospi", lambda: pd.DataFrame(index=DAYS))


def test_results_are_a_companys_own_and_the_first_it_told(tmp_path, monkeypatch):
    disclosed(tmp_path, monkeypatch, told=[("000001", "2024-04-25", f"{OWN}     "), ("000001", "2024-04-25", "영업(잠정)실적(공정공시)"), ("000001", "2024-04-26", f"[기재정정]{OWN}"), ("000001", "2024-04-29", f"{OWN} (자회사의 주요경영사항)"),
                                           ("000002", "2024-04-25", "영업실적 등에 대한 전망(공정공시)"), ("", "2024-04-25", OWN), ("000002", "2024-05-04", "영업(잠정)실적(공정공시)")])
    found = filings.korean_results.__wrapped__()
    assert found[["share", "accepted", "last", "known"]].to_numpy().tolist() == [
        ["KR_000001", *map(day, ("2024-04-25", "2024-04-24", "2024-04-26"))], ["KR_000002", *map(day, ("2024-05-04", "2024-05-03", "2024-05-06"))]]  # the second on a Saturday
    assert filings.korean_results.__wrapped__("2024-05-01")["share"].tolist() == ["KR_000002"]


@pytest.mark.parametrize("told, filed, by, known", [
    ([("2024-02-07", OWN), ("2024-04-05", OWN), ("2024-04-26", OWN)], "2024-05-14", "results", "2024-04-29"),  # an early guess, then the results: the later of the two
    ([("2024-02-07", OWN)], "2024-05-14", "report", "2024-05-16"),                                            # the disclosure was about the quarter before
    ([("2024-04-10", f"{OWN}(월별)"), ("2024-04-11", "영업(잠정)실적(공정공시)")], "2024-05-14", "report", "2024-05-16"),  # one month, and the parent alone
    ([], "2024-06-20", "report", "2024-06-21"),                                                                 # late
    ([("2024-04-26", OWN)], None, "deadline", "2024-05-17")])
def test_a_korean_quarter_counts_from_the_day_it_was_told(tmp_path, monkeypatch, told, filed, by, known):
    disclosed(tmp_path, monkeypatch, [("000001", *paper) for paper in told], [("000001", filed, "분기보고서 (2024.03)"), ("000001", "2024-08-20", "[기재정정]분기보고서 (2024.03)")] if filed else [])
    quarter = {"share": "KR_000001", "end": day("2024-03-31"), "news": day("2024-05-16"), "last": day("2024-05-14"), "known": day("2024-05-17"), "why": ""}
    monkeypatch.setattr(filings, "korean", lambda: pd.DataFrame([quarter]))
    found = filings.korean_told.__wrapped__()
    assert found[["by", "known"]].to_numpy().tolist() == [[by, day(known)]]
    assert found["last"][0] < found["news"][0] < found["known"][0]


# ── Evenings and weights ─────────────────────────────────────────────────────

def small(shares=("KR_000001", "KR_000002", "US_AA", "US_BB"), days=60, seed=1) -> evening.Table:
    rng, american = np.random.default_rng(seed), np.array([s.startswith("US_") for s in shares])
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, (days, len(shares))), axis=0))
    opened = close * np.exp(rng.normal(0, 0.01, close.shape))
    plan = replace(spec.load(live.FOLLOWED).plan(), hold=2, size=0.5, after=(0,))
    ends = np.zeros(days, bool)
    ends[9::10] = True
    return evening.Table(DAYS[:days], list(shares), american, rng.random(close.shape), opened, close, np.zeros(close.shape, bool), np.full(days, 1e-4), (ends,), 5, plan)


def test_an_evening_knows_new_york_of_the_night_before():
    x = np.arange(8.0).reshape(4, 2)
    moved = evening.down(x, np.array([False, True]))
    assert moved[:, 0].tolist() == x[:, 0].tolist()
    assert np.isnan(moved[0, 1]) and moved[1:, 1].tolist() == x[:-1, 1].tolist()


def test_the_plain_account_is_the_engine():
    t = small()
    t.opened[20:23, 0] = np.nan  # a halt over a decision
    raw = np.where(np.random.default_rng(3).random(t.score.shape) < 0.5, 1.0, 2.0)
    no, p = np.zeros(t.score.shape), t.plan
    values, count, _, _ = engine()(t.opened, t.close, t.score, no.astype(bool), t.dead, no, raw, t.ends[0], np.ones(len(t.days)), t.parked, p.hold, p.size, evening.keep(p), p.reweight, p.refill, p.stop, p.trail,
                                   p.longest, p.cooldown, evening.costs.BASE.buy, evening.costs.BASE.sell, evening.costs.BASE.park, t.first)
    own, held, chosen = evening.account(t, 0, raw)
    assert np.array_equal(own.to_numpy(), values) and held == count.tolist()
    assert all(len(mine) == 2 for mine in chosen.values())


def test_a_share_given_up_early_is_out_at_the_next_open_until_the_money_is_decided_again():
    t = small()
    _, _, chosen = evening.account(t, 0)
    leave = np.zeros(t.score.shape, bool)
    leave[23, chosen[19][0]] = True
    plain, sold = evening.run(t), evening.run(t, leave=leave)
    counts = [run["each"][0][1][20 - t.first:31 - t.first].tolist() for run in (plain, sold)]
    assert counts == [[2] * 11, [2] * 4 + [1] * 6 + [2]]
    assert np.array_equal(plain["values"][:24 - t.first], sold["values"][:24 - t.first]) and plain["values"].iloc[24 - t.first] != sold["values"].iloc[24 - t.first]
    with pytest.raises(ValueError):
        evening.run(evening.cut(t, [chosen])[0], leave=leave)


def deal(good, judged=None) -> tilt.Deal:
    good, judged = np.array(good, float), np.arange(len(good)) if judged is None else np.array(judged, int)
    signs = np.full((1, len(good)), np.nan)
    signs[0, judged] = good[judged]
    return tilt.deal([{0: np.arange(len(good))}], signs, 0)


def test_four_of_five_percent_become_eight_and_four():
    d = deal([1, 0, 0, 0])
    assert np.allclose(0.05 * d.weights(d.good), [0.08, 0.04, 0.04, 0.04])


def test_one_share_or_all_alike_change_nothing_and_the_unjudged_keep_theirs():
    assert all(len(deal(good, judged).row) == 0 for good, judged in (([1, 1, 1], None), ([0, 0], None), ([1, 0, 0], [0]), ([1, 0, 0], [])))
    d = deal([1, 0, 0, 1], judged=[0, 1])
    assert d.column.tolist() == [0, 1] and np.isclose(d.weights(d.good).sum(), 2)


def test_lots_deal_the_same_weights_and_the_same_lots_again():
    d = tilt.Deal(np.repeat([0, 1], [5, 4]), np.zeros(9, int), np.arange(9), np.array([1, 0, 0, 0, 0, 1, 1, 0, 0.0]))
    one, again, other = (d.shuffled(np.random.default_rng(seed)) for seed in (7, 7, 8))
    assert one.tolist() == again.tolist() and one.tolist() != other.tolist()
    for lot in (one, other):
        assert np.bincount(d.group, lot).tolist() == [1, 2]
    assert d.best(np.array([1, 2, 5, 4, 3, 9, 6, 7, 8.0])).tolist() == [0, 0, 1, 0, 0, 1, 0, 0, 1]


def test_a_share_in_several_parts_weighs_what_they_gave_it_together():
    t = small()
    weights = tilt.raw(t)
    weights[19, 0] = 1.5
    assert tilt.heaviest(t, [{9: np.array([0, 1]), 29: np.array([2, 3])}, {19: np.array([0, 2])}], weights) == 100 * 0.5 * (1 + 1.5) / 2


def news(*rows) -> pd.DataFrame:
    return pd.DataFrame([{"share": share, "end": day(end), "last": day(known), "known": day(known), "good": good, "why": "" if good == good else "x"} for share, end, known, good in rows])


def test_news_counts_from_its_evening_for_63_sessions_and_the_newest_quarter_stands(monkeypatch):
    t = small(days=100)
    monkeypatch.setattr(tilt, "markets", lambda days, shares: {"KR": np.arange(100), "US": np.arange(100)})
    at = [f"{d:%Y-%m-%d}" for d in t.days]
    e = tilt.known(t, news(("KR_000001", "2023-12-31", at[10], 1), ("KR_000002", "2023-12-31", at[10], 1), ("KR_000002", "2024-03-31", at[30], np.nan), ("KR_000002", "2023-09-30", at[40], 1), ("US_AA", "2023-12-31", at[10], 1)))
    good = e.good()
    assert np.flatnonzero(good[:, 0] == 1).tolist() == list(range(10, 74))
    assert np.flatnonzero(good[:, 1] == 1).tolist() == list(range(10, 30)), "a newer quarter that cannot be judged ends the older one, and a late old one does not come back"
    assert np.flatnonzero(good[:, 2] == 1).tolist() == list(range(11, 75)), "what New York knows at its close is known in Seoul the next evening"


def test_a_share_below_its_high_is_not_judged_or_counts_as_not_good(monkeypatch):
    monkeypatch.setattr(tilt, "at_close", lambda table, field, when="last": pd.Series([1, 0, np.nan, 1]))
    monkeypatch.setattr(tilt, "near_high", lambda: None)
    table = news(*(("KR_000001", "2024-03-31", "2024-05-16", good) for good in (1, 1, 1, np.nan)))
    main, low = tilt.require_high(table, False), tilt.require_high(table, True)
    assert main["why"].tolist() == ["", tilt.BELOW, tilt.NO_HIGH, "x"] and low["why"].tolist() == ["", "", tilt.NO_HIGH, "x"]
    assert main["good"].fillna(-1).tolist() == [1, -1, -1, -1] and low["good"].fillna(-1).tolist() == [1, 0, -1, -1]


@pytest.mark.parametrize("numbers, said", [((1, 95, 0.5, 0.5, [1, 1, 1]), "useful"), ((1, 80, 0.5, 0.5, [1, 1, 1]), "open"), ((1, 95, -0.1, 0.5, [1, 1, 1]), "open"), ((1, 95, 0.5, -0.1, [1, 1, 1]), "open"),
                                           ((1, 95, 0.5, 0.5, [1, -1, 1]), "open"), ((-1, 40, -2, -2, [1, 1, 1]), "useless"), ((-1, 60, -2, -2, [1, 1, 1]), "open")])
def test_the_result_is_read_by_the_rule_written_before(numbers, said):
    assert tilt.reading(*numbers) == said


@pytest.mark.parametrize("numbers, reasons", [((0.1, 900, 0.1), 0), ((0.0, 950, 1.0), 1), ((0.5, 899, 1.0), 1), ((0.5, 950, 0.0), 1), ((-1, 100, -1), 3)])
def test_the_next_line_is_dropped_for_any_one_of_the_three_reasons_written_before(numbers, reasons):
    assert len(tilt.dropped(*numbers)) == reasons


# ── Forecasts ────────────────────────────────────────────────────────────────

BASE = {kind: {name: sample for name, (_, sample) in fields.items()} for kind, fields in earnings.RECORDS.items()}


def sheet(tmp_path, kind, *changes) -> tuple[pd.DataFrame, pd.DataFrame]:
    path = tmp_path / f"{kind}.csv"
    pd.DataFrame([BASE[kind] | change for change in changes]).to_csv(path, index=False, encoding="utf-8-sig")
    tables, bad = earnings.check(path)
    good = tables.get(kind, pd.DataFrame())
    assert set(tables) <= {kind} and len(good) + len(bad) == len(changes), "every row is either used or refused with a reason"
    return good, bad


def brokers(*said, **more) -> list[dict]:
    return [{"broker_id": name, "estimate": str(estimate), "published_at": when} | more for name, estimate, when in said]


@pytest.fixture(autouse=True)
def seoul(monkeypatch):
    monkeypatch.setattr(earnings, "load_kospi", lambda: pd.Series(1.0, index=DAYS))


THREE = brokers(("A", 100, "2025-10-01"), ("B", 110, "2025-10-01"), ("C", 130, "2025-10-01"))


def test_units_are_made_one_and_a_wrong_code_unit_clock_or_firm_is_refused(tmp_path):
    good, bad = sheet(tmp_path, "forecast", {}, {"broker_id": "B", "estimate": "12,000", "scale": "백만원"}, {"broker_id": "C", "scale": "억"}, {"security_code": "5930"}, {"broker_id": "D", "published_at": "2025-09-01T08:10:00"},
                      {"broker_id": "E", "scope": ""}, {"broker_id": "F", "status": "withdrawn"}, {"broker_id": "G", "period_end": "2025-09-29"}, {})
    assert good["estimate"].tolist() == [120e8, 120e8] and good["share"].tolist() == ["KR_000001"] * 2
    assert bad["row"].tolist() == [4, 5, 6, 7, 8, 9, 10]
    for row, word in zip(bad["why"], ("단위", "여섯 자리", "시간대", "scope", "철회", "마지막 날", "똑같은")):
        assert word in row


@pytest.mark.parametrize("kind, changes, word", [
    ("forecast", [{}, {"issuer_id": "C-0009", "broker_id": "B"}], "두 회사"), ("forecast", [{}, {"estimate": "130"}], "서로 다른 금액"), ("forecast", [{}, {"estimate": "130", "published_at": "2025-09-01"}], "앞뒤를 알 수 없음"),
    ("forecast", [{}, {"broker_id": "B", "period_end": "2025-12-31"}], "서로 맞지 않음"), ("result", [{"release_type": "correction", "original_id": "F-0"}], "처음 공시가 파일에 없음")])
def test_rows_that_cannot_stand_together_are_all_refused(tmp_path, kind, changes, word):
    good, bad = sheet(tmp_path, kind, *changes)
    assert good.empty and bad["why"].str.contains(word).all()


def test_a_code_may_pass_to_another_company_later(tmp_path):
    good, bad = sheet(tmp_path, "forecast", {"period_end": "2020-09-30", "fiscal_quarter": "2020Q3"}, {"issuer_id": "C-0009"})
    assert len(good) == 2 and bad.empty


def test_a_workbook_keeps_zeros_typed_as_text_and_shows_those_lost(tmp_path):
    names, main = list(BASE["forecast"]), "http://schemas.openxmlformats.org/spreadsheetml/2006/main"

    def cell(column, row, value):
        place, letters = column + 1, ""
        while place:
            place, rest = divmod(place - 1, 26)
            letters = chr(65 + rest) + letters
        return f'<c r="{letters}{row}"><v>{value}</v></c>' if isinstance(value, int) else f'<c r="{letters}{row}" t="inlineStr"><is><t>{value}</t></is></c>' if value else ""
    rows = [names, list(BASE["forecast"].values()), list((BASE["forecast"] | {"security_code": 1, "broker_id": "B"}).values()), list((BASE["forecast"] | {"published_at": 45901, "broker_id": "C"}).values())]
    body = "".join(f'<row r="{r}">{"".join(cell(c, r, value) for c, value in enumerate(row))}</row>' for r, row in enumerate(rows, 1))
    path = tmp_path / "forecast.xlsx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="s" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{main}"><sheetData>{body}</sheetData></worksheet>')
    tables, bad = earnings.check(path)
    good = tables["forecast"]
    assert (good["share"].tolist(), bad["row"].tolist()) == (["KR_000001"] * 2, [3])
    assert good["spoke"].tolist()[1] == day("2025-09-01"), "a day Excel keeps as a number"


def test_only_what_was_said_before_the_close_ahead_of_the_release_counts(tmp_path):
    result, _ = sheet(tmp_path, "result", {"actual": "120"})  # 2025-10-14 08:40, so the forecasts of 10-13 15:30
    later = brokers(("A", 200, "2025-10-13T15:31:00+09:00"), ("B", 300, "2025-10-13"))
    told, _ = sheet(tmp_path, "forecast", *THREE, *later)
    row = earnings.surprise("forecast", told, result).iloc[0]
    assert (row["last"], row["known"], row["brokers"], row["good"]) == (day("2025-10-13"), day("2025-10-14"), 3, 1)
    late, _ = sheet(tmp_path, "consensus", {"mean": "110"})  # 23:00 of the evening before
    assert earnings.surprise("consensus", late, result)["why"].tolist() == [earnings.NO_AVERAGE]


def test_a_brokers_last_word_is_taken_before_withdrawals_and_old_ones_drop_out(tmp_path):
    result, _ = sheet(tmp_path, "result", {})
    gone, _ = sheet(tmp_path, "forecast", *THREE, {"broker_id": "C", "estimate": "", "status": "withdrawn", "published_at": "2025-10-10T09:00:00+09:00"})
    assert earnings.surprise("forecast", gone, result)["why"].tolist() == [earnings.TOO_FEW], "C said 130 before it withdrew"
    old, _ = sheet(tmp_path, "forecast", *THREE[:2], *brokers(("C", 130, "2025-07-01")))
    assert earnings.surprise("forecast", old, result)["brokers"].tolist() == [2]


def test_a_correction_never_changes_the_first_result(tmp_path):
    told, _ = sheet(tmp_path, "forecast", *THREE)
    result, _ = sheet(tmp_path, "result", {"actual": "105"}, {"actual": "150", "first_published_at": "2025-10-20T09:00:00+09:00", "filing_id": "F-2", "original_id": "F-1", "release_type": "correction", "revision_id": "1"})
    assert earnings.surprise("forecast", told, result)[["known", "good"]].values.tolist() == [[day("2025-10-14"), 0.0]]


def test_a_day_without_a_time_counts_from_the_next_session(tmp_path):
    result, _ = sheet(tmp_path, "result", {"first_published_at": "2025-10-17", "precision": "date"})
    row = earnings.first_results(result, DAYS).iloc[0]
    assert (row["last"], row["known"]) == (day("2025-10-16"), day("2025-10-20"))


def test_result_and_forecast_in_other_units_are_held_back(tmp_path):
    told, _ = sheet(tmp_path, "forecast", *THREE)
    result, _ = sheet(tmp_path, "result", {"actual": "12000"})  # million won under the name of 100 million
    assert earnings.surprise("forecast", told, result)["why"].tolist() == [earnings.UNITS]
    separate, _ = sheet(tmp_path, "forecast", *(row | {"scope": "separate"} for row in THREE))
    assert earnings.surprise("forecast", separate, sheet(tmp_path, "result", {})[0])["why"].tolist() == [earnings.OTHER_BASIS]


def test_revisions_compare_one_quarter_over_a_years_end(tmp_path):
    fourth, first = {"period_end": "2024-12-31", "fiscal_quarter": "2024Q4"}, {"period_end": "2025-03-31", "fiscal_quarter": "2025Q1"}
    before = [row | quarter for quarter in (fourth, first) for row in brokers(("A", 100, "2024-12-02"), ("B", 100, "2024-12-02"), ("C", 100, "2024-12-02"))]
    now = [row | fourth for row in brokers(("A", 90, "2025-01-06"), ("B", 80, "2025-01-06"), ("D", 500, "2025-01-06"))] + [row | first for row in brokers(("A", 120, "2025-01-06"), ("B", 130, "2025-01-06"))]
    told, _ = sheet(tmp_path, "forecast", *before, *now)
    result, _ = sheet(tmp_path, "result", fourth | {"first_published_at": "2025-01-20T08:00:00+09:00"})
    found = earnings.revision("forecast", told, result, {day(d): {"KR_000001"} for d in ("2025-01-10", "2025-01-21")})
    assert found["about"].tolist() == [day("2024-12-31"), day("2025-03-31")], "the fourth quarter until it is told, then the next one"
    assert found["good"].tolist() == [0, 1] and found["voices"].tolist() == [3, 3], "D spoke only once and is not compared"


def test_a_providers_average_must_have_been_kept_from_its_day(tmp_path):
    kept, _ = sheet(tmp_path, "consensus", *({"consensus_asof": asof, "available_at": f"{asof}T18:00:00+09:00", "mean": mean} for asof, mean in (("2025-09-01", "100"), ("2025-10-10", "110"))))
    result, _ = sheet(tmp_path, "result", {"actual": "120"})
    assert earnings.surprise("consensus", kept, result)["good"].tolist() == [1]
    assert earnings.revision("consensus", kept, result, {day("2025-10-13"): {"KR_000001"}})["good"].tolist() == [1]
    remade = kept.assign(vintage_status="reconstructed")
    assert earnings.surprise("consensus", remade, result)["why"].tolist() == [earnings.REMADE]
    assert earnings.revision("consensus", remade, result, {day("2025-10-13"): {"KR_000001"}})["why"].tolist() == [earnings.NOT_BOTH]


def test_templates_and_their_example_pass_their_own_check(tmp_path):
    earnings.templates(tmp_path)
    empty, filled = ([folder / f"{kind}.csv" for kind in earnings.RECORDS] for folder in (tmp_path, tmp_path / "example"))
    assert earnings.check(*empty)[0] == {}
    tables, bad = earnings.check(*filled)
    assert set(tables) == set(earnings.RECORDS) and bad.empty
    assert earnings.surprise("forecast", tables["forecast"], tables["result"])["good"].tolist()[0] == 1
