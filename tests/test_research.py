"""verdict/research: the bold options and the small shares at the year's end, on invented prices whose answers a hand can give."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from verdict.research import bold, command, yearend


def test_every_word_of_the_command_leads_to_a_part():
    named = {text.split()[4] for text in command.__doc__.splitlines() if text.strip().startswith("uv run va research")}
    assert named == set(command.DO)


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
    monkeypatch.setattr(yearend, "load_kospi_total_return", lambda: pd.Series(np.linspace(1.0, 1.5, len(days)), days))
    row = yearend.rounds(2020, 2020).iloc[0]
    assert (row["decided"], row["bought"], row["sold"]) == (eve.date(), bought.date(), sold.date())
    assert row["shares"] == 1 and row["fell"] == pytest.approx(-30) and row["list"] == pytest.approx(10) and row["kospi"] > 0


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


def test_the_strategies_of_the_site_stand_beside_the_options_as_its_pages_show_them(tmp_path, monkeypatch):
    kept = tmp_path / "nav.json"
    kept.write_text(json.dumps({"dates": ["2020-01-01", "2020-01-31", "2020-02-28"], "strategies": {"top3": [100, 110, 121], "dual": [100, 90, 99]}, "benchmarks": {}}), encoding="utf-8")
    monkeypatch.setattr(bold.lake, "GOLD_NAV", kept)
    found = bold.followed()
    assert list(found) == ["미국 상승률 상위 3종목", "듀얼 모멘텀"]
    assert np.exp(bold.months(found["듀얼 모멘텀"])[0]) == pytest.approx([0.9, 1.1])
