"""What is left of a Sharpe ratio after many variants were tried."""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from verdict.backtest import metrics


def _nav(seed: int, n: int, drift: float, vol: float) -> pd.Series:
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(dt.date(2020, 1, 2), periods=n)
    return pd.Series(1e8 * np.exp(np.cumsum(rng.normal(drift, vol, n))), index=idx)


def _fake_strategies(n: int = 504) -> dict[str, dict]:
    return {
        "alpha_strong": {"nav_df": _nav(1, n, drift=0.0015, vol=0.005)},   # 고샤프
        "alpha_weak": {"nav_df": _nav(2, n, drift=0.0002, vol=0.015)},
        "noise": {"nav_df": _nav(3, n, drift=0.0, vol=0.02)},
        "loser": {"nav_df": _nav(4, n, drift=-0.0005, vol=0.02)},
    }


def test_dsr_basic_properties():
    stats = metrics.compute_dsr_stats(_fake_strategies())
    assert set(stats) == {"alpha_strong", "alpha_weak", "noise", "loser"}
    for key, s in stats.items():
        assert 0.0 <= s["psr"] <= 1.0
        assert 0.0 <= s["dsr"] <= 1.0
        assert s["n_trials"] == 4
        # SR0 > 0 이므로 DSR은 PSR보다 보수적이어야 한다
        assert s["dsr"] <= s["psr"] + 1e-9, key

    # 강한 알파는 보정 후에도 유의, 노이즈/루저는 아님
    assert stats["alpha_strong"]["dsr"] > 0.95
    assert stats["alpha_strong"]["significant_after_deflation"] is True
    assert stats["noise"]["dsr"] < 0.95
    assert stats["loser"]["psr"] < 0.5


def test_dsr_requires_two_trials():
    one = {"only": {"nav_df": _nav(1, 300, 0.001, 0.01)}}
    assert metrics.compute_dsr_stats(one) == {}
