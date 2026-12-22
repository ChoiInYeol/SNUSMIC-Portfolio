"""The data every formula reads: one set of days-by-shares arrays per list of shares, built once and kept on disk.

Lists: `REPORTS` (shares a club has written about, Korea and the US, in won, from 2020), `KOSPI200` and `KOSDAQ150`
(members of the time, delisted ones included). The arrays are private prices and stay in cache/factory.

Fields a formula may use (docs/ALPHA-FACTORY.md lists them for a reader):
    open high low close volume value   the share's own prices in its own currency, adjusted for splits; value traded
    cap                                market value (Korean lists only)
    index                              the list's index, one column
    rs                                 0-99 against the 1,000 largest shares of its market, not only the list
    report_age                         sessions since the newest club buy report known at that close; none before the first
    report_count                       buy reports in the last 252 sessions
    report_upside                      % from the price at publication to the target of that newest report
"""
from __future__ import annotations

import functools
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

import lake
from backtest.config import CASH_YIELD_DAILY, SIM_START
from backtest.trend import YEAR, strength

FOLDER = lake.ROOT / "cache" / "factory"
UNIVERSES = ("REPORTS", "KOSPI200", "KOSDAQ150")
MATRICES = ("open", "high", "low", "close", "volume", "value", "cap", "rs", "report_age", "report_count", "report_upside")
STALE = 5
REPORT_YEARS = 2  # a share stays in REPORTS this long after its newest buy report


@dataclass(frozen=True)
class Panel:
    name: str
    days: pd.DatetimeIndex
    shares: list[str]                # KR_005930
    fields: dict[str, np.ndarray]
    member: np.ndarray               # in the list that day
    trade_open: np.ndarray           # in won, what orders are filled at
    trade_close: np.ndarray
    dead: np.ndarray
    bench: np.ndarray                # the index with distributions reinvested
    parked: dict[str, np.ndarray]    # daily returns: cash, allweather, four
    first: int                       # the first day anything may be traded


def _reports() -> pd.DataFrame:
    table = pd.read_csv(lake.GOLD_REPORT_PERFORMANCE, encoding="utf-8-sig", dtype={"ticker": str},
                        usecols=["market", "ticker", "report_date", "rating_class", "stated_upside_pct"])
    table = table[(table["rating_class"] == "buy") & table["market"].isin(["KR", "US"])].dropna(subset=["report_date"])
    return table.assign(share=table["market"] + "_" + table["ticker"], day=pd.to_datetime(table["report_date"])).sort_values("day")


def _report_fields(days: pd.DatetimeIndex, shares: list[str]) -> dict[str, np.ndarray]:
    """A report counts from the close of its own day: it is traded at the next open, as the published strategies do."""
    shape = (len(days), len(shares))
    age, count, upside = np.full(shape, np.nan), np.zeros(shape), np.full(shape, np.nan)
    at = {share: j for j, share in enumerate(shares)}
    for share, rows in _reports().groupby("share"):
        if share not in at:
            continue
        j = at[share]
        for day, stated in zip(rows["day"], rows["stated_upside_pct"]):
            i = int(days.searchsorted(day))
            if i < len(days):
                age[i:, j] = np.arange(len(days) - i)
                upside[i:, j] = stated
                count[i:i + YEAR, j] += 1
    return {"report_age": age, "report_count": count, "report_upside": upside}


def _index_list(name: str) -> Panel:
    import index_trend
    import naver_backtest as nb
    m = index_trend.load(name)
    days, codes = m.close.index, list(m.close.columns)
    shares = [f"KR_{c}" for c in codes]
    close = m.close.ffill(limit=STALE)
    fields = {"open": m.open, "high": m.high, "low": m.low, "close": close, "volume": m.volume, "value": m.close * m.volume, "cap": _caps(days, codes),
              "rs": _market_rs(close, "KR")}
    fields = {k: v.reindex(index=days, columns=codes).to_numpy(np.float64) for k, v in fields.items()} | _report_fields(days, shares)
    first = int(days.searchsorted(pd.Timestamp({"KOSPI200": "2007-04-02", "KOSDAQ150": "2015-10-01"}[name])))
    member = (m.size <= nb.LARGEST).to_numpy() & np.isfinite(fields["close"])
    traded = m.volume.fillna(0).rolling(STALE).sum().to_numpy() > 0
    return Panel(name, days, shares, {**fields, "index": m.index.to_numpy(np.float64)[:, None]}, member & traded, m.open.to_numpy(np.float64),
                 m.close.ffill().to_numpy(np.float64), m.gone.to_numpy(), m.total.to_numpy(np.float64), _parked(days, index_trend.total("KOSPI200")), first)


