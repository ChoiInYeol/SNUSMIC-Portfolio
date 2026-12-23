"""verdict/factory: formulas that cannot see ahead, a file that says everything, one engine that trades as written."""

from dataclasses import fields, replace

import numba
import numpy as np
import pandas as pd
import pytest

from verdict.backtest import costs
from verdict.factory import expr, graph, grow, panel, spec, study, sweep
from verdict.factory.engine import engine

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
    s = spec.load(write(tmp_path, '''off = ["filters.calm"]
[params]
past = 252
[signal]
score = "change(delay(close, 21), $past - 21)"
[filters]
trend = "close > mean(close, 200)"
calm = "close > 1"
[market]
on = "index > mean(index, 200)"
[portfolio]
hold = 20
[search]
past = [126, 252]
"filters.trend" = [true, false]
"filters.calm" = [true, false]
"market.on" = [false, "index > mean(index, 200)"]
"portfolio.hold" = [10, 20]
[limits]
filters = 1
''').replace("\\", "/"))
    assert s.base() == (1, 0, 1, 1, 1)
    plan = s.plan((0, 1, 0, 0, 0))
    assert (plan.score, plan.filters, plan.market, plan.hold) == ("change(delay(close, 21), 105)", ("close > 1",), None, 10)
    assert not s.allowed((0, 0, 0, 0, 0)) and all(s.allowed(at) for at in s.grid())
    assert len(s.grid()) == 2 * 3 * 2 * 2


@pytest.mark.parametrize("text", ['[signal]\nscore = "close"\n[exit]\nstopp = 0.1', '[signal]\nscore = "$n"', '[signal]\nscore = "close"\n[params]\nn = 5\n[search]\nn = [1, 2]',
                                  '[signal]\nscore = "close"\n[portfolio]\nparked = "gold"'])
def test_a_slip_in_the_file_is_an_error(tmp_path, text):
    with pytest.raises(spec.SpecError):
        spec.load(write(tmp_path, text)).base()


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
    caches = (study.formulas, study.ends, study._list_moves, sweep._order)
    for cached in caches:
        cached.cache_clear()
    yield p
    for cached in caches:
        cached.cache_clear()


def test_a_real_edge_is_found_and_its_source_named(small, tmp_path, monkeypatch):
    monkeypatch.setattr(study, "LEDGER", tmp_path / "ledger.parquet")
    s = spec.load(write(tmp_path, '[params]\npast = 120\n[signal]\nscore = "change(close, $past)"\n[portfolio]\nhold = 5\n[search]\npast = [60, 120, 240]\n"portfolio.hold" = [5, 10]'))
    found = study.study(s, workers=2)
    assert found["signal"]["t"] > 2 and found["choice"]["later"]["pick"] > 5
    parts = found["choice"]["all"]
    assert parts["timing"] + parts["list"] + parts["pick"] == pytest.approx(parts["gap"], abs=0.5)
    assert found["tried"] == 6 == study.total_tried()
    study.study(s, workers=2)
    assert len(pd.read_parquet(study.LEDGER)) == 6 == study.total_tried()  # the same settings are not counted twice
    pd.read_parquet(study.LEDGER).drop(columns=["panel", "engine"]).to_parquet(study.LEDGER)  # as rows were before 2026-12-23
    study.study(s, workers=2)
    kept = pd.read_parquet(study.LEDGER)
    assert len(kept) == 12 and kept["engine"].isna().sum() == 6 == study.total_tried()  # other data or another engine: kept beside the old, still one setting


def test_a_rule_made_from_the_results_is_not_judged_by_them(small, tmp_path, monkeypatch):
    monkeypatch.setattr(study, "LEDGER", tmp_path / "ledger.parquet")
    s = spec.load(write(tmp_path, 'made = "2026-12-23"\n[signal]\nscore = "change(close, 120)"\n[portfolio]\nhold = 5'))
    assert all(g["value"] is None and not g["passed"] for g in study.study(s, workers=1)["gates"].values())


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
    found = sweep.run(s, "T")
    monthly, held = sweep._reference(s, "T", grid, ends(small))
    np.testing.assert_array_equal(found["monthly"], monthly)
    np.testing.assert_allclose(found["held"], held, rtol=1e-6)
    monkeypatch.setattr(sweep, "FOLDER", tmp_path)
    sweep.save(s, "T", found)
    assert sweep.kept(s, "T").keys() == found.keys()
    renamed, other = (spec.Spec(s.key, {**s.doc, **change}) for change in ({"name": "z"}, {"params": {**s.doc["params"], "fast": 2}}))
    assert sweep.kept(renamed, "T")
    with pytest.raises(ValueError):
        sweep.kept(other, "T")
    monkeypatch.setattr(panel, "load", lambda name: replace(small, id="other prices"))
    with pytest.raises(ValueError):
        sweep.kept(s, "T")


def ends(p):
    days = p.days[p.first:]
    return np.append(np.flatnonzero(days.month[1:] != days.month[:-1]), len(days) - 1)


def test_what_the_sweep_does_not_know_is_run_by_the_engine(small, tmp_path):
    known = {"universe", "score", "filters", "rebalance", "market", "check", "hold", "size", "keep", "weight", "parked", "reweight", "stop", "trail", "atr", "when", "longest", "refill", "cooldown"}
    assert {f.name for f in fields(spec.Plan)} - known == {"after"}  # a new choice is written into verdict/factory/sweep.py, or into what it leaves to verdict/factory/engine.py
    s = spec.load(write(tmp_path, 'after = [0, 5]\n[signal]\nscore = "change(close, 120)"\n[portfolio]\nhold = 5\n[search]\n"portfolio.hold" = [3, 5]'))
    found = sweep.run(s, "T")
    for k, at in enumerate(s.grid()):
        np.testing.assert_array_equal(found["monthly"][k], study.run(s.plan(at))["values"][ends(small)].astype(np.float32))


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


