"""Every setting around the ones in use, to see whether those are a plateau or a lucky spike.

    uv run va params      # by hand; about twenty minutes on all cores
    uv run va export

Full grids instead of an optimiser: the spaces are small enough to run whole, and a sampler would leave the
neighbourhood of its favourite point dense and the rest empty. The settings in use were not chosen from these
grids (W's come from the 2020-2023 search in chandelier_params.json) and the result changes none of them.

Strategies: S, W and B in KRW against the NASDAQ 100 in KRW with dividends. One share's weight is 1/slots; W keeps
its ratio of 1.5 names allowed per slot, S has at least 1/cap names
and looks back 18 months at most: some share listed within that time always cuts the common window shorter. Slot rotation: the pools of
verdict/market/backtest.py (private prices; only statistics are written) against each pool's index.
"""
from __future__ import annotations

import argparse
import functools
import itertools
import json
import os
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import accounting, config, costs, overfit, slots, strategies

# axis: (label, {shown: value}, shown value in use). Ordered, so a step along an axis is a small change.
SLOT_COUNTS = {f"{n}칸": n for n in (3, 5, 7, 10, 15, 20, 30)}
Axis = tuple[str, dict, str]
STRATEGY_AXES: dict[str, dict[str, Axis]] = {
    "S_msharpe": {
        "cap": ("한 종목 상한", {"33%": 1 / 3, "25%": 0.25, "20%": 0.2, "15%": 0.15, "10%": 0.1, "7%": 0.07, "5%": 0.05}, "15%"),
        "lookback": ("수익률을 보는 기간", {"5개월": 126, "7개월": 189, "9개월": 252, "12개월": 335, "18개월": 518}, "9개월"),
        "months": ("리포트 유효 기간", {f"{n}개월": n for n in (6, 12, 18, 24, 36)}, "18개월"),
    },
    "W_allweather_chandelier": {
        "slots": ("슬롯 수", SLOT_COUNTS, "20칸"),
        "mult": ("손절 폭 (ATR 배수)", {f"{v:g}배": v for v in (2.75, 3.5, 4.25, 5.0, 5.75, 6.5, 7.25, 8.0)}, "5.75배"),
        "period": ("ATR 기간", {"20일": 20, "42일": 42, "63일": 63}, "42일"),
    },
    "B_36mo": {
        "slots": ("슬롯 수", SLOT_COUNTS, "20칸"),
        "hold": ("보유 기간", {f"{n}개월": n for n in (6, 12, 18, 24, 30, 36, 42, 48, 60)}, "36개월"),
    },
}
SLOT_AXES: dict[str, Axis] = {
    "slots": ("슬롯 수", {f"{n}칸": n for n in (3, 5, 7, 10, 15, 20)}, "10칸"),
    "margin": ("교체 기준", {"교체 안 함": None, "100%": 1.0, "50%": 0.5, "25%": 0.25, "10%": 0.1, "조금이라도": 0.0}, "25%"),
    "pile": ("한 종목에 몰기", {"한 칸만": (1.0, 1), "힘에 비례": (1.0, None), "힘의 제곱": (0.5, None), "한 종목 집중": (0.0, None)}, "한 칸만"),
    "floor": ("RS 하한", {str(n): n for n in (50, 60, 70, 80, 90)}, "70"),
    "stop": ("손절", {"5%": 0.05, "8%": 0.08, "12%": 0.12, "20%": 0.2, "없음": 1.0}, "8%"),
    "trend": ("추세 이탈 기준", {"20일선": 20, "50일선": 50, "100일선": 100}, "50일선"),
}
POOLS = {"REPORTS": "코스피 TR", "KOSPI200": "코스피 200 TR", "KOSDAQ150": "코스닥 150 TR", "US": "SPY"}
STRATEGY_INDEX = "NASDAQ100"

_STATE: dict = {}


def shape(axes: dict[str, Axis]) -> tuple[int, ...]:
    return tuple(len(values) for _, values, _ in axes.values())


def base(axes: dict[str, Axis]) -> tuple[int, ...]:
    return tuple(list(values).index(used) for _, values, used in axes.values())


def settings(axes: dict[str, Axis]) -> list[dict]:
    """In C order, as overfit.study reads its columns."""
    return [dict(zip(axes, combo, strict=True)) for combo in itertools.product(*(values.values() for _, values, _ in axes.values()))]


# ── Published strategies ─────────────────────────────────────────────────────

def _load_strategies(as_of: str) -> None:
    from verdict.backtest import inputs
    _STATE.update(inputs.load(as_of))


def _run_strategy(job: tuple[str, dict]) -> np.ndarray:
    """Daily values. The engines read these sizes from their modules, so a worker process sets them there."""
    key, p = job
    common = (_STATE["prices"], _STATE["reports"], _STATE["calendar"])
    names = {"ticker_reports": _STATE["metadata"]}
    if key == "S_msharpe":
        strategies.S_MAX_WEIGHT, strategies.S_LOOKBACK_DAYS, strategies.S_UNIVERSE_MONTHS = p["cap"], p["lookback"], p["months"]
        result = strategies.run_portfolio_opt(*common, label=key, **names)
    else:
        weight = 1 / p["slots"]
        if key == "W_allweather_chandelier":
            config.POSITION_WEIGHT = weight
            result = strategies.run_parking_core_chandelier(*common, label=key, parking=_STATE["parking"], atr_period=p["period"],
                                                            atr_mult=p["mult"], max_positions=round(1.5 * p["slots"]), **names)
        else:
            config.POSITION_WEIGHT, config.MAX_POSITIONS = weight, p["slots"]
            accounting._try_enter = functools.partial(accounting._try_enter, weight=weight)
            result = strategies.run_fixed_hold(*common, hold_months=p["hold"], label=key, **names)
    return result["nav_df"].to_numpy()