def _report_list() -> Panel:
    import index_trend
    import naver_backtest as nb
    from backtest.warehouse import load_kospi, load_kospi_total_return, load_usdkrw
    kospi, total = load_kospi(), load_kospi_total_return()
    names = sorted(set(_reports()["share"]))
    bars = {}
    for share in names:
        path = lake.SILVER_PRICES / f"{share}.csv"
        if path.exists():
            own = pd.read_csv(path, index_col=0, parse_dates=True).sort_index()
            own = own[~own.index.duplicated(keep="last") & (own["close"] > 0)]
            if len(own) > YEAR // 2:
                bars[share] = own
    start = pd.Timestamp(SIM_START) - pd.DateOffset(years=2)
    markets = {market: nb.load(market) for market in ("KR", "US")}
    days = pd.DatetimeIndex(sorted(set(markets["KR"].close.loc[start:].index) | set(markets["US"].close.loc[start:].index)))
    shares = list(bars)
    dollar = load_usdkrw().dropna()
    dollar = dollar.reindex(dollar.index.union(days)).ffill().reindex(days)
    raw = {f: pd.DataFrame({s: b[f] if f in b else np.nan for s, b in bars.items()}, dtype=float) for f in ("open", "high", "low", "close", "volume")}
    known = raw["close"].index.union(days)
    last_seen = raw["close"].reindex(known).notna().mul(np.arange(len(known)), axis=0).where(raw["close"].reindex(known).notna()).ffill()
    since = pd.DataFrame(np.arange(len(known))[:, None] - last_seen.to_numpy(), index=known, columns=shares).reindex(days)
    close = raw["close"].reindex(known).ffill().reindex(days)
    fresh = since <= STALE
    rate = pd.DataFrame({s: dollar if s.startswith("US") else 1.0 for s in shares}, index=days)
    fields = {f: raw[f].reindex(days) for f in ("open", "high", "low", "volume")}
    # A day only the other market traded repeats the last close, so that windows have no holes.
    fields |= {f: fields[f].fillna(close).where(fresh) for f in ("high", "low")} | {"close": close.where(fresh), "value": (close * fields["volume"].fillna(0.0) * rate).where(fresh)}
    fields["volume"] = fields["volume"].fillna(0.0)
    fields["cap"] = close * np.nan
    rs = [_market_rs(pd.DataFrame({s.split("_", 1)[1]: bars[s]["close"] for s in shares if s.startswith(market)}), market, markets[market]).rename(
        columns=lambda c, market=market: f"{market}_{c}") for market in ("KR", "US")]
    fields["rs"] = pd.concat([r.reindex(r.index.union(days)).ffill(limit=STALE).reindex(days) for r in rs], axis=1)
    arrays = {k: v.reindex(index=days, columns=shares).to_numpy(np.float64) for k, v in fields.items()} | _report_fields(days, shares)
    dead = (since > 21).to_numpy() & np.isfinite(close.to_numpy())
    won = (close * rate).to_numpy()
    opened = (raw["open"].where(raw["open"] > 0).reindex(days) * rate.shift(1)).to_numpy()
    opened = np.where(dead, won, opened)
    member = (arrays["report_age"] <= REPORT_YEARS * YEAR) & fresh.to_numpy() & np.isfinite(arrays["close"])
    level, bench = (s.reindex(s.index.union(days)).ffill().reindex(days).to_numpy(np.float64) for s in (kospi, total))
    return Panel("REPORTS", days, shares, {**arrays, "index": level[:, None]}, member, opened, won, dead, bench,
                 _parked(days, index_trend.total("KOSPI200")), int(days.searchsorted(pd.Timestamp(SIM_START))))


