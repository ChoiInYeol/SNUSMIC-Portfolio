"""verdict/factory: formulas that cannot see ahead, a file that says everything, one engine that trades as written."""

import itertools
from dataclasses import fields, replace

import numba
import numpy as np
import pandas as pd
import pytest

from verdict.backtest import costs
from verdict.factory import expr, graph, panel, spec, study, sweep, windows
from verdict.factory.engine import engine
from verdict.site.factory import factory_page, growth_page

RNG = np.random.default_rng(3)


@pytest.fixture
def formulas():
    close = 100 * np.exp(RNG.normal(0, 0.02, (300, 6)).cumsum(axis=0))
    fields = {"close": close, "high": close * 1.01, "low": close * 0.99, "index": close.mean(axis=1, keepdims=True)}
    return expr.Formulas(fields, np.ones(close.shape, bool))


def test_windows_match_pandas_and_wait_for_enough_days(formulas):
    close = pd.DataFrame(formulas.fields["close"])
    for text, wanted in (("mean(close, 20)", close.rolling(20).mean()), ("std(close, 20)", close.rolling(20).std()), ("max(close, 20)", close.rolling(20).max()),
                         ("min(close, 20)", close.rolling(20).min()), ("change(close, 20)", close / close.shift(20) - 1),
                         ("corr(close, high, 20)", close.rolling(20).corr(close * 1.01))):
        np.testing.assert_allclose(formulas(text), wanted.to_numpy(), rtol=1e-6, atol=1e-6, err_msg=text)
    ranks = formulas("rank(close)")
    assert ranks.min() == 0 and ranks.max() == 1


@pytest.mark.parametrize("text", ["rank(change(close, 20))", "rsi(14)", "atr(20) / close", "macd(12, 26, 9)", "zscore(mean(close, 10)) - ema(close, 5)",
                                  "where(close > mean(close, 50), 1, 0) + index / delay(index, 5)"])
def test_no_formula_changes_when_later_days_do(formulas, text):
    before = formulas(text)[:200]
    later = {k: np.concatenate([v[:200], v[200:] * 3]) for k, v in formulas.fields.items()}
    np.testing.assert_array_equal(before, expr.Formulas(later, formulas.inside)(text)[:200])


@pytest.mark.parametrize("text", ["delay(close, -1)", "delay(close, 0)", "mean(close, 2.5)", "close[1]", "__import__('os')", "close.sum()", "nothing + 1", "close > 'a'", "mean(close, 5) &"])
def test_what_is_not_a_formula_is_refused(formulas, text):
    with pytest.raises(expr.FormulaError):
        formulas(text)


def trade(score, close, opened=None, days=None, **change):
    close = np.array(close, float)
    shape = close.shape
    rule = {"hold": 1, "size": 1.0, "keep": 1, "reweight": False, "refill": False, "stop": 0.0, "trail": 0.0, "longest": 0, "cooldown": 0} | change
    return engine()(close if opened is None else np.array(opened, float), close, np.array(score, float), np.zeros(shape, bool), rule.get("dead", np.zeros(shape, bool)),
                    np.full(shape, rule.get("atr", 1.0)), np.full(shape, np.nan), np.ones(shape[0], bool) if days is None else np.array(days),
                    np.array(rule.get("on", np.ones(shape[0])), float), np.zeros(shape[0]), rule["hold"], rule["size"], rule["keep"], rule["reweight"], rule["refill"],
                    rule["stop"], rule["trail"], rule["longest"], rule["cooldown"], costs.BASE.buy, costs.BASE.sell, 0.0, 1)


def test_a_close_decides_and_the_next_open_trades():
    values, count, _, _ = trade([[1, 0], [0, 1], [0, 1], [0, 1]], [[10, 10], [10, 10], [10, 20], [10, 20]], [[10, 10], [10, 10], [10, 10], [10, 20]])
    first = 1 / (1 + costs.BASE.buy)
    assert values[0] == pytest.approx(first)
    # The second share leads from day 1; it is bought at the open of day 2, before it doubles.
    assert values[1] == pytest.approx(first * (1 - costs.BASE.sell) / (1 + costs.BASE.buy) * 2, rel=1e-3)
    assert count.tolist() == [1, 1, 1]


def test_a_purchase_waits_for_the_next_open_and_gives_up_after_a_while():
    """The day after a month end can be a holiday in one market only."""
    shut = float("nan")
    once = [True] + [False] * 7
    _, count, _, _ = trade(np.ones((8, 1)), np.full((8, 1), 10.0), [[10], [shut], [shut]] + [[10]] * 5, once)
    assert count.tolist() == [0, 0, 1, 1, 1, 1, 1]
    _, count, _, _ = trade(np.ones((8, 1)), np.full((8, 1), 10.0), [[10]] + [[shut]] * 5 + [[10]] * 2, once)
    assert count.sum() == 0
    _, count, _, _ = trade(np.ones((8, 1)), np.full((8, 1), 10.0), [[10], [shut], [shut]] + [[10]] * 5, once, on=[1, 0, 0, 0, 0, 0, 0, 0])
    assert count.sum() == 0  # the market turned before it could be bought


