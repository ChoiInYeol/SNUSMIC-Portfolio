"""verdict/research: what the two studies share. A line says what it is, and the conditions stay as they were written."""
from __future__ import annotations

import hashlib
import io
import json

import numpy as np
import pandas as pd
import pytest

from verdict.research import bold, command, curve, filings, manifest, sources, yearend


def line(numbers, days=None, **change) -> curve.Curve:
    days = pd.date_range("2024-01-01", periods=len(numbers), freq="D") if days is None else pd.to_datetime(days)
    return curve.Curve(**{"name": "x", "values": pd.Series(numbers, index=days, dtype=float), "basis": "b", "valued": "v", "traded": "t", "costs": ("buy 0.1%",),
                          "turnover": 100.0, "as_of": "2024-12-31", **change})


def test_the_conditions_are_the_ones_written_before_any_result():
    frozen = manifest.PLAN.read_text(encoding="utf-8").split("\n[[later]]")[0].rstrip("\n") + "\n"
    assert hashlib.sha256(frozen.encode()).hexdigest() == "c704556bdf0e913f9941d2f75c4f2b6ad6f6a521ffdef794e8a3fb0ab1116df3"
    p = manifest.plan()
    assert (p["seed"], p["as_of"]) == (20261226, "2026-12-22")
    for name, weights in (p["funding"]["portfolios"] | p["funding"]["stress_only"]).items():
        assert sum(weights) in (1.0, 1.25, 1.5, 2.0), name


@pytest.mark.parametrize("wrong", [{"currency": "USD"}, {"as_of": "2024-01-01"}, {"numbers": [1, np.nan]}, {"numbers": [1, 0]}, {"numbers": [2, 3]}, {"days": ["2024-01-02", "2024-01-01"]},
                                   {"days": ["2024-01-01", "2024-01-01"]}])
def test_a_line_that_hides_something_is_refused(wrong):
    with pytest.raises(ValueError):
        line(**{"numbers": [1, 1.1], **wrong})


def test_a_saved_line_comes_back_whole(tmp_path):
    before = line([1, 1.5, 0.75], coverage={"positions": 3}, missing=("2024-01-02",))
    curve.save(before, tmp_path)
    after = curve.load("x", tmp_path)
    pd.testing.assert_series_equal(before.values, after.values, check_names=False, check_freq=False)
    assert {k: v for k, v in before.__dict__.items() if k != "values"} == {k: v for k, v in after.__dict__.items() if k != "values"}


def test_a_part_of_a_line_starts_at_one_on_the_last_day_before_it():
    part = line([1, 2, 4, 8]).between("2024-01-02", "2024-01-03")
    assert part.values.tolist() == [1, 2] and part.values.index[0] == pd.Timestamp("2024-01-02")


def test_measures_of_a_line_reckoned_by_hand():
    days = pd.to_datetime(["2020-01-01", "2020-07-01", "2021-01-01", "2021-07-01", "2022-01-01"])
    m = curve.measure(pd.Series([1.0, 2.0, 1.0, 1.5, 2.25], days))
    assert m["cagr"] == pytest.approx(100 * (2.25 ** (365.25 / 731) - 1)) and m["mdd"] == -50
    assert (m["peak"], m["trough"], m["recovery_days"], m["not_yet_days"]) == ("2020-07-01", "2021-01-01", 549, None)
    assert m["worst_year"] == pytest.approx(-25)  # from 2020-07-01 to 2021-07-01
    assert curve.measure(pd.Series([1.0, 2.0, 1.0], days[:3]))["not_yet_days"] == 184


def test_a_key_is_read_from_the_environment_or_from_env(tmp_path, monkeypatch):
    kept = tmp_path / ".env"
    kept.write_text('# keys\nOTHER=1\nDART_API_KEY="abc=1"\n', encoding="utf-8")
    monkeypatch.delenv("DART_API_KEY", raising=False)
    assert (sources.own_key("DART_API_KEY", kept), sources.own_key("DART_API_KEY", tmp_path / "none")) == ("abc=1", "")
    monkeypatch.setenv("DART_API_KEY", "from outside")
    assert sources.own_key("DART_API_KEY", kept) == "from outside"