def test_a_trial_passes_only_when_every_test_does():
    rng = np.random.default_rng(0)

    def version(mean, gap=1.0, fall=0.0, months=(40, 30, 130)):
        return {"gap": gap, "fall": fall, "better": 90.0, "months": tuple(rng.normal(m, 0.004, n) for m, n in zip(mean, months))}
    assert grow.verdict([version((0.002,) * 3)] * 2)["kept"]
    for name, bad in (("every_window", version((0.004, 0.004, -0.004))), ("sure", version((0.0,) * 3)), ("every_value", version((0.002,) * 3, gap=-0.1)), ("no_deeper_fall", version((0.002,) * 3, fall=-9.0))):
        assert not grow.verdict([bad])["tests"][name]


GROWN = '''off = ["market.on"]
[params]
n = 120
[signal]
score = "change(close, $n)"
[market]
on = "index > mean(index, 200)"
[portfolio]
hold = 5
[search]
n = [60, 120]
"market.on" = [false, "index > mean(index, 200)"]
"portfolio.hold" = [3, 5]
'''


def test_a_change_joins_the_strategy(tmp_path):
    s = spec.load(write(tmp_path, GROWN))
    on = "index > mean(index, 200)"
    assert s.plan().market is None and grow.present(s, "market.on") is False
    more = grow.moved(grow.moved(s, "market.on", on), "filters.strong", "close > 1")
    assert more.plan().market == on and more.plan().filters == ("close > 1",) and list(more.axes) == list(s.axes)
    assert grow.moved(more, "market.on", False).plan() == grow.moved(s, "filters.strong", "close > 1").plan()
    assert "market.on" not in grow.fixed(more, {"market.on": False}).axes
    assert grow.moved(s, "portfolio.hold", 8).plan().hold == 8  # a value the axis did not have joins it
    assert grow.identity(more) != grow.identity(s) and grow.identity(more) == grow.identity(grow.moved(grow.moved(s, "filters.strong", "close > 1"), "market.on", on))
    assert {(i.path, i.values[0]) for i in grow.turns(s)} == {("n", 60), ("market.on", on), ("portfolio.hold", 3)}
    assert grow.crowd(s, 50)[0] == s.base() and len(grow.crowd(s, 50)) == 8


def test_growth_keeps_a_record_and_goes_on_from_it(small, tmp_path, monkeypatch):
    monkeypatch.setattr(spec, "FOLDER", tmp_path)
    monkeypatch.setattr(grow, "FOLDER", tmp_path)
    monkeypatch.setattr(sweep, "OLD", {"KOSPI200": "KOSPI200"})
    write(tmp_path, GROWN)
    # A share whose number is low falls in this market: leaving the best alone hurts, so the filter that removes them must fail.
    (tmp_path / "g.toml").write_text("""base = "x"
rounds = 2
[[goal]]
metric = "gap"
window = "live"
op = ">"
value = 0
[[idea]]
path = "filters.weak"
values = ["rank(change(close, 120)) < 0.3", "rank(change(close, 120)) < 0.2"]
[[idea]]
path = "exit.stop"
values = [0.2]
evidence = [{ file = "f", path = "a.0", op = ">", value = 5 }]
""", encoding="utf-8")
    kept, known = [], {}
    out = grow.grow("g", {}, None, known, lambda file: {"a": [1]}, kept.append, say=lambda text: None)
    assert "exit.stop" not in {t.path for t in kept}  # its evidence does not hold
    weak = next(t for t in kept if t.path == "filters.weak")
    assert weak.gap < 0 and not weak.kept and out["rounds"][-1]["joined"] is None and out["goals"][0]["reached"] is False
    again = grow.grow("g", {}, {"line": [{k: v for k, v in e.items() if k != "standing"} for e in out["line"]], "rounds": out["rounds"]}, known, lambda file: {"a": [1]}, kept.append, say=lambda text: None)
    assert again["line"][-1]["id"] == out["line"][-1]["id"] and len(kept) == len(known)  # nothing is computed twice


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


def test_separate_trees_are_joined_where_they_are_closest():
    at = [[0, 0, 0], [0, 0, 1], [9, 9, 9], [0, 1, 1], [9, 9, 1]]
    assert graph.bridges(at, [None, 0, None, None, 2]) == [(1, 3, 1), (1, 4, 2)]  # one line fewer than there are trees


def test_a_drawing_keeps_points_apart_and_inside():
    links = [(k, (k - 1) // 3) for k in range(1, 40)]
    radius = np.full(40, 8.0)
    at = graph.layout(links, np.full(39, 16.0), radius, turns=300, tries=3)
    apart = np.sqrt(((at[:, None] - at[None]) ** 2).sum(axis=2)) + 1e9 * np.eye(40)
    assert apart.min() > 8 and at.min() > 0 and at[:, 0].max() < 1000 and at[:, 1].max() < 860
    a, b = np.array(links).T
    assert graph._crossings(at, a, b) <= 3
    assert graph._crossings(np.array([[0.0, 0], [2, 2], [0, 2], [2, 0]]), np.array([0, 2]), np.array([1, 3])) == 1
