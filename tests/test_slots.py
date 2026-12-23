"""verdict/backtest/slots.py: who gets a slot, when it changes hands, and what that costs."""

import numpy as np
import pytest

from verdict.backtest import costs
from verdict.backtest.config import CASH_YIELD_DAILY
from verdict.backtest.slots import COOLDOWN, Panel, Policy, run

FREE = costs.Costs(0, 0, 0)


def panel(strength, close=None, opened=None, buyable=None, intact=None):
    strength = np.array(strength, dtype=float)
    close = np.full(strength.shape, 10.0) if close is None else np.array(close, dtype=float)
    return Panel(close.copy() if opened is None else np.array(opened, dtype=float), close, strength,
                 strength > 0 if buyable is None else np.array(buyable),
                 np.ones(strength.shape, bool) if intact is None else np.array(intact))


def test_costs_tax_sales_and_charge_slippage_both_ways():
    assert (costs.BASE.buy, costs.BASE.sell) == (pytest.approx(0.001), pytest.approx(0.003))
    cheap = costs.case(min(costs.FRICTIONS))
    assert cheap.buy == pytest.approx(0.0005) and cheap.sell - cheap.buy == pytest.approx(costs.SELL_TAX)


def test_spread_decides_how_far_slots_concentrate():
    p = panel([[100, 60, 20]] * 3)
    names = {spread: run(p, Policy(4, None, spread), FREE, 1) for spread in (1.0, 0.0)}
    assert names[1.0]["names"] == 2      # claims 100, 60, 50, 33: three slots for the first, one for the second
    assert names[0.0]["names"] == 1 and names[0.0]["largest"] == pytest.approx(100)
    assert run(p, Policy(4, None, 1.0, cap=1), FREE, 1)["names"] == 3  # the fourth slot stays cash


def test_a_better_share_takes_the_slot_only_past_the_margin():
    strength = [[100, 0]] + [[100, 120]] + [[100, 130]] * 3
    buyable = np.array(strength) > 0
    close = [[10, 10], [10, 10], [10, 10], [10, 20], [10, 20]]
    opened = [[10, 10], [10, 10], [10, 10], [10, 10], [10, 20]]
    one = dict(slots=1, spread=1.0, cap=1)
    p = panel(strength, close, opened, buyable)
    swapped = run(p, Policy(margin=0.25, **one), FREE, 1)
    assert swapped["trades"] == 1                                # 120 is not enough, 130 is
    assert swapped["values"][-1] == pytest.approx(2, rel=1e-3)   # bought at the open of day 3
    assert run(p, Policy(margin=None, **one), FREE, 1)["trades"] == 0


def test_a_loss_frees_the_slot_and_bars_the_share_for_a_while():
    days = COOLDOWN + 6
    close = np.full((days, 1), 9.0)
    close[:2] = 10
    result = run(panel(np.full((days, 1), 100.0), close), Policy(1, None), FREE, 1)
    assert result["trades"] == 1
    waiting = result["values"]
    assert waiting[1] == pytest.approx(0.9, rel=1e-3)
    grown = waiting[3] / waiting[2]
    assert grown == pytest.approx(1 + CASH_YIELD_DAILY)          # in cash, although it still qualifies
    assert result["invested"] < 50


def test_a_suspended_share_keeps_its_slot_and_costs_follow_each_direction():
    strength = [[100, 0], [100, 200], [100, 200], [100, 200]]
    opened = [[10, 10], [10, 10], [np.nan, 10], [10, 10]]
    result = run(panel(strength, None, opened), Policy(1, 0.25, 1.0, 1), costs.BASE, 1)
    assert result["trades"] == 1                                  # sold on the second try
    expected = (1 - costs.BASE.buy) * (1 - costs.BASE.sell) * (1 - costs.BASE.buy)
    assert result["values"][-1] == pytest.approx(expected, rel=3e-4)


def test_later_days_do_not_change_earlier_values():
    rng = np.random.default_rng(5)
    close = 100 * np.exp(rng.normal(0, 0.03, (80, 6)).cumsum(axis=0))
    strength = rng.uniform(10, 200, (80, 6))
    whole = run(panel(strength, close), Policy(3), costs.BASE, 1)["values"]
    part = run(panel(strength[:50], close[:50]), Policy(3), costs.BASE, 1)["values"]
    np.testing.assert_allclose(whole[: len(part)], part)
