from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import event_study  # noqa: E402


def series(values, start="2024-01-01"):
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values)), dtype=float)


def test_day_zero_is_the_first_close_after_publication_and_excess_is_relative_to_the_index():
    stock = series([100, 100, 110, 121])
    index = series([100, 100, 100, 110])
    path = event_study.excess_path(stock, index, stock.index[0], horizon=2)
    assert np.allclose(path, [0.0, 10.0, 10.0])  # 121/100 against 110/100


def test_a_stock_that_stops_trading_holds_its_last_close_against_the_index():
    stock = series([100, 100, 90])
    index = series([100, 100, 100, 125, 125])
    path = event_study.excess_path(stock, index, stock.index[0], horizon=3)
    assert np.allclose(path, [0.0, -10.0, -28.0, -28.0])  # 0.9 / 1.25 - 1


def test_summary_reports_the_median_beside_the_mean_and_resamples_by_ticker():
    rng = np.random.default_rng(0)
    paths = np.cumsum(rng.normal(0, 1, size=(60, event_study.HORIZON + 1)), axis=1)
    paths[:, 0] = 0
    out = event_study.summarize(paths, [f"T{i % 20}" for i in range(60)], [float(i) for i in range(60)])
    year = out["year"]
    assert year["n"] == 60 and year["lo"] <= year["mean"] <= year["hi"]
    assert sum(out["histogram"]["counts"]) == 60
    assert [g["key"] for g in out["groups"]] == ["all", "low", "mid", "high"]
    assert len(out["groups"][0]["mean"]) == len(out["days"]) == event_study.HORIZON // event_study.STEP + 1