def _caps(days: pd.DatetimeIndex, codes: list[str]) -> pd.DataFrame:
    """Market value by day; after the archive it moves with the price."""
    import marcap
    return marcap.panel(codes, days[0].date())["Marcap"].reindex(index=days, columns=codes).ffill()


def _market_rs(close: pd.DataFrame, market: str, m=None) -> pd.DataFrame:
    """Where each share's strength stands among the market's 1,000 largest that day, 0-99."""
    import naver_backtest as nb
    m = m or nb.load(market)
    power = strength(close)
    known = m.among(strength(m.close.ffill(limit=STALE)))
    out = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    table = {day: np.sort(row[~np.isnan(row)]) for day, row in zip(known.index, known.to_numpy())}
    for i, day in enumerate(close.index):
        ranks = table.get(day)
        if ranks is not None and len(ranks) >= nb.LIQUID:
            row = power.iloc[i].to_numpy()
            out.iloc[i] = np.where(np.isfinite(row), 99 * np.searchsorted(ranks, row) / len(ranks), np.nan)
    return out


def _parked(days: pd.DatetimeIndex, kospi: pd.Series) -> dict[str, np.ndarray]:
    """What money outside shares may earn. US funds are taken at the close of the night before."""
    import index_trend
    won = index_trend._won()
    quarter = {}
    for fund in ("SPY", "QQQ", "GLD"):
        price = index_trend._yahoo(fund)
        known = price.index.union(days)
        quarter[fund] = (price.reindex(known).ffill().shift(1) * won.reindex(won.index.union(known)).ffill().reindex(known).shift(1)).reindex(days)
    quarter["KOSPI"] = kospi.reindex(kospi.index.union(days)).ffill().reindex(days)
    moves = pd.DataFrame(quarter).pct_change().fillna(0.0)
    level, four, period = np.full(4, 0.25), [], days.to_period("Q")
    for i in range(len(days)):
        before = level.sum()
        level = level * (1 + moves.iloc[i].to_numpy())
        four.append(level.sum() / before - 1)
        if i + 1 < len(days) and period[i + 1] != period[i]:
            level = np.full(4, level.sum() / 4)
    return {"cash": np.full(len(days), CASH_YIELD_DAILY), "allweather": index_trend.parked(days).to_numpy(), "four": np.array(four)}


# ── Kept on disk ─────────────────────────────────────────────────────────────

def build(name: str) -> Path:
    p = _report_list() if name == "REPORTS" else _index_list(name)
    folder = FOLDER / name
    folder.mkdir(parents=True, exist_ok=True)
    arrays = {**{f"field.{k}": v for k, v in p.fields.items()}, "member": p.member, "trade_open": p.trade_open, "trade_close": p.trade_close,
              "dead": p.dead, "bench": p.bench, **{f"parked.{k}": v for k, v in p.parked.items()}}
    for key, value in arrays.items():
        np.save(folder / f"{key}.npy", np.ascontiguousarray(value))
    (folder / "about.json").write_text(json.dumps({"days": [f"{d:%Y-%m-%d}" for d in p.days], "shares": p.shares, "first": p.first}), encoding="utf-8")
    return folder


@functools.cache
def load(name: str) -> Panel:
    """Mapped from disk, so many workers share one copy in memory."""
    folder = FOLDER / name
    if name not in UNIVERSES:
        raise ValueError(f"no list named {name!r}; there are {', '.join(UNIVERSES)}")
    if not (folder / "about.json").exists():
        raise FileNotFoundError(f"{lake.rel(folder)} is missing; run: uv run scripts/va.py factory build")
    about = json.loads((folder / "about.json").read_text(encoding="utf-8"))
    arrays = {p.stem: np.load(p, mmap_mode="r") for p in folder.glob("*.npy")}

    def named(prefix: str) -> dict[str, np.ndarray]:
        return {k.removeprefix(prefix): v for k, v in arrays.items() if k.startswith(prefix)}
    return Panel(name, pd.DatetimeIndex(about["days"]), about["shares"], named("field."), arrays["member"], arrays["trade_open"], arrays["trade_close"],
                 arrays["dead"], arrays["bench"], named("parked."), about["first"])