def test_equal_parts_again_only_when_a_share_is_changed():
    """Two shares of three, half of the money each. The first triples while nothing changes, and doubles at the end."""
    close = [[10, 10, 10], [10, 10, 10], [30, 10, 10], [30, 10, 10], [30, 10, 10], [30, 10, 10], [60, 10, 10]]

    def ends(score):
        return [trade(score, close, hold=2, size=0.5, keep=2, reweight=again)[0][-1] for again in (0, 1, 2)]
    never, always, changes = ends([[3, 2, 1]] * 7)
    assert changes == never == pytest.approx(0.5 * 6 + 0.5, rel=2e-3) and always == pytest.approx(2 * (0.5 * 2 + 0.5), rel=3e-3)
    never, always, changes = ends([[3, 2, 1]] * 4 + [[3, 1, 2]] * 3)  # on day 4 the third takes the place of the second
    assert never == pytest.approx(3.5, rel=5e-3) and changes == pytest.approx(3.0, rel=5e-3) and always == pytest.approx(3.0, rel=5e-3)


def test_the_trailing_stop_only_rises():
    """Wider swings later must not lower it."""
    days = 6
    close = [[10.0]] * 2 + [[20.0], [17.0], [17.0], [17.0]]
    atr = np.array([[1.0]] * 3 + [[5.0]] * 3)
    shape = (days, 1)
    out = engine()(np.array(close), np.array(close), np.ones(shape), np.zeros(shape, bool), np.zeros(shape, bool), atr, np.full(shape, np.nan), np.array([True] + [False] * 5),
                   np.ones(days), np.zeros(days), 1, 1.0, 1, False, False, 0.0, 2.0, 0, 0, 0.0, 0.0, 0.0, 1)
    assert out[1].tolist() == [1, 1, 1, 0, 0]  # stop at 18 when it closed at 20; 17 sells at the next open


def test_shares_are_left_when_the_market_turns_and_a_dead_one_is_sold():
    _, count, _, _ = trade(np.ones((5, 1)), np.full((5, 1), 10.0), on=[1, 1, 0, 0, 1])
    assert count.tolist() == [1, 1, 0, 0]
    dead = np.zeros((5, 1), bool)
    dead[2:] = True
    _, count, _, _ = trade(np.ones((5, 1)), np.full((5, 1), 10.0), dead=dead)
    assert count.tolist() == [1, 1, 0, 0]


def write(tmp_path, text):
    path = tmp_path / "x.toml"
    path.write_text('name = "x"\nsource = "y"\nuniverse = "KOSPI200"\n' + text, encoding="utf-8")
    return str(path)


def test_switches_parameters_and_values_are_put_in_place(tmp_path):
    s = spec.load(write(tmp_path, '''[params]
past = 252
skip = 0
[signal]
score = "change(delay(close, 21), $past - 21) + $skip"
[filters]
trend = "close > mean(close, 200)"
[market]
on = "index > mean(index, 200)"
[portfolio]
hold = 20
[search]
past = [0, 126, 252]
skip = [0, 1]
"filters.trend" = [true, false]
"market.on" = [false, "index > mean(index, 200)"]
"portfolio.hold" = [10, 20]
[limits]
some = ["past", "skip"]
'''))
    assert s.base() == (2, 0, 0, 1, 1)
    plan = s.plan((1, 0, 1, 0, 0))
    assert (plan.score, plan.filters, plan.market, plan.hold) == ("change(delay(close, 21), 105) + 0", (), None, 10)
    assert len(s.grid()) == (3 * 2 - 1) * 2 ** 3 and all(at[:2] != (0, 0) for at in s.grid())  # not both at 0


@pytest.mark.parametrize("text", ['[signal]\nscore = "close"\n[exit]\nstopp = 0.1', '[signal]\nscore = "$n"', '[signal]\nscore = "close"\n[params]\nn = 5\n[search]\nn = [1, 2]',
                                  '[signal]\nscore = "close"\n[portfolio]\nparked = "gold"', '[signal]\nscore = "close"\n[limits]\nnames = 3',
                                  '[signal]\nscore = "$n"\n[params]\nn = 1\n[search]\nn = [0, 1]\n[limits]\nsome = ["m"]'])
def test_a_slip_in_the_file_is_an_error(tmp_path, text):
    with pytest.raises(spec.SpecError):
        spec.load(write(tmp_path, text)).grid()


def test_the_ways_to_make_parts_equal_again(tmp_path):
    def way(text):
        return spec.load(write(tmp_path, f'rebalance = "weekly"\n[signal]\nscore = "close"\n[portfolio]\n{text}')).plan().reweight
    assert [way(""), way("reweight = true"), way("reweight = false"), way('reweight = "changes"')] == [1, 1, 0, 2]
    with pytest.raises(spec.SpecError):
        way('reweight = "sometimes"')


