"""scripts/factory: formulas that cannot see ahead, a file that says everything, one engine that trades as written."""
import numpy as np
import pandas as pd
import pytest
from backtest import costs
from factory import expr, panel, spec, study
from factory.engine import engine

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
    for cached in (study._formulas, study._ends, study._list_moves):
        cached.cache_clear()
    yield p
    for cached in (study._formulas, study._ends, study._list_moves):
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
    assert study.total_tried() == 6  # the same settings are not counted twice


def test_a_rule_made_from_the_results_is_not_judged_by_them(small, tmp_path, monkeypatch):
    monkeypatch.setattr(study, "LEDGER", tmp_path / "ledger.parquet")
    s = spec.load(write(tmp_path, 'made = "2026-12-23"\n[signal]\nscore = "change(close, 120)"\n[portfolio]\nhold = 5'))
    assert all(g["value"] is None and not g["passed"] for g in study.study(s, workers=1)["gates"].values())