def test_a_no_in_the_form_of_a_yes_ends_the_run_and_is_not_kept(tmp_path, monkeypatch):
    said = {"status": "020", "message": "요청 제한을 초과하였습니다."}
    monkeypatch.setattr(sources, "SOURCES", tmp_path)
    monkeypatch.setattr(sources.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(said).encode()))
    with pytest.raises(SystemExit) as refused:
        sources.get("https://example.invalid/?crtfc_key=abc", "x.json", pause=0, refusal=filings._refusal)
    assert "020" in str(refused.value) and "abc" not in str(refused.value) and not list(tmp_path.iterdir())
    said |= {"status": "013"}  # nothing found is an answer
    assert sources.get("https://example.invalid/", "x.json", pause=0, refusal=filings._refusal) == (tmp_path / "x.json").read_bytes()


def test_every_word_of_the_command_leads_to_a_part():
    named = {text.split()[4] for text in command.__doc__.splitlines() if text.strip().startswith("uv run va research")}
    assert named == set(command.DO)


def test_a_study_reads_the_indices_as_they_stood_on_the_last_day_of_the_plan(monkeypatch):
    from verdict.prices import indices
    from verdict.research import compare
    seen, today = [], indices.closed_bar_end
    monkeypatch.setattr(compare, "main", lambda argv: seen.append(indices.closed_bar_end("KR")) or 0)
    monkeypatch.setattr("sys.argv", ["research", "compare"])
    assert command.main() == 0 and seen[0].isoformat() == manifest.plan()["as_of"]
    assert indices.closed_bar_end is today


def test_a_loan_on_a_line_that_never_swings_loses_nothing_to_swings():
    from verdict.research import turns
    days = pd.DatetimeIndex(["2020-01-01"]).append(pd.date_range("2020-01-31", periods=36, freq="ME"))
    steady, jumpy = 1.01 ** np.arange(37), np.cumprod(np.append(1.0, np.tile([1.21, 0.81], 18)))
    found = turns.why({"x": pd.DataFrame({"dual": jumpy, "ndx": steady}, days)}).set_index("portfolio")
    assert found.loc["N150", "swings"] == pytest.approx(0, abs=1e-9) and found.loc["D150", "swings"] < -5
    assert (found["exposure"] + found["swings"] + found["interest"]).to_numpy() == pytest.approx(found["left"].to_numpy())


def test_cash_beside_futures_falls_short_when_the_index_does(monkeypatch):
    from verdict.research import rates, turns
    days = pd.to_datetime(["2024-01-31", "2024-02-01", "2024-02-02", "2024-02-29"])
    monkeypatch.setattr(rates, "loans", lambda index: pd.DataFrame({"futures": 0.0}, index))
    monkeypatch.setattr(rates, "IDLE", 0.0)
    parts = pd.DataFrame({"dual": 1.0, "QQQ": [1, 1, 0.8, 1], "ndx": [1, 1, 0.8, 1], "won": 1000.0}, days)
    row = turns.short_of_margin({"x": parts}).set_index("portfolio").loc["M150"]  # 75% strategy, 15% QQQ, 60% futures, 10% cash
    assert row["closes"] == 1 and row["most"] == pytest.approx(100 * (0.08 * 0.48 + 0.02) / 0.85)