def test_every_strategy_file_can_be_read():
    keys = [s.key for s in spec.every()]
    assert {"report-follow", "report-rs", "index-trend", "momentum-12-1"} <= set(keys)
    for s in spec.every():
        s.base()
        for at in ([0] * len(s.axes), [len(v) - 1 for v in s.axes.values()]):
            s.plan(tuple(at))


@pytest.fixture
def small(monkeypatch):
    """A list where one share always leads."""
    days = pd.bdate_range("2020-01-01", periods=900)
    drift = np.linspace(-0.001, 0.002, 30)
    close = 100 * np.exp((RNG.normal(0, 0.01, (900, 30)) + drift).cumsum(axis=0))
    level = close.mean(axis=1)
    p = panel.Panel("T", days, [f"KR_{i}" for i in range(30)], {"close": close, "high": close, "low": close, "index": level[:, None]}, np.ones(close.shape, bool), close, close,
                    np.zeros(close.shape, bool), level, {"cash": np.zeros(900)}, 260)
    monkeypatch.setattr(panel, "load", lambda name: p)
    caches = (study.formulas, study.ends, sweep._order)
    for cached in caches:
        cached.cache_clear()
    yield p
    for cached in caches:
        cached.cache_clear()


def test_a_sweep_gives_what_one_run_gives(small, tmp_path, monkeypatch):
    s = spec.load(write(tmp_path, '''rebalance = "monthly"
[params]
fast = 1
slow = 0
out = "never"
[words]
never = "close < 0"
fall = "close < mean(close, 50)"
[signal]
score = "$fast * change(close, 20) + $slow * change(close, 120)"
[exit]
when = "$out"
stop = 0.05
[portfolio]
hold = 5
weight = "equal"
[search]
fast = [0, 1]
slow = [0, 1]
out = ["never", "fall"]
rebalance = ["monthly", "quarterly"]
"portfolio.hold" = [3, 5]
"market.on" = [false, "index > mean(index, 100)"]
"portfolio.weight" = ["equal", "1 / std(change(close, 1), 60)"]
"exit.trail" = [false, 4.0]
"exit.refill" = [false, true]
"filters.quiet" = [false, "rank(std(change(close, 1), 60)) < 0.6"]
[limits]
some = ["fast", "slow"]
'''))
    grid = s.grid()
    assert len(grid) == 3 * 2 ** 8  # both signals off is not a strategy
    monkeypatch.setattr(sweep, "FOLDER", tmp_path)
    found, last = sweep.kept(s), sweep.month_ends(small.days[small.first:])
    np.testing.assert_array_equal(found["monthly"], np.array([study.run(s.plan(at))["values"][last] for at in grid], np.float32))
    np.testing.assert_array_equal(found["settings"], grid)
    monkeypatch.setattr(sweep, "run", lambda spec, say: pytest.fail("computed anew"))
    renamed, other = (spec.Spec(s.key, {**s.doc, **change}) for change in ({"name": "z"}, {"params": {**s.doc["params"], "fast": 2}}))
    np.testing.assert_array_equal(sweep.kept(renamed)["monthly"], found["monthly"])
    with pytest.raises(pytest.fail.Exception):
        sweep.kept(other)
    monkeypatch.setattr(panel, "load", lambda name: replace(small, id="other prices"))
    with pytest.raises(pytest.fail.Exception):
        sweep.kept(s)


def test_a_sweep_knows_every_choice_but_one_and_refuses_that(tmp_path):
    known = {"universe", "score", "filters", "rebalance", "market", "check", "hold", "size", "keep", "weight", "parked", "reweight", "stop", "trail", "atr", "when", "longest", "refill", "cooldown"}
    assert {f.name for f in fields(spec.Plan)} - known == {"after"}  # a new choice is written into verdict/factory/sweep.py, or refused there
    for text in ('after = [0, 5]\n[signal]\nscore = "close"', '[signal]\nscore = "close"\n[portfolio]\nreweight = "changes"'):
        with pytest.raises(spec.SpecError):
            sweep.run(spec.load(write(tmp_path, text + '\n[search]\n"portfolio.hold" = [20, 30]')))


def test_a_month_counts_once_it_is_over():
    days = pd.bdate_range("2026-10-28", "2026-12-30")
    assert [f"{d:%m-%d}" for d in days[sweep.month_ends(days)]] == ["10-30", "11-30", "12-30"]  # Seoul's last session of the year
    assert [f"{d:%m-%d}" for d in days[sweep.month_ends(days[days < "2026-12-23"])]] == ["10-30", "11-30"]


