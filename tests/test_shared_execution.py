import datetime as dt

import pandas as pd
import pytest

from backtest import costs, fx
from backtest.strategies import run_parking_core_chandelier
from build_strategy_robustness import delayed_schedule, ticker_contributions


def frame(opens=(100, 100, 100), closes=(100, 100, 50), dates=("2026-10-19", "2026-10-20", "2026-10-21")):
    return pd.DataFrame({"open": opens, "close": closes, "atr": [2.] * len(dates)}, index=pd.to_datetime(dates))


def run(prices, parking=(100, 100, 100), schedule=None):
    dates = sorted({i.date() for f in prices.values() for i in f.index})
    series = pd.Series(parking, index=pd.to_datetime(dates))
    return run_parking_core_chandelier(prices, [], dates, "oracle", series, 42, 5, 20,
                                      entry_schedule=schedule or {dates[1]: [("A", "signal", 1)]})


def test_open_budget_does_not_see_todays_parking_return(monkeypatch):
    monkeypatch.setattr(fx, "_USDKRW", None)
    one = run({"A": frame()})
    two = run({"A": frame()}, parking=(100, 1000, 1000))
    assert one["execution"]["fills"][0]["shares"] == two["execution"]["fills"][0]["shares"]
    base = costs.BASE
    expected = (100_000_000 * (1 - base.park) * .05) * (1 - base.park) * (1 - base.buy) / (100 * 1300)
    assert one["execution"]["fills"][0]["shares"] == pytest.approx(expected)


def test_kr_open_cannot_use_later_us_exit_to_reuse_a_slot():
    dates = [dt.date(2026, 10, d) for d in (19, 20, 21)]
    prices = {"US": frame(closes=(100, 50, 50)), "KR": frame(closes=(100, 100, 100))}
    meta = {"US": [{"report_date": dates[0] - dt.timedelta(days=1), "market": "US", "display_name": "US", "target_price": None, "school": "published"}],
            "KR": [{"report_date": dates[0], "market": "KR", "display_name": "KR", "target_price": None, "school": "published"}]}
    park = pd.Series(100., index=pd.to_datetime(dates))
    r = run_parking_core_chandelier(prices, [], dates, "test", park, 42, 5, 1, ticker_reports=meta,
        entry_schedule={dates[0]: [("US", "seed", 1)], dates[2]: [("KR", "later", 1)]})
    assert not any(f["ticker"] == "KR" for f in r["execution"]["fills"])
    assert any(f["side"] == "sell" and f["ticker"] == "US" for f in r["execution"]["fills"])


def test_us_open_fx_is_independent_of_same_day_close(monkeypatch):
    idx = frame().index
    monkeypatch.setattr(fx, "_USDKRW", pd.Series([1000., 1000., 1000.], index=idx))
    first = run({"A": frame()})["execution"]["fills"][0]
    # Default A is US; changing entry day's FX close cannot change its opening shares.
    monkeypatch.setattr(fx, "_USDKRW", pd.Series([1000., 9000., 1000.], index=idx))
    second = run({"A": frame()})["execution"]["fills"][0]
    assert first["shares"] == second["shares"] and first["fx"] == second["fx"] == 1000


def test_stop_sells_only_at_the_following_available_open():
    dates = [dt.date(2026, 10, d) for d in (19, 20, 21)]
    result = run({"A": frame(opens=(100, 100, 70), closes=(100, 50, 70))},
                 schedule={dates[0]: [("A", "seed", 1)]})
    sells = [f for f in result["execution"]["fills"] if f["side"] == "sell"]
    assert len(sells) == 1 and sells[0]["date"] == "2026-10-21" and sells[0]["price"] == 70
    actual_net = sum(f["cash_flow_krw"] for f in result["execution"]["fills"])
    assert result["trades"][0]["pnl_krw"] == round(actual_net, 2)


def test_winner_ranking_uses_net_krw_not_percentage():
    result = {"execution": {"fills": [{"ticker": "small", "cash_flow_krw": -100}, {"ticker": "small", "cash_flow_krw": 1000},
                                      {"ticker": "big", "cash_flow_krw": -10000}, {"ticker": "big", "cash_flow_krw": 12000}]},
              "trades": [], "open_positions": {}}
    assert ticker_contributions(result)[0]["ticker"] == "big"


def test_entry_delay_counts_each_instruments_actual_sessions():
    df = frame(dates=("2026-10-19", "2026-10-21", "2026-10-26"))
    dates = [i.date() for i in df.index]
    schedule = delayed_schedule([(dt.date(2026, 10, 18), "A", "s", 1)], dates, {"A": df}, 1)
    assert list(schedule) == [dt.date(2026, 10, 21)]


def _double(job):  # module level: a forked worker receives it by name
    return {"job": job, "doubled": job * 2}


def test_robustness_scenarios_map_in_order_with_or_without_fork(monkeypatch):
    import build_strategy_robustness as robustness

    monkeypatch.setattr(robustness, "_summary", _double)
    assert robustness._map([3, 1, 2]) == [{"job": j, "doubled": j * 2} for j in (3, 1, 2)]
