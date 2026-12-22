# -*- coding: utf-8 -*-
"""발간 시점 요인별 2배 상승 비율 통계 빌더.

modern 매수 리포트(data/gold/reports/performance.json) 각각에 대해 가격 창고
(data/silver/prices/{KR,US}_*.csv)에서 *발간일 기준 point-in-time* 피처를 계산하고,
bucket_peak 등급(Tenbagger/Multibagger/Double/Winner/Positive)별 분포와 3분위
리프트 테이블을 data/gold/reports/stats.json으로 내보낸다.

정직성 원칙:
- 피처는 발간일 이전 데이터만 사용 (look-ahead 금지)
- 가격 창고는 각 종목 '첫 리포트 직전'부터 시작하므로(중앙값 리드 15일),
  과거 이력 피처는 재커버·다학회 종목에서만 계산 가능 — 피처별 n을 그대로 공개
- 리프트는 단순 3분위 조건부 확률 / 베이스레이트 — ML 아님
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from lake import GOLD_REPORT_DATASET as PERF_PATH, GOLD_REPORT_STATS as OUT_PATH, SILVER_PRICES as PRICES_DIR  # noqa: E402
from lake_prices import read_price_csv  # noqa: E402
import event_study  # noqa: E402

SUCCESS_TIERS = {"Double", "Multibagger", "Tenbagger"}
TIER_ORDER = ["Tenbagger", "Multibagger", "Double", "Winner", "Positive"]

# 피처 메타: key -> (한글 라벨, 단위, 설명)
FEATURE_META: dict[str, tuple[str, str, str]] = {
    "ret_1m": ("직전 1개월 수익률", "%", ""),
    "ret_3m": ("직전 3개월 수익률", "%", ""),
    "ret_6m": ("직전 6개월 수익률", "%", ""),
    "ret_12m": ("직전 12개월 수익률", "%", ""),
    "prox_52w_high": ("52주 최고가 대비", "%", "100%면 신고가"),
    "mult_52w_low": ("52주 최저가 대비", "배", ""),
    "vol_60d": ("60일 변동성", "%", "연율 환산"),
    "vol_trend": ("거래량 추세", "배", "20일 평균 ÷ 120일 평균"),
    "vs_ma200": ("200일선 이격도", "%", ""),
    "rs_6m": ("직전 6개월 초과수익", "%p", "코스피, 나스닥 대비"),
    "stated_upside_pct": ("제시 상승여력", "%", ""),
}
FEATURE_KEYS = list(FEATURE_META.keys())


def load_prices(market: str, ticker: str, cache: dict[str, pd.DataFrame | None]) -> pd.DataFrame | None:
    key = f"{market}_{ticker}"
    if key in cache:
        return cache[key]
    path = PRICES_DIR / f"{key}.csv"
    if not path.exists():
        cache[key] = None
        return None
    try:
        df = read_price_csv(path)
        df = df[~df.index.isna()].sort_index()
        df = df[df["close"] > 0]
        cache[key] = df
    except Exception:
        cache[key] = None
    return cache[key]


def load_index(name: str) -> pd.Series:
    path = PRICES_DIR / f"IDX_{name}.csv"
    df = pd.read_csv(path, index_col=0, parse_dates=True).sort_index()
    return df["close"].astype(float)


def trailing_return(close: pd.Series, k: int) -> float:
    """k거래일 수익률(%). 데이터가 k의 90% 미만이면 NaN."""
    if len(close) < int(k * 0.9) + 1:
        return float("nan")
    base = close.iloc[max(0, len(close) - 1 - k)]
    if base <= 0:
        return float("nan")
    return (close.iloc[-1] / base - 1.0) * 100.0


class _Bars:
    """A frame's columns as arrays, so each as-of window is a binary search instead of a frame filter."""
    __slots__ = ("ns", "close", "high", "low", "volume")

    def __init__(self, frame: pd.DataFrame | pd.Series):
        self.ns = frame.index.asi8
        if isinstance(frame, pd.Series):
            self.close, self.high, self.low, self.volume = frame.to_numpy(dtype=float), None, None, None
            return
        self.close = frame["close"].astype(float).to_numpy()
        self.high = frame["high"].astype(float).to_numpy() if "high" in frame else None
        self.low = frame["low"].astype(float).to_numpy() if "low" in frame else None
        self.volume = frame["volume"].astype(float).to_numpy() if "volume" in frame else None

    def upto(self, asof: pd.Timestamp) -> int:  # bars on or before asof
        return int(np.searchsorted(self.ns, asof.value, "right"))


