"""verdict/research: borrowed money (rates.py, funding.py) and the saver (goal.py), on small invented lines whose answers a hand or a plain loop can give."""
from __future__ import annotations

import io
import json
import zipfile

import numpy as np
import pandas as pd
import pytest

from verdict.research import curve, funding, goal, rates


def frame(days, **parts) -> pd.DataFrame:
    return pd.DataFrame({name: np.broadcast_to(np.asarray(values, float), len(days)) for name, values in parts.items()}, pd.to_datetime(days))


def walk(days: int = 500, seed: int = 0) -> pd.DataFrame:
    moves = np.random.default_rng(seed).normal(0.0005, 0.02, (days, 2))
    moves[0] = 0
    return pd.DataFrame(np.cumprod(1 + moves, axis=0), pd.bdate_range("2020-01-01", periods=days), ["dual", "ndx"])


def by_hand(parts: pd.DataFrame, weights, rate: float, fee: float, call: float) -> pd.Series:
    """The account as a person would keep it: units, a loan, a trade at each month's last close, the broker two sessions after a shortfall."""
    units, loan, out, due = [w / p for w, p in zip(weights, parts.iloc[0])], sum(weights) - 1, [1.0], None
    for t in range(1, len(parts)):
        price, day = list(parts.iloc[t]), parts.index[t]
        loan *= 1 + rate * (day - parts.index[t - 1]).days / 365
        held = [u * p for u, p in zip(units, price)]
        if due == t:
            part = loan / (sum(held) * 0.97 * (1 - fee))
            units, loan, due = [u * (1 - part) for u in units], 0.0, None
            held = [h * (1 - part) for h in held]
        elif t + 1 < len(parts) and parts.index[t + 1].month != day.month:
            before = left = sum(held) - loan
            for _ in range(60):
                left = before - fee * sum(abs(w * left - h) for w, h in zip(weights, held))
            units, loan, due = [w * left / p for w, p in zip(weights, price)], (sum(weights) - 1) * left, None
            held = [w * left for w in weights]
        elif due is None and loan > 0 and sum(held) < call * loan:
            due = t + 2
        out.append(sum(held) - loan)
    return pd.Series(out, parts.index)


def test_all_in_one_part_is_that_part_and_costs_nothing_more():
    parts = walk()
    assert funding.hold(parts, (1.0, 0.0), 0.08).equity.to_numpy() == pytest.approx(parts["dual"].to_numpy(), rel=1e-12)


def test_interest_runs_over_the_weekend():
    held = funding.hold(frame(["2024-03-07", "2024-03-08", "2024-03-11"], dual=1.0), (1.5,), 0.073)  # Thursday, Friday, Monday
    owed = 0.5 * 1.0002, 0.5 * 1.0002 * 1.0006
    assert held.equity.tolist() == pytest.approx([1.0, 1.5 - owed[0], 1.5 - owed[1]], abs=1e-15)
    assert held.interest == pytest.approx(owed[1] - 0.5)
    moving = pd.Series([0.0365, 0.073, 9.0], held.equity.index)  # each day's rate is for the nights after it
    assert funding.hold(frame(moving.index, dual=1.0), (1.5,), moving).equity.iloc[-1] == pytest.approx(1.5 - 0.5 * 1.0001 * 1.0006)


def test_a_dollar_loan_feels_the_dollar_once():
    days = ["2024-03-04", "2024-03-05"]
    won = frame(days, won=[1000, 1100])["won"]
    assert funding.hold(frame(days, dual=1.0), (1.5,), 0.0, dollar=won).equity.iloc[-1] == pytest.approx(1.5 - 0.55)
    assert funding.hold(frame(days, dual=[1.0, 1.1]), (1.5,), 0.0, dollar=won).equity.iloc[-1] == pytest.approx(1.1)  # a share priced in dollars, half of it owed in dollars