def strategy_tests(workers: int) -> dict:
    from verdict.backtest import run
    from verdict.backtest import fx
    model = json.loads(lake.GOLD_BACKTEST.read_text(encoding="utf-8"))
    as_of = model["metrics"]["end"]
    published = {s["key"]: s["metrics"]["cagr_pct"] for s in model["multi_strategy"]["strategies"]}
    _load_strategies(as_of)
    days = pd.DatetimeIndex(_STATE["calendar"])
    fx.set_usdkrw(_STATE["fx"])
    index = returns_of(run.load_dca_benchmarks(days)[STRATEGY_INDEX].bfill().to_numpy()[:, None])[:, 0]
    out = {}
    with ProcessPoolExecutor(workers, initializer=_load_strategies, initargs=(as_of,)) as pool:
        for key, axes in STRATEGY_AXES.items():
            navs = np.column_stack(list(pool.map(_run_strategy, [(key, p) for p in settings(axes)])))
            at = np.ravel_multi_index(base(axes), shape(axes))
            rerun = 100 * ((navs[-1, at] / 1e8) ** (365.25 / (days[-1] - days[0]).days) - 1)
            if key in published and abs(rerun - published[key]) > 0.05:  # retired B has no published figure
                raise ValueError(f"{key}: the settings in use give {rerun:.2f}% a year here, {published[key]}% in the backtest")
            print(f"{key}: {navs.shape[1]} settings", flush=True)
            out[key] = describe(axes, overfit.study(returns_of(navs), days, index, shape(axes), base(axes)), STRATEGY_INDEX)
    return out


# ── Slot rotation ────────────────────────────────────────────────────────────

def _load_panel(folder: str) -> None:
    data = {path.stem: np.load(path) for path in Path(folder).glob("*.npy")}
    _STATE.clear()
    _STATE.update(data)


def _run_slots(p: dict) -> np.ndarray:
    panel = slots.Panel(_STATE["open"], _STATE["close"], _STATE["strength"], _STATE[f"buyable{p['floor']}"], _STATE[f"intact{p['trend']}"])
    spread, cap = p["pile"]
    policy = slots.Policy(p["slots"], p["margin"], spread, cap, p["stop"])
    return slots.run(panel, policy, costs.BASE, int(_STATE["first"]))["values"].astype(np.float32)


def slot_tests(workers: int) -> dict:
    from verdict.market import backtest
    from verdict.market import index_trend
    from verdict.backtest.warehouse import load_kospi_total_return
    markets = {market: backtest.load(market) for market in ("KR", "US")}
    pools = {name: markets["US"] if name == "US" else index_trend.load(name) for name in backtest.POOLS}
    kospi = load_kospi_total_return()
    used = {name: SLOT_AXES[name][1][SLOT_AXES[name][2]] for name in ("floor", "trend")}
    out = {}
    for pool_name in POOLS:
        def panel(**change):
            if pool_name == "REPORTS":
                return backtest.report_panel(markets, **{**used, **change})
            return *backtest.market_panel(pools[pool_name], **{**used, **change}), pools[pool_name].close.index
        with tempfile.TemporaryDirectory() as folder:
            main, first, days = panel()
            for name in ("open", "close", "strength"):
                np.save(Path(folder) / f"{name}.npy", getattr(main, name))
            for floor in SLOT_AXES["floor"][1].values():
                np.save(Path(folder) / f"buyable{floor}.npy", panel(floor=floor)[0].buyable)
            for trend in SLOT_AXES["trend"][1].values():
                np.save(Path(folder) / f"intact{trend}.npy", panel(trend=trend)[0].intact)
            np.save(Path(folder) / "first.npy", first)
            with ProcessPoolExecutor(workers, initializer=_load_panel, initargs=(folder,)) as pool:
                values = np.column_stack(list(pool.map(_run_slots, settings(SLOT_AXES), chunksize=40)))
        series = kospi if pool_name == "REPORTS" else pools[pool_name].bench
        series = series.reindex(series.index.union(days)).ffill().reindex(days).to_numpy()[first - 1:]
        # Values start at 1 at the close before the first trade, like the index.
        navs = np.vstack([np.ones((1, values.shape[1])), values])
        print(f"{pool_name}: {values.shape[1]} settings", flush=True)
        out[pool_name] = describe(SLOT_AXES, overfit.study(returns_of(navs), days[first - 1:], returns_of(series[:, None])[:, 0],
                                                           shape(SLOT_AXES), base(SLOT_AXES)), POOLS[pool_name])
    return out


def returns_of(navs: np.ndarray) -> np.ndarray:
    return navs[1:] / navs[:-1] - 1


def describe(axes: dict[str, Axis], result: dict, index: str) -> dict:
    return {"index": index, "axes": [{"key": key, "name": name, "values": list(values), "used": list(values).index(used)}
                                     for key, (name, values, used) in axes.items()], **result}


def _rounded(value):
    if isinstance(value, dict):
        return {k: _rounded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_rounded(v) for v in value]
    return round(value, 2) if isinstance(value, float) else value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 4))
    parser.add_argument("--only", choices=("strategies", "slots"), help="keep the other half of the last file")
    args = parser.parse_args()
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # inherited by the workers, which already fill the cores
    path = lake.GOLD_PARAMETERS
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    doc["pass"] = overfit.PASS
    if args.only != "slots":
        doc["strategies"] = strategy_tests(args.workers)
    if args.only != "strategies":
        doc["slots"] = slot_tests(args.workers)
    path.write_text(json.dumps(_rounded(doc), ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {lake.rel(path)} ({path.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