def test_the_year_end_list_takes_the_small_shares_that_fell_most_and_were_known_the_evening_before(monkeypatch):
    days = pd.bdate_range("2020-11-25", "2021-01-29")
    old = days[days.year == 2020]
    eve, bought, sold = old[-4], old[-3], days[days.year == 2021][yearend.JANUARY - 1]
    # ten small shares and twelve larger ones; A and B fell most by the evening before, C only on the day of the purchase; B is a penny share
    codes = [f"{i:05d}0" for i in range(22)]
    close = pd.DataFrame(10_000.0, days, codes)
    close.loc["2020-12-10":, codes[0]] = 7_000.0
    close[codes[1]] = 950.0
    close.loc["2020-12-10":, codes[1]] = 600.0
    close.loc[bought:, codes[2]] = 3_000.0
    close.loc[sold:, codes[0]] = 7_700.0
    value = pd.Series([3e10] * 10 + [1e12] * 12, codes)
    rows = pd.concat([pd.DataFrame({"Code": code, "Name": f"회사{code}", "Market": "KOSDAQ", "Date": days, "Close": close[code], "Changes": close[code].diff().fillna(0.0), "Volume": 1_000.0, "Marcap": value[code]}) for code in codes])
    monkeypatch.setattr(yearend.marcap, "year", lambda y: rows[rows["Date"].dt.year == y])
    flat = pd.DataFrame({"dual": 1.0, "QQQ": 1.0}, days)
    monkeypatch.setattr(yearend.funding, "since_2008", lambda: flat)
    monkeypatch.setattr(yearend.goal, "kospi", lambda index: pd.Series(1.0, index))
    row = yearend.rounds(2020, 2020).iloc[0]
    assert (row["decided"], row["bought"], row["sold"]) == (eve.date(), bought.date(), sold.date())
    assert row["shares"] == 1 and row["fell"] == pytest.approx(-30) and row["list"] == pytest.approx(10)


def test_the_strongest_shares_are_bought_at_the_open_after_the_look_and_kept_while_in_the_first_ones():
    day = np.arange(8)
    price = np.column_stack([100.0 + 10 * day, 100.0 + 0 * day, 200.0 + 0 * day])  # the open; the close is 5 higher
    order = np.array([[0, 1, -1], [1, 2, -1]] * 2 + [[2, 1, -1], [1, 0, -1]] * 2)  # looked at on days 0, 2, 4 and 6 only; share 0 is out on day 4
    worth = bold.account(price, price - 1, price + 5, order, 1, 2, 0.0, 2, 0, 0)
    once = 1 / (1 + bold.COST)
    assert worth[0] == 1 and worth[1] == pytest.approx(once * 115 / 110)            # seen at the close of day 0, bought at the open of day 1
    assert worth[4] == pytest.approx(once * 145 / 110, rel=1e-3)                    # looked at after days 2: still among the first two
    sold = once * 150 / 110 * (1 - bold.COST)
    assert worth[5] == pytest.approx(sold / (1 + bold.COST) * 205 / 200, rel=1e-3)  # day 4's look: out, and the new first one in at the open of day 5


def test_a_stop_sells_at_its_price_or_at_a_lower_open():
    def after(low, following):
        opens, lows = np.array([[100.0], [100.0], [following], [100.0]]), np.array([[99.0], [99.0], [low], [99.0]])
        return bold.account(opens, lows, np.full((4, 1), 100.0), np.zeros((4, 1), int), 1, 1, 0.08, 9, 0, 0)[2] * (1 + bold.COST) / (1 - bold.COST)
    assert after(91.0, 97.0) == pytest.approx(0.92) and after(80.0, 85.0) == pytest.approx(0.85)
    assert after(93.0, 97.0) * (1 - bold.COST) == pytest.approx(1.0)


def test_the_ranking_knows_only_the_past():
    close = 100 * np.cumprod(1 + np.random.default_rng(0).normal(0, 0.02, (300, 4)), axis=0)
    changed = close.copy()
    changed[280:] *= [1, 5, 1, 1]
    seen, other = bold.best(bold.gain(close), 3), bold.best(bold.gain(changed), 3)
    assert (seen[:252] == -1).all() and (seen[252:280] == other[252:280]).all() and other[-1, 0] == 1


def test_the_odds_take_the_tax_each_year_or_at_the_end():
    steady = np.full((2, 24), np.log(1.05))
    each, late = (bold.lives(steady, 1000.0, 0.0, 3000.0, 2, late, seed=1) for late in (False, True))
    year = 1000 * 1.05 ** 12
    first = year - bold.TAX * (year - 1000 - bold.FREE)
    second = first * 1.05 ** 12
    assert each["middle"] == pytest.approx(second - bold.TAX * (second - first - bold.FREE))
    whole = 1000 * 1.05 ** 24
    assert late["middle"] == pytest.approx(whole - bold.TAX * (whole - 1000 - bold.FREE)) and late["reached"] == 0 and each["below_paid"] == 0