def test_futures_earn_what_the_index_did_in_dollars_less_the_money_inside():
    days = ["2024-03-04", "2024-03-05"]
    won = frame(days, won=[1000, 1100])["won"]
    end = lambda index, inside: funding.hold(frame(days, dual=1.0, ndx=[1.0, index]), (0.75, 0.75), 0.0, dollar=won, futures=("ndx", inside)).equity.iloc[-1]
    assert end(1.1, 0.0) == pytest.approx(1.0)                                    # only the dollar rose
    assert end(1.21, 0.0365) == pytest.approx(1 + 0.75 * 1.1 * (0.1 - 0.0001))    # so did the index, by a tenth, for one night's money


def test_a_months_trade_pays_its_fee_once():
    held = funding.hold(frame(["2024-01-30", "2024-01-31", "2024-02-01"], dual=[1, 2, 2], ndx=1.0), (0.5, 0.5), 0.0, fee=0.001)
    assert held.equity.tolist() == pytest.approx([1.0, 1.4995, 1.4995])  # a quarter was sold and, but for the fee, bought


def test_a_gap_that_breaks_the_margin_ends_in_a_sale_under_the_close():
    days = ["2024-03-04", "2024-03-05", "2024-03-06", "2024-03-07", "2024-03-08"]
    held = funding.hold(frame(days, dual=[1, 0.65, 0.65, 0.65, 1.3]), (2.0,), 0.0, fee=0.0, call=1.4)
    left = 1.3 * (1 - 1 / (1.3 * 0.97))
    assert held.equity.tolist() == pytest.approx([1.0, 0.3, 0.3, left, 2 * left]) and held.cover == pytest.approx(1.3)
    assert [f"{d:%Y-%m-%d}" for d in held.sold] == ["2024-03-07"] and held.broke is None
    gone = funding.hold(frame(days, dual=[1, 0.4, 0.4, 0.4, 1.0]), (2.0,), 0.0, call=1.4)
    assert gone.equity.tolist() == [1, 0, 0, 0, 0] and gone.broke == pd.Timestamp("2024-03-05")


@pytest.mark.parametrize(("weights", "call"), [((0.75, 0.75), 1.4), ((1.0, 0.5), 0.0), ((2.0, 0.0), 1.7)])
def test_the_account_is_the_one_kept_by_hand(weights, call):
    parts = walk(700)
    parts.iloc[300:, 0] *= 0.72
    held = funding.hold(parts, weights, 0.08, fee=0.003, call=call)
    assert held.equity.to_numpy() == pytest.approx(by_hand(parts, weights, 0.08, 0.003, call).to_numpy(), rel=1e-11)
    assert bool(held.sold) == (call == 1.7)


def test_the_seven_known_lines_while_the_record_is_the_one_they_came_from():
    lines = curve.published("2026-12-22")
    parts = pd.DataFrame({name: lines[name].values for name in funding.PAIR})
    now = curve.measure(parts["dual"]), curve.measure(parts["ndx"])
    if [round(m["cagr"], 2) for m in now] != [21.89, 21.03]:
        pytest.skip("the published lines have changed since 2026-12-22")
    assert len(funding.reconcile(parts)) == 7


def test_a_loan_on_lines_that_only_fall_has_no_break_even():
    down = frame(pd.bdate_range("2020-01-01", periods=300), dual=0.999 ** np.arange(300), ndx=0.999 ** np.arange(300))
    found = funding.break_even(down)
    assert found[found["answer"] == "rate"]["value"].isna().all()
    up = funding.break_even(walk(seed=3))
    rate = float(up[(up["portfolio"] == "M150") & (up["answer"] == "rate")]["value"].iloc[0]) / 100
    parts = walk(seed=3)
    assert funding.hold(parts, (0.75, 0.75), rate).equity.iloc[-1] == pytest.approx(funding.hold(parts, (0.5, 0.5), 0.0).equity.iloc[-1])


def test_a_rate_counts_from_the_day_it_was_known(monkeypatch):
    dollar = {"refRates": [{"effectiveDate": "2024-03-07", "percentRate": 5.0}, {"effectiveDate": "2024-03-08", "percentRate": 4.0}]}
    kept = {"rates/effr.json": b'{"refRates": []}', "rates/sofr.json": json.dumps(dollar).encode(), "rates/bok_base_rate.html": "<td>2024</td><td>03월 11일</td><td>3.00</td><td>2023</td><td>01월 13일</td><td>3.50</td>".encode()}
    monkeypatch.setattr(rates, "_kept", kept.__getitem__)
    found = rates.loans(pd.to_datetime(["2024-03-08", "2024-03-11"]))
    assert found["won"].tolist() == pytest.approx([0.101, 0.096])
    assert found["futures"].tolist() == pytest.approx([0.055 * 365 / 360, 0.045 * 365 / 360])


