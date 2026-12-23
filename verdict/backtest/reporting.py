"""What the backtest publishes of each strategy: its summary, its daily line and its trades as CSV."""
from __future__ import annotations

import csv
from pathlib import Path

import pandas as pd

from verdict.backtest.config import POSITION_WEIGHT, START_CAPITAL


def summary(results: dict[str, dict], dsr: dict[str, dict]) -> list[dict]:
    return [{"key": key, **{k: r[k] for k in ("label", "metrics", "in_sample", "out_of_sample")}, "dsr": dsr.get(key)} for key, r in results.items()]


def daily_values(navs: dict[str, pd.Series], benchmarks: dict[str, pd.Series]) -> dict:
    """Every strategy and index as a daily line for the strategy page. All stand at 100 the day before the first session:
    a strategy pays its first costs that day, and an index is bought at that day's close."""
    days = next(iter(navs.values())).index

    def line(series: pd.Series, base: float) -> list[float]:
        aligned = series.reindex(series.index.union(days)).ffill().reindex(days)
        return [100.0, *(round(float(v) / base * 100, 2) for v in aligned)]

    return {"dates": [f"{d:%Y-%m-%d}" for d in (days[0] - pd.Timedelta(days=1), *days)],
            "strategies": {key: line(nav, START_CAPITAL) for key, nav in navs.items()},
            "benchmarks": {key: line(series, float(series.loc[:days[0]].iloc[-1])) for key, series in benchmarks.items()}}


def export_trades_csv(trades: list[dict], path: Path) -> None:
    """UTF-8 with BOM CSV for Korean Excel."""
    closed = [t for t in trades if not t.get("exit_reason", "").endswith("미청산")]
    closed_sorted = sorted(closed, key=lambda t: t["exit_date"], reverse=True)

    headers = [
        "매수일", "매수가(시가)", "매수사유", "종목명", "티커", "시장", "비중(%)", "커버학회수",
        "트리거학회", "리포트날짜들", "목표가들", "매도일", "매도가", "보유일수",
        "수익률(%)", "매도사유",
    ]

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for t in closed_sorted:
            trigger_schools = "|".join(t.get("trigger_schools", [t.get("source", "")]))
            trigger_rdates = "|".join(
                r["report_date"] for r in t.get("trigger_reports", [])
            )
            target_prices_str = "|".join(
                str(round(float(tp), 2)) for tp in t.get("trigger_target_prices", []) if tp
            )
            writer.writerow([
                t.get("entry_date", ""),
                t.get("entry", ""),
                t.get("entry_reason", ""),
                t.get("display_name", t.get("ticker", "")),
                t.get("ticker", ""),
                t.get("market", "KR"),
                round(POSITION_WEIGHT * 100, 1),
                t.get("n_clubs", 1),
                trigger_schools,
                trigger_rdates,
                target_prices_str,
                t.get("exit_date", ""),
                t.get("exit", ""),
                t.get("days", ""),
                t.get("return_pct", ""),
                t.get("exit_reason", ""),
            ])
    print(f"  CSV written: {path} ({len(closed_sorted)} rows)", flush=True)
