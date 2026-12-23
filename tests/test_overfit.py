"""verdict/backtest/overfit.py: a lucky spike must look different from a plateau, and the past must not see the future."""

import numpy as np
import pandas as pd
import pytest

from verdict.backtest import overfit

DAYS = pd.bdate_range("2018-01-01", periods=1300)


def noise(columns, seed=1, drift=0.0003):
    return np.random.default_rng(seed).normal(drift, 0.01, (len(DAYS) - 1, columns))


def test_neighbours_are_one_step_on_one_axis():
    assert sorted(overfit.neighbours((3, 2), (0, 1))) == [(0, 0), (1, 1)]
    assert len(overfit.neighbours((3, 3, 3), (1, 1, 1))) == 6


def test_smoothing_prefers_a_plateau_to_a_spike():
    score = np.zeros((1, 9))
    score[0, 1] = 1.2
    score[0, 5:8] = 1
    assert int(score.argmax()) == 1 and int(overfit.smooth(score).argmax()) == 6


def test_pbo_is_low_for_a_real_edge_and_near_half_for_noise():
    index = noise(1, 9)[:, 0]
    luck = np.mean([overfit.pbo(noise(40, seed), index, 8)["below_median"] for seed in range(12)])
    assert 30 < luck < 70
    edge = noise(40)
    edge[:, 7] += 0.002
    result = overfit.pbo(edge, index, 8)
    assert result["below_median"] < 5 and result["below_index"] < 5 and result["splits"] == 70


def test_a_years_choice_does_not_see_that_year():
    returns, days = noise(6), DAYS[1:]
    before = overfit.walk_forward(returns, days, returns[:, 0], (6,), 0)
    changed = returns.copy()
    changed[days.year == 2021, 5] += 0.02
    after = overfit.walk_forward(changed, days, returns[:, 0], (6,), 0)
    at = before["years"].index(2021)
    assert before["picked"]["peak"][: at + 1] == after["picked"]["peak"][: at + 1]
    assert after["picked"]["peak"][at + 1] == 5


def test_bootstrap_is_zero_against_itself_and_finds_a_steady_gap():
    index = noise(1)[:, 0]
    assert overfit.bootstrap(index, index, 5) == {"gap": 0, "low": 0, "high": 0}
    result = overfit.bootstrap(index + 0.0004, index, 5)
    assert 0 < result["low"] < result["gap"] < result["high"]


def test_study_reads_settings_in_c_order_and_matches_plain_growth():
    returns = np.full((len(DAYS) - 1, 6), 0.0001) * np.arange(6) + noise(1) * 1e-3
    result = overfit.study(returns, DAYS, noise(1, 2)[:, 0] * 0, (2, 3), (1, 1))
    years = (DAYS[-1] - DAYS[0]).days / 365.25
    assert result["cagr"] == pytest.approx(100 * (np.prod(1 + returns[:, 4]) ** (1 / years) - 1))
    assert result["best_at"] == [1, 2] and result["maps"][0]["base"][1][1] == pytest.approx(result["cagr"])
    assert overfit.drawdown(np.array([[0.1], [-0.5], [0.2]]))[0] == pytest.approx(-50)
