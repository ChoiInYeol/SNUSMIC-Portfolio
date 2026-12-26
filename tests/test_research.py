"""verdict/research: what the two studies share. A line says what it is, and the conditions stay as they were written."""
from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd
import pytest

from verdict.research import command, curve, manifest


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