_BARS: dict[int, tuple[object, _Bars]] = {}


def _bars(frame: pd.DataFrame | pd.Series) -> _Bars:
    held = _BARS.get(id(frame))
    if held is None or held[0] is not frame:
        held = _BARS[id(frame)] = (frame, _Bars(frame))
    return held[1]


def _trailing(close: np.ndarray, k: int) -> float:
    """trailing_return on an array."""
    if len(close) < int(k * 0.9) + 1:
        return float("nan")
    base = close[max(0, len(close) - 1 - k)]
    if base <= 0:
        return float("nan")
    return (close[-1] / base - 1.0) * 100.0


def _mean(values: np.ndarray) -> float:
    """pandas Series.mean: skips gaps, NaN when nothing is left."""
    kept = values[~np.isnan(values)]
    return float(kept.sum() / len(kept)) if len(kept) else float("nan")


def compute_features(
    prices: pd.DataFrame,
    asof: pd.Timestamp,
    index_close: pd.Series | None,
) -> dict[str, float]:
    """asof일(포함) 이전 데이터만으로 피처 계산. 부족하면 NaN."""
    bars = _bars(prices)
    n = bars.upto(asof)
    out = {k: float("nan") for k in FEATURE_KEYS if k not in ("stated_upside_pct", "n_clubs_18m")}
    if n < 22:
        return out
    close = bars.close[:n]
    out["ret_1m"] = _trailing(close, 21)
    out["ret_3m"] = _trailing(close, 63)
    out["ret_6m"] = _trailing(close, 126)
    out["ret_12m"] = _trailing(close, 252)

    # 52주(252거래일) 창 — 최소 126거래일 있어야 계산
    first = max(0, n - 252)
    if n - first >= 126:
        hi_src = bars.high if bars.high is not None else bars.close
        lo_src = bars.low if bars.low is not None else bars.close
        hi, lo = np.nanmax(hi_src[first:n]), np.nanmin(lo_src[first:n])
        if hi > 0:
            out["prox_52w_high"] = close[-1] / hi * 100.0
        if lo > 0:
            out["mult_52w_low"] = close[-1] / lo

    # 변동성 60일 (연율화 %)
    rets = close[1:] / close[:-1] - 1.0
    if len(rets) >= 50:
        out["vol_60d"] = float(pd.Series(rets[-60:]).std() * math.sqrt(252) * 100.0)

    # 거래량 추세 20d/120d
    if bars.volume is not None:
        vol = bars.volume[:n]
        v20 = _mean(vol[-20:])
        v120 = _mean(vol[-120:])
        if len(vol) >= 100 and v120 and v120 > 0:
            out["vol_trend"] = float(v20 / v120)

    # 200일선 이격
    if len(close) >= 180:
        ma200 = _mean(close[-200:])
        if ma200 > 0:
            out["vs_ma200"] = (close[-1] / ma200 - 1.0) * 100.0

    # 시장 대비 상대강도 6개월
    if index_close is not None and not math.isnan(out["ret_6m"]):
        idx = _bars(index_close)
        idx_ret = _trailing(idx.close[:idx.upto(asof)], 126)
        if not math.isnan(idx_ret):
            out["rs_6m"] = out["ret_6m"] - idx_ret
    return out


def quantile(vals: list[float], q: float) -> float | None:
    arr = np.array([v for v in vals if v is not None and not math.isnan(v)])
    if len(arr) == 0:
        return None
    return float(np.quantile(arr, q))


def round_or_none(v: float | None, nd: int = 2) -> float | None:
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return None
    return round(float(v), nd)