def test_a_market_is_its_lead_over_bills_with_the_bills_added(monkeypatch):
    def packed(*lines) -> bytes:
        body = io.BytesIO()
        with zipfile.ZipFile(body, "w") as file:
            file.writestr("x.csv", "\n".join([",Mkt-RF,SMB,HML,RF", *lines, " Annual Factors: January-December", "  1926,   10.00,   0.00,   0.00,   3.00"]))
        return body.getvalue()
    monkeypatch.setattr(rates, "_kept", lambda name: packed("192607,   2.89,  -2.42,  -2.75,   0.22", "192608,  -2.64,  -1.44,   4.13,   0.25"))
    found = rates.market("일본 1990년부터")
    assert found["market"].tolist() == pytest.approx([0.0311, -0.0239]) and found["bills"].tolist() == pytest.approx([0.0022, 0.0025])
    for gap in ("192609,   1.00,   1.00,   1.00,   0.20", "192608, -99.99, -99.99, -99.99,   0.25"):
        monkeypatch.setattr(rates, "_kept", lambda name, gap=gap: packed("192607,   2.89,  -2.42,  -2.75,   0.22", gap))
        with pytest.raises(ValueError):
            rates.market("일본 1990년부터")


# ── The saver ───────────────────────────────────────────────────────────────

LOAN, PLAIN = (0.75, 0.75, 0.0, 0.0, 0.0), (0.5, 0.5, 0.0, 0.0, 0.0)


def world(parts: pd.DataFrame) -> pd.DataFrame:
    return parts.assign(twice=parts["ndx"], thrice=parts["ndx"], futures=parts["ndx"], won=1000.0)


def test_the_growth_that_just_reaches_the_goal():
    assert goal.needed(goal.savings()) == pytest.approx(13.5252, abs=1e-4)
    months = pd.date_range("2019-12-31", periods=25, freq="ME")
    for more, reached in ((-0.001, 0), (0.001, 20)):
        always = 1.135252 + more
        lives = goal.lives(world(frame(months, dual=always ** (np.arange(25) / 12), ndx=1.0)), goal.draws(24, 3, paths=20), (1.0, 0.0, 0.0, 0.0, 0.0), 0.0, fee=0.0)
        assert (lives[:, 1] > 0).sum() == reached and lives[:, 0] == pytest.approx(3000, rel=0.02)


@pytest.mark.parametrize("rule", ["always", "below 1.5bn"])
def test_the_saver_agrees_with_the_earlier_way_when_nothing_but_months_counts(rule):
    parts, draw = world(walk(900, seed=5)), goal.draws(40, 3, paths=200)
    tables = [goal.month_table(parts, w, 0.08, 0.0, 0.0) for w in (LOAN, PLAIN)]
    moves = [t[:, :2].sum(axis=1) + t[:, goal.CASH] - 1 for t in tables]
    plain = goal.by_month(moves[0], draw, goal.savings(), calm=None if rule == "always" else moves[1])
    fast = goal.lives(parts, draw, LOAN, 0.08, rule, fee=0.0, call=0.0)
    assert fast[:, 0] == pytest.approx(plain[:, 0]) and (fast[:, 1] == plain[:, 1]).all()
    assert (fast[:, 2] >= plain[:, 2]).all()  # daily closes see every half that months see, and more
    if rule == "always":
        grown = parts[["dual", "ndx"]].groupby(parts.index.to_period("M")).last().pct_change().dropna().to_numpy()
        taxed = goal.by_month(moves[0], draw, goal.savings(), end=1.0, yearly=funding.ABROAD, gains=(0.75 * grown[:, 0], 0.75 * grown[:, 1]))
        assert goal.lives(parts, draw, LOAN, 0.08, taxed=True, fee=0.0, call=0.0)[:, 0] == pytest.approx(taxed[:, 0])
        futures = goal.month_table(parts, (0.5, 0.0, 0.0, 0.0, 0.5), 0.0, 0.0, 0.0)  # taxed another way than funds
        assert futures[:, goal.FUTURES] == pytest.approx(0.5 * grown[:, 1]) and not futures[:, goal.FUNDS].any()