@pytest.mark.parametrize("seed", range(6))
def test_the_sweep_trades_as_the_engine_does_to_the_last_bit(seed):
    """Two markets with their own holidays, halts, shares not listed yet or delisted, ties, filters, and every way to hold and to sell."""
    rng = np.random.default_rng(seed)
    days, shares, first = 260, 24, 20
    close = 50 * np.exp(rng.normal(0, 0.03, (days, shares)).cumsum(axis=0))
    opened = close * np.exp(rng.normal(0, 0.01, close.shape))
    for own in (slice(0, 12), slice(12, 24)):
        shut = np.flatnonzero(rng.random(days) < 0.06)
        opened[shut, own] = np.nan
    opened[rng.random(close.shape) < 0.03] = np.nan
    for t in range(20, days, 42):
        opened[t:t + 8, rng.permutation(shares)[:12]] = np.nan  # longer than a purchase waits, from a day that decides
    dead = np.zeros(close.shape, bool)
    for i, end in ((3, 90), (15, 140), (20, 200)):
        dead[end:, i], close[end:, i] = True, close[end - 1, i]
        opened[end:, i] = close[end:, i]
    close[:60, 7], opened[:60, 7], close[:21, 8] = np.nan, np.nan, np.nan
    score = np.where(rng.random(close.shape) < 0.85, rng.normal(size=close.shape).round(1), np.nan)
    score[~np.isfinite(close)] = np.nan
    close[rng.random(close.shape) < 0.02] = np.nan
    tests, leave = rng.random((2, *close.shape)) < 0.8, rng.random(close.shape) < 0.02
    atr, raw = np.where(rng.random(close.shape) < 0.9, close * 0.03, np.nan), np.where(rng.random(close.shape) < 0.8, rng.random(close.shape), np.nan)
    raw[rng.random(close.shape) < 0.1] = 0
    rebalance, parked = np.arange(days) % 21 == 20, rng.normal(0, 0.005, days)
    order, ranked = sweep._sorter()(score, np.ones(days, bool))
    simulate = numba.njit(sweep._simulate)
    for _ in range(60):
        hold, pick = int(rng.integers(1, 9)), lambda *values: values[rng.integers(len(values))]
        filters = np.array(pick([-1, -1], [0, -1], [0, 1]))
        on = pick(np.ones(days), np.repeat(rng.random(days // 20) < 0.7, 20).astype(float), np.repeat(rng.choice([0, 0.5, 1.0], days // 5), 5))
        rule = (pick(np.ones(days, bool), rebalance), on, parked, hold, pick(1 / hold, 0.5 / hold), pick(hold, 2 * hold), pick(True, False), pick(True, False),
                pick(0.0, 0.05), pick(0.0, 2.0), pick(0, 15), pick(0, 10), costs.BASE.buy, costs.BASE.sell, pick(0.0, costs.BASE.park), first)
        weight = pick(raw, np.full(close.shape, np.nan))
        allowed = np.where(np.all([tests[q] for q in filters if q >= 0] or [np.ones(close.shape, bool)], axis=0), score, np.nan)
        wanted = engine()(opened, close, allowed, leave, dead, atr, weight, *rule)
        found = simulate(opened, close, order, ranked, tests, filters, leave, dead, atr, weight, *rule)
        assert wanted[1].max() > 0
        for a, b in zip(wanted, found):
            np.testing.assert_array_equal(a, b)


def test_a_panel_ends_where_the_prices_do_and_knows_its_own_numbers(small, tmp_path, monkeypatch):
    traded = np.ones((900, 30))
    traded[-1, 5:20] = traded[-2, :3] = 0  # half of one market is missing on the last day, a few halts the day before
    p = replace(small, shares=[f"{'KR' if i < 20 else 'US'}_{i}" for i in range(30)], fields={**small.fields, "volume": traded})
    assert len(panel._complete(p).days) == 899 == len(panel._complete(p).fields["close"]) == len(panel._complete(p).parked["cash"])
    assert len(panel._complete(replace(p, fields={**p.fields, "volume": np.ones((900, 30))})).days) == 900
    monkeypatch.undo()
    monkeypatch.setattr(panel, "FOLDER", tmp_path)
    monkeypatch.setattr(panel, "_index_list", lambda name: p)
    read = panel.load.__wrapped__
    panel.build("KOSPI200")
    name = read("KOSPI200").id
    (tmp_path / "KOSPI200" / "field.gone.npy").write_bytes(b"left by older code")
    panel.build("KOSPI200")
    assert read("KOSPI200").id == name and len(name) == 12  # the same numbers, the same name
    p.fields["close"][400, 3] *= 1.0001
    panel.build("KOSPI200")
    assert read("KOSPI200").id != name
    np.save(tmp_path / "KOSPI200" / "bench.npy", small.bench[:899] * 2)  # a build that stopped half way
    with pytest.raises(ValueError):
        read("KOSPI200")
    panel.build("KOSPI200")
    monkeypatch.setattr(panel, "VERSION", panel.VERSION + 1)
    with pytest.raises(ValueError):
        read("KOSPI200")


def test_a_target_is_reached_from_the_report_on_and_a_new_report_starts_again(monkeypatch):
    days = pd.bdate_range("2020-01-01", periods=8)
    rows = pd.DataFrame({"share": "KR_1", "day": [pd.Timestamp("2015-01-01"), days[1], days[5]], "stated_upside_pct": [900.0, 20.0, 50.0], "target_price": [1.0, 12.0, 18.0], "school": ["a", "a", "b"]})
    monkeypatch.setattr(panel, "buy_reports", lambda: rows)
    close = np.array([13.0, 10, 12, 11, 11, 12, 13, 18])[:, None]
    f = panel._report_fields(days, ["KR_1"], close)
    assert f["reached"][:, 0].tolist() == [False, False, True, True, True, False, False, True]
    assert np.isnan(f["report_age"][0, 0]) and f["report_age"][1:, 0].tolist() == [0, 1, 2, 3, 0, 1, 2]  # the report of 2015 is not one of the first day
    assert f["report_close"][[1, 4, 5], 0].tolist() == [10, 10, 12] and f["target_before"][5, 0] == 12 and np.isnan(f["target_before"][4, 0])
    assert f["report_clubs"][:, 0].tolist() == [0, 1, 1, 1, 1, 2, 2, 2]


def test_every_setting_climbs_one_choice_at_a_time_to_the_top_of_its_family(tmp_path):
    s = spec.load(write(tmp_path, '[params]\na = 1\nb = "x"\n[words]\nx = "1"\ny = "2"\nz = "3"\n[signal]\nscore = "$a * close + $b"\n[search]\na = [1, 2, 3, 4, 5]\nb = ["x", "y", "z"]'))
    grid = s.grid()
    values = np.array([-abs(a - 3) - 2.0 * (b != 1) for a, b in grid])  # one peak, at a = 4 and b = "y"
    places = np.ravel_multi_index(np.array(grid).T, (5, 3))
    tree = graph.climb(s, values, places)
    top = grid.index((3, 1))
    assert (tree["root"] == top).all() and tree["parent"][top] == top and tree["depth"][top] == 0
    for k, up in enumerate(tree["parent"]):
        if k != top:
            assert sum(x != y for x, y in zip(grid[k], grid[up])) == 1 and tree["region"][up] > tree["region"][k] and tree["depth"][k] == tree["depth"][up] + 1
    near = [k for k, (a, b) in enumerate(grid) if (abs(a - 3) <= 1 and b == 1) or a == 3]
    assert tree["region"][top] == pytest.approx(values[near].mean())
    assert graph.below(tree["parent"], tree["depth"])[top] == len(grid)
    marked = grid.index((0, 0))
    shown = graph.draw(s, places, values, [marked], dots=6)
    assert len(shown) == 6 and {marked, top} <= set(shown) and all(tree["parent"][k] in shown for k in shown)  # every dot has its way up


def test_a_followed_file_is_placed_on_the_conditions_of_a_sweep(tmp_path):
    s = spec.load(write(tmp_path, '''[params]
rs = 1
[signal]
score = "$rs * close"
[filters]
above = "close > mean(close, 50)"
[market]
on = "index > mean(index, 200)"
[portfolio]
hold = 20
keep = 1.0
[exit]
when = "close < 1"
[search]
rs = [0, 1]
"filters.above" = [false, true]
"market.on" = [false, "index > mean(index, 100)", "index > mean(index, 200)"]
"portfolio.hold" = [10, 20, 30]
"portfolio.keep" = [1.0, 2.0]
"exit.when" = [false, true]
'''))
    other = spec.Spec("o", {"name": "o", "source": "", "universe": "KOSPI200", "signal": {"score": "close"}, "filters": {"above": "close > mean(close, 50)"},
                            "market": {"on": "index > mean(index, 100)"}, "portfolio": {"hold": 28, "keep": 1.9}})
    before = repr(other.doc)
    assert graph.nearest(s, other) == (1, 1, 1, 2, 1, 0)  # its market test, the closest numbers, no early sale; the rest as this file has it
    assert repr(other.doc) == before  # reading a file leaves it as it is


# ── Sliding windows ──────────────────────────────────────────────────────────

SIZES = (2, 3, 4)


def made_up(seed=0, planted=0.0):
    """Every setting of three conditions from 2008-01 to 2018-11, and a state for each month. The last value of the second condition is
    better by `planted` a month; everything else is chance."""
    rng, days = np.random.default_rng(seed), pd.date_range("2008-01-31", "2018-11-30", freq="ME")
    settings = np.array(list(itertools.product(*map(range, SIZES))), np.int8)
    gaps = rng.normal(0, 0.02, (len(settings), len(days))) + rng.normal(0, 0.02, len(days)) + planted * (settings[:, 1:2] == 2)
    return windows.Table(SIZES, settings, gaps.astype(np.float32), np.zeros(len(days)), days), rng.integers(0, 4, len(days))


def walked(t, state):
    return windows.walk(t, windows.worth(t), state)


def first_of(t, year):
    return int(np.flatnonzero(t.months.year == year)[0])


def test_a_choice_is_made_of_the_months_before_it():
    t, state = made_up()
    start, held = walked(t, state)
    assert t.months[start] == pd.Period("2013-01") and set(held) == {"five", "three", "all", "alike", "top"}
    for year in (2013, 2015, 2018):
        cut = first_of(t, year)
        again = walked(replace(t, gaps=np.concatenate([t.gaps[:, :cut], made_up(seed=year)[0].gaps[:, cut:]], axis=1)), state)[1]
        for name, rows in held.items():  # the year itself is held as before, whatever it or a later one brought
            until = (cut + 1 if name == "alike" else cut + 12) - start
            np.testing.assert_array_equal(rows[:until], again[name][:until], err_msg=name)
        assert year == 2018 or any((rows != again[name]).any() for name, rows in held.items())


def test_a_window_looks_back_as_far_as_it_says():
    t, state = made_up()
    start, held = walked(t, state)
    old = t.gaps.copy()
    old[:, :36] = made_up(seed=9)[0].gaps[:, :36]
    again, of_2016 = walked(replace(t, gaps=old), state)[1], first_of(t, 2016) - start
    for name in ("five", "three", "top"):  # 2008 to 2010 are out of sight from 2016 on
        np.testing.assert_array_equal(held[name][of_2016:], again[name][of_2016:])
    assert (held["five"][:of_2016] != again["five"][:of_2016]).any()


def test_a_forbidden_choice_gives_way_to_the_closest_one():
    t, _ = made_up(planted=0.01)
    means, past = windows.worth(t), slice(60)
    np.testing.assert_allclose(means[2 + 1], t.gaps[t.settings[:, 1] == 1].mean(axis=0), atol=1e-7)  # the second value of the second condition
    parts = np.split(means[:, past].mean(axis=1), np.cumsum(SIZES)[:-1])
    total = np.array([sum(part[i] for part, i in zip(parts, at)) for at in t.settings])
    best = windows.choose(t, means, past)
    assert best == total.argmax() and t.settings[best].tolist() == [part.argmax() for part in parts]
    left = np.delete(np.arange(len(t.settings)), best)
    without = replace(t, settings=t.settings[left], gaps=t.gaps[left])
    assert without.row(t.settings[best]) is None and [without.row(at) for at in without.settings] == list(range(len(left)))
    assert windows.choose(without, means, past) == total[left].argmax()


def test_the_record_is_the_looked_at_months_and_pays_for_every_change():
    t, state = made_up()
    start, held = walked(t, state)
    for rows in held.values():
        own = windows.record(t, rows)
        assert len(own) == len(t.months) - start == 71
        changed = [False, *(rows[1:] != rows[:-1])]
        np.testing.assert_allclose(own, [t.gaps[row, start + k] + np.log(1 - 0.004) * c for k, (row, c) in enumerate(zip(rows, changed))], atol=1e-9)
    np.testing.assert_allclose(windows.mixed(t), np.log(np.exp(t.gaps.astype(float)).mean(axis=0)), rtol=0, atol=1e-6)


def test_a_market_is_known_before_the_month_begins():
    days = pd.bdate_range("2007-03-27", "2013-12-31")
    close = pd.Series(100 * np.exp(np.random.default_rng(1).normal(0, 0.012, len(days)).cumsum()), days)
    months = pd.period_range("2008-01", "2013-12", freq="M")
    state = windows.states(close, months)
    assert set(state) == {0, 1, 2, 3}
    for k in (0, 20, 50):
        later = close.where(close.index < months[k].start_time, close[::-1].to_numpy())
        np.testing.assert_array_equal(windows.states(later, months)[:k + 1], state[:k + 1])
    # Up for two years, then down for one: the side changes once, and is new for 63 sessions.
    line = pd.Series(np.concatenate([np.linspace(100, 200, 520), np.linspace(199, 100, 260)]), pd.bdate_range("2010-01-01", periods=780))
    names = [windows.STATES[s] for s in windows.states(line, pd.period_range("2011-06", "2012-12", freq="M"))]
    assert [name for name, _ in itertools.groupby(names)] == ["up", "turned_down", "down"] and names.count("turned_down") == 3
    with pytest.raises(ValueError):
        windows.states(line, pd.period_range("2010-01", "2010-12", freq="M"))


def test_a_planted_signal_is_found_and_noise_is_not():
    t, state = made_up(planted=0.01)
    start, held = walked(t, state)
    assert all((t.settings[held[name], 1] == 2).all() for name in ("five", "three", "all", "alike"))
    for name in ("five", "three", "all"):  # `alike` finds it as well, but pays nearly every month for changing the two conditions that mean nothing
        assert windows.told(windows.record(t, held[name]), windows.mixed(t)[start:], t.months[start:], state[start:])["sure"]
    lead = {name: [] for name in held}
    for seed in range(40):  # nothing to find: what is chosen does no better than everything, before the costs of changing
        t, state = made_up(seed)
        start, held = walked(t, state)
        for name, rows in held.items():
            lead[name].append((t.gaps[rows, np.arange(start, len(t.months))] - t.gaps[:, start:].mean(axis=0)).mean())
    for name, own in lead.items():
        assert abs(np.mean(own)) < 2.5 * np.std(own, ddof=1) / np.sqrt(len(own)), name


def test_a_value_is_compared_with_doing_without_with_the_other_one_or_with_all(tmp_path):
    t, state = made_up(planted=0.01)
    s = spec.load(write(tmp_path, '''[signal]
score = "close"
[filters]
near = "close > 1"
[portfolio]
parked = "cash"
hold = 10
[search]
"portfolio.parked" = ["cash", "allweather"]
"filters.near" = [false, "close > 1", "close > 2"]
"portfolio.hold" = [10, 20, 30, 40]
'''))
    means = windows.worth(t)
    found = windows.effects(s, means, t, state)
    assert [(e["value"], e["against"]) for e in found] == [("allweather", "cash"), ("close > 1", False), ("close > 2", False), (10, None), (20, None), (30, None), (40, None)]
    pace = lambda line: 100 * np.expm1(12 * line.mean())  # noqa: E731
    beside = [means[0], means[2], means[2], *[means[5:].mean(axis=0)] * 4]
    assert [e["gap"] for e in found] == pytest.approx([pace(own) - pace(other) for own, other in zip(means[[1, 3, 4, 5, 6, 7, 8]], beside)])
    assert found[2]["gap"] > 8 and found[2]["sure"]  # the planted one
    assert found[2]["most"]["rest"] > 6 and min(e["most"]["rest"] * np.sign(e["gap"]) - abs(e["gap"]) for e in found) < 0  # the best year is left out, and helps no more


def test_a_file_is_told_by_its_own_returns_and_its_months_without_shares(small, tmp_path, monkeypatch):
    monkeypatch.setattr(windows, "EARLIER", {})
    months = pd.period_range("2021-01", "2023-05", freq="M")
    always, never = (spec.load(write(tmp_path, f'[signal]\nscore = "change(close, 20)"\n[portfolio]\nhold = 5\n[market]\non = "index {sign} 0"')) for sign in "><")
    own = windows.written(always, months)
    values = pd.Series(study.run(always.plan())["values"], small.days[small.first:]).groupby(lambda day: day.to_period("M")).last()
    np.testing.assert_allclose(own, np.diff(np.log(values.to_numpy()))[:29])  # the list begins in 2020-12
    monkeypatch.setattr(panel, "load", lambda name: replace(small, bench=small.bench * np.exp(np.linspace(0, 5, 900))))  # the index of the list says nothing
    np.testing.assert_array_equal(windows.written(always, months), own)
    assert np.isnan(windows.written(never, months)).all()  # never a share: no record
    t = windows.Table((1,), np.zeros((1, 1), np.int8), np.zeros((1, 29), np.float32), np.full(29, 0.01), months.to_timestamp("M"))
    assert windows.without(always.plan(), t, 2022) == {"months": 0, "index": 0.0}
    assert windows.without(never.plan(), t, 2022) == {"months": 12, "index": pytest.approx(100 * np.expm1(0.12))}


def test_two_lines_are_compared_by_their_returns():
    months, state = pd.period_range("2013-01", "2015-06", freq="M"), np.array([0, 1] * 15)
    own, base = np.where(state == 0, 0.04, -0.01), np.full(30, 0.01)
    told = windows.told(np.log1p(own), np.log1p(base), months, state)
    made = lambda moves, of=slice(None): 100 * (np.prod(1 + moves[of]) - 1)  # noqa: E731
    assert told["years"] == pytest.approx([made(own, of) - made(base, of) for of in (slice(0, 12), slice(12, 24), slice(24, 30))]) and told["ahead"] == 3  # the running year is not stretched
    assert told["gap"] == pytest.approx(100 * (np.prod(1 + own) ** (12 / 30) - 1.01 ** 12))
    assert told["states"] == [pytest.approx(100 * (1.04 ** 12 - 1.01 ** 12)), pytest.approx(100 * (0.99 ** 12 - 1.01 ** 12)), None, None]
    assert not told["sure"] and windows.told(np.log1p(own + 0.02), np.log1p(base), months, state)["sure"]
    assert windows.told(np.log1p(base), np.zeros(30), months, state)["years"] == pytest.approx([made(base, slice(12)), made(base, slice(12)), made(base, slice(6))])  # beside standing still: its own returns
    without = windows.told(np.where(months.year == 2013, np.nan, np.log1p(own)), np.log1p(base), months, state)
    assert without["years"][0] is None and without["gap"] == pytest.approx(100 * (np.prod(1 + own[12:]) ** (12 / 18) - 1.01 ** 12))  # both over the same months
    assert told["cagr"] == pytest.approx(100 * (np.prod(1 + own) ** (12 / 30) - 1)) and windows.fall(np.log([1.1, 0.5, 1.0])) == pytest.approx(-50.0)


def test_the_pages_call_everything_by_its_name():
    line = {"cagr": 9.26, "gap": -0.04, "sure": False, "ahead": 1, "years": [3.26, -7.0], "states": [1.0, None, 2.0, 3.0]}
    swept = spec.load("pool-signals")
    axes = [{"part": path, "values": values, "signal": path in swept.doc["params"] and path != "leave"} for path, values in swept.axes.items()]
    months, like = dict.fromkeys(windows.STATES, 6), list(swept.base())
    other = [0, 1, 1, 0, 0, 1, 2, 0, 0, 1, 3, 1, 2, 0, 1]
    found = {"as_of": "2014-12-30", "tried": 9, "settings": 64, "sweep": "pool-signals", "rule": "steady-reports", "learn_years": 5, "years": [2013, 2014], "tested": [2013, 2014],
             "months": {"years": months, "tested": months}, "index": {"years": line, "tested": line}, "axes": axes, "choice": line, "all": {"beat": 38.9, **line},
             "until": {"year": 2013, "cagr": 9.26, "gap": -0.04, "files": [{"ahead": 1, "of": 2}] * 4},
             "methods": [{"key": key, "mdd": -2.0, **line} for key in ("five", "three", "all", "alike", "top", "mix", "KOSPI", "SP500")] + [{"key": "rule", "mdd": -2.0, **line, "cagr": 17.84, "gap": 8.56}],
             "curves": {"dates": ["2012-12-28"], "lines": {"five": [100.0], "rule": [100.0]}}, "picks": [{"year": 2013, "at": other, "gap": 3.26, "out": {"months": 2, "index": 8.56}}],
             "strategies": [{"key": "steady-reports", **line}, {"key": "report-rs", **line, "years": [None, -7.0]}],
             "combos": [{"kind": "rule", "picked": [], "at": like, **line, "until": [1.26, 0.0, -2.0, 3.0]}, {"kind": "picked", "picked": [2013], "at": other, **line, "until": [1.0] * 4}],
             "effects": [{"part": part, "value": value, "against": against, "most": {"year": 2013, "rest": -0.04}, **line} for part, value, against in (
                 ("high", 1, 0), ("filters.home_up", "home > mean(home, 100)", False), ("portfolio.parked", "allweather", "cash"), ("portfolio.hold", 40, None))]}
    page = factory_page(found)
    assert page["pool"] == growth_page(found)["pool"] == "한국·미국 대표 지수 종목과 학회 리포트 종목"
    pick = page["picks"][0]
    assert pick["setting"][1] == {"name": "52주 고점", "value": "사용", "signal": True} and pick["setting"][6] == {"name": "매수 후보", "value": "리포트 종목만", "signal": False}
    assert (pick["gap"], pick["out"]) == (3.3, {"months": 2, "index": 8.6})
    assert page["until"] == {"year": 2013, "gap": 0.0, "files": [{"ahead": 1, "of": 2}] * 4}
    five, rule = page["methods"][0], page["methods"][-1]
    assert str(five["gap"]) == "0.0" and (rule["cagr"], rule["gap"]) == (17.8, 8.5)  # as a reader subtracts 9.3, not 8.6
    assert rule["name"] == spec.load("steady-reports").doc["name"] and all(m["name"] and m["note"] for m in page["methods"])
    rs, steady = page["strategies"]  # a rule made after seeing results comes last
    assert (rs["key"], rs["of"], rs["years"], rs["worst"]) == ("report-rs", 1, [None, -7.0], {"year": 2014, "gap": -7.0}) and (steady["key"], steady["of"], steady["made"]) == ("steady-reports", 2, "2026-12-23")
    grown = growth_page(found)
    assert [c["name"] for c in grown["combos"]] == ["RS, 20종목, 매월 교체, 지수가 100일선 위일 때만", "52주 고점 + 거래대금 증가 + 최근 리포트, 40종목, 3개월마다 교체, 리포트 종목만"]
    assert (grown["until"], grown["combos"][0]["until"]) == (2013, [1.3, 0.0, -2.0, 3.0]) and grown["effects"][0]["most"] == {"year": 2013, "rest": 0.0}
    assert [(e["axis"], e["value"], e["against"], e["signal"]) for e in grown["effects"]] == [
        ("52주 고점", "사용", "사용 안 함", True), ("주식을 보유하는 때", "지수가 100일선 위일 때만", "항상", False), ("주식을 사지 않은 돈", "올웨더", "현금", False), ("보유 종목 수", "40종목", "모든 값의 평균", False)]
    assert all(len(axis["values"]) == len(values) and axis["note"] for axis, values in zip(grown["axes"], swept.axes.values())) and grown["all"]["beat"] == 39  # a value without a name is an error
    state = {"key": "turned_up", "name": "막 오르기 시작한 시장", "note": "코스피가 200일선 위로 올라온 지 3개월이 안 된 때", "months": 6, "index": 1.0}
    assert grown["states"][0] == state and page["states"][1]["index"] is None and page["index_years"] == [3.3, -7.0]