def main() -> None:
    perf = json.loads(PERF_PATH.read_text(encoding="utf-8"))
    records = perf["records"]
    as_of = perf.get("as_of") or dt.date.today().isoformat()

    idx_kospi = load_index("KOSPI")
    idx_nasdaq = load_index("NASDAQ")

    # ── 학회 커버리지 맵: 전 시대 매수 리포트 (ticker -> [(date, school)])
    coverage: dict[str, list[tuple[pd.Timestamp, str]]] = {}
    for r in records:
        if r.get("rating_class") not in ("buy", "soft_buy"):
            continue
        if not r.get("ticker") or not r.get("report_date"):
            continue
        if r.get("target_seq", 1) != 1:
            continue
        coverage.setdefault(r["ticker"], []).append((pd.Timestamp(r["report_date"]), r["school"]))

    # ── 분석 유니버스: modern 매수 리포트, target_seq==1로 중복 제거
    universe = [
        r for r in records
        if r.get("era") == "modern"
        and r.get("rating_class") in ("buy", "soft_buy")
        and r.get("target_seq", 1) == 1
        and r.get("ticker")
        and r.get("report_date")
        and not r.get("data_issue")
        and r.get("bucket_peak") and r["bucket_peak"] != "No quote"
    ]

    price_cache: dict[str, pd.DataFrame | None] = {}
    rows: list[dict] = []
    skipped_no_price = 0
    for r in universe:
        prices = load_prices(r["market"], r["ticker"], price_cache)
        if prices is None or prices.empty:
            skipped_no_price += 1
            continue
        asof = pd.Timestamp(r["report_date"])
        idx = idx_nasdaq if r["market"] == "US" else idx_kospi
        feats = compute_features(prices, asof, idx)
        feats["stated_upside_pct"] = float(r["stated_upside_pct"]) if r.get("stated_upside_pct") is not None else float("nan")
        rows.append({
            "ticker": r["ticker"], "market": r["market"], "school": r["school"],
            "report_date": r["report_date"], "tier": r["bucket_peak"],
            "success": r["bucket_peak"] in SUCCESS_TIERS,
            **feats,
        })

    df = pd.DataFrame(rows)
    n_total = len(df)
    base_rate = float(df["success"].mean())
    print(f"universe: {n_total} reports (skipped no-price: {skipped_no_price}), "
          f"base rate P(>=Double on peak) = {base_rate:.3f}")

    n_by_tier = {t: int((df["tier"] == t).sum()) for t in TIER_ORDER}

    # ── 3분위 리프트: P(tier>=Double | 피처 3분위) / base rate
    # 사분위는 구간당 n이 ~90으로 표준오차 ±5%p — 3분위로 노이즈를 줄인다.
    lift_tables: dict[str, dict] = {}
    feature_summary: list[dict] = []
    for key in FEATURE_KEYS:
        sub = df[[key, "success"]].dropna()
        if len(sub) < 80:
            continue
        try:
            binned = pd.qcut(sub[key], 3, duplicates="drop")
        except ValueError:
            continue
        cats = binned.cat.categories
        if cats.size != 3:
            continue
        groups = [(label, binned == cat) for label, cat in zip(("하위 ⅓", "중위 ⅓", "상위 ⅓"), cats, strict=True)]
        bin_rows = []
        for i, (label, mask) in enumerate(groups):
            n = int(mask.sum())
            n_succ = int(sub.loc[mask, "success"].sum())
            p = n_succ / n if n else 0.0
            lo = round_or_none(float(cats[i].left), 2)
            hi = round_or_none(float(cats[i].right), 2)
            bin_rows.append({
                "label": label,
                "lo": lo,
                "hi": hi,
                "n": n,
                "success": n_succ,
                "p_pct": round_or_none(p * 100, 1),
                "lift": round_or_none(p / base_rate, 2) if base_rate else None,
            })
        spread = (bin_rows[-1]["lift"] or 0) - (bin_rows[0]["lift"] or 0)
        lift_tables[key] = {"n": int(len(sub)), "bins": bin_rows}
        feature_summary.append({
            "key": key,
            "label": FEATURE_META[key][0],
            "unit": FEATURE_META[key][1],
            "desc": FEATURE_META[key][2],
            "n": int(len(sub)),
            "lift_spread": round_or_none(abs(spread), 2),
        })

    feature_summary.sort(key=lambda f: -(f["lift_spread"] or 0))

    # ── 학회 합의(consensus) — 같은 종목을 여럿이 보면 성과가 다른가 (v25)
    # 리포트 단위 분석: 각 매수 리포트에 대해 발간일 직전 90일 내 같은 종목을
    # 커버한 학회 수(본인 포함)를 세고, 그룹(1 / 2 / 3+)별 결과를 비교한다.
    # 주의: 리포트가 행 단위이므로 합의 에피소드의 리포트들은 각자 한 행 —
    # 윈도가 겹치는 동시 커버는 그룹에 중복 기여한다 (에피소드 중복 제거 아님).
    def n_schools_90d(ticker: str, asof: pd.Timestamp) -> int:
        rows_cov = coverage.get(ticker, [])
        lo = asof - pd.Timedelta(days=90)
        return len({s for (d, s) in rows_cov if lo <= d <= asof})

    cons_universe = [
        r for r in records
        if r.get("era") == "modern"
        and r.get("rating_class") in ("buy", "soft_buy")
        and r.get("target_seq", 1) == 1
        and r.get("ticker") and r.get("report_date")
        and not r.get("data_issue")
        and r.get("bucket_peak") and r["bucket_peak"] != "No quote"
    ]
    cons_rows = []
    for r in cons_universe:
        n_sch = n_schools_90d(r["ticker"], pd.Timestamp(r["report_date"]))
        cons_rows.append({
            "ticker": r["ticker"], "market": r["market"], "school": r["school"],
            "display_name": r.get("display_name") or r.get("company") or r["ticker"],
            "report_date": r["report_date"],
            "n_schools": max(n_sch, 1),
            "success": r["bucket_peak"] in SUCCESS_TIERS,
            "tier": r["bucket_peak"],
            "peak_pct": r.get("peak_return_24m_pct"),
            "latest_pct": r.get("return_latest_pct"),
        })
    cons_df = pd.DataFrame(cons_rows)
    cons_base = float(cons_df["success"].mean()) if len(cons_df) else 0.0

    def _cons_group(mask: pd.Series, label: str) -> dict | None:
        sub = cons_df[mask]
        if len(sub) < 10:
            return None
        return {
            "label": label,
            "n": int(len(sub)),
            "success_pct": round_or_none(float(sub["success"].mean()) * 100, 1),
            "lift": round_or_none(float(sub["success"].mean()) / cons_base, 2) if cons_base else None,
            "median_peak_pct": round_or_none(quantile(sub["peak_pct"].dropna().tolist(), 0.5), 1),
        }

    consensus_groups = [
        g for g in (
            _cons_group(cons_df["n_schools"] == 1, "1곳"),
            _cons_group(cons_df["n_schools"] == 2, "2곳"),
            _cons_group(cons_df["n_schools"] >= 3, "3곳 이상"),
        ) if g
    ] if len(cons_df) else []

    consensus_out = {
        "window_days": 90,
        "base_rate_pct": round_or_none(cons_base * 100, 1),
        "n_reports": int(len(cons_df)),
        "groups": consensus_groups,
    }
    if consensus_groups:
        print("consensus:", [(g["label"], g["n"], g["success_pct"], g["lift"]) for g in consensus_groups])

    # ── 발간 후 1년: 시장 대비 초과수익 경로 (사후 서술, 신호 아님)
    benches = {name: load_index(name) for name in ("KOSPI", "KOSDAQ", "US")}
    paths, tickers, upside = [], [], []
    for r in universe:
        prices = load_prices(r["market"], r["ticker"], price_cache)
        if prices is None or prices.empty:
            continue
        bench = benches["US"] if r["market"] == "US" else benches["KOSDAQ" if (r.get("exchange") or "").upper() == "KOSDAQ" else "KOSPI"]
        path = event_study.excess_path(prices["close"].astype(float), bench, pd.Timestamp(r["report_date"]))
        if path is not None:
            paths.append(path)
            tickers.append(f'{r["market"]}_{r["ticker"]}')
            upside.append(r.get("stated_upside_pct"))
    event = event_study.summarize(np.vstack(paths), tickers, upside)
    print(f"event study: n={len(paths)} one-year mean {event['year']['mean']} median {event['year']['median']} "
          f"beat {event['year']['beat_pct']}% upside rho {event['upside_rank']['rho']}")

    out = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "as_of": as_of,
        "universe": {
            "n_reports": n_total,
            "n_by_tier": n_by_tier,
            "base_rate_pct": round_or_none(base_rate * 100, 1),
            "skipped_no_price": skipped_no_price,
        },
        "features": feature_summary,
        "tier_order": TIER_ORDER,
        "lift": lift_tables,
        "consensus": consensus_out,
        "event_study": event,
    }
    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {OUT_PATH} ({OUT_PATH.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