def test_a_half_is_seen_on_the_days_between_two_months_ends():
    parts = world(frame(["2023-12-29", "2024-01-15", "2024-01-31", "2024-02-15", "2024-02-29"], dual=[1, 2, 1.2, 0.96, 1.2], ndx=1.0))
    halved = goal.lives(parts, np.array([[0, 1], [1, 1], [0, 0]]), (1.0, 0.0, 0.0, 0.0, 0.0), 0.0, fee=0.0, save=np.zeros(2))[:, 2]
    assert halved.tolist() == [1, 0, 0]  # 2 in the middle of January, 0.96 in the middle of February


def test_no_more_is_borrowed_than_is_lent():
    flat = world(frame(["2023-12-29", "2024-01-31", "2024-02-29"], dual=1.0, ndx=1.0))
    paid = lambda most: goal.lives(flat, np.array([[0, 1]]), LOAN, 0.12, fee=0.0, save=np.zeros(2), most=most)[0]
    nights = np.array([33, 29]) * 0.12 / 365
    assert paid(3.0)[4] == pytest.approx(3 * nights.sum()) and paid(3.0)[0] == pytest.approx(30 - 3 * nights.sum())
    assert paid(np.inf)[4] == pytest.approx(15 * nights[0] + 15 * (1 - nights[0] / 2) * nights[1]) and paid(0.0)[4] == 0


def test_a_loan_on_the_first_day_adds_what_it_grows_by_less_its_interest():
    save, grows, loan, rate = goal.savings(120), 0.01, 100.0, 0.06
    x, draw = np.full(1, grows), np.zeros((1, 120), int)
    more = goal.by_month(x, draw, save - loan * rate / 12, owed=loan)[0, 0] - goal.by_month(x, draw, save)[0, 0]
    assert more == pytest.approx(loan * (1.01 ** 120 - 1) * (1 - rate / 12 / grows))
    parts, draw = world(walk(900, seed=5)), goal.draws(40, 3, paths=200)
    table = goal.month_table(parts, PLAIN, 0.0, 0.0, 0.0)
    save = goal.savings() - loan * rate / 12
    day_by_day = goal.lives(parts, draw, PLAIN, 0.0, fee=0.0, save=save, start=30 + loan, goal=goal.GOAL + loan)
    months = goal.by_month(table[:, :2].sum(axis=1) - 1, draw, np.tile(save, (200, 1)), owed=loan)
    assert day_by_day[:, 0] - loan == pytest.approx(months[:, 0]) and day_by_day[:, 5] - loan == pytest.approx(months[:, 5]) and (day_by_day[:, 1] == months[:, 1]).all()
    assert (months[:, 5] < 30).any() and (months[:, 5] <= months[:, 0]).all()


def test_every_crash_that_is_drawn_ends_in_a_sale():
    parts = walk(900, seed=7)
    parts.loc["2021-06-10":] *= 0.65
    parts, draw = world(parts), goal.draws(40, 3, paths=100)
    crash = list(parts.index.to_period("M").unique()).index(pd.Period("2021-06")) - 1  # the first month only gives the close before it
    lives = goal.lives(parts, draw, (1.0, 1.0, 0.0, 0.0, 0.0), 0.08)
    assert (lives[:, 3] == (draw == crash).sum(axis=1)).all() and lives[:, 3].sum() > 0


def test_the_same_lots_give_the_same_lives():
    parts = world(walk(900))
    first, again, other = (goal.lives(parts, goal.draws(40, 12, seed=s, paths=50), LOAN, 0.08, taxed=True) for s in (1, 1, 2))
    assert (first == again).all() and (first != other).any()
    every = goal.draws(40, 12)
    assert (every.min(), every.max()) == (0, 39) and (np.diff(every[:, :12], axis=1) == 1).all()  # whole years in a row, the last one too
