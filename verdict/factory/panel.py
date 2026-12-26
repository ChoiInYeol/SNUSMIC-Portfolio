"""The data every formula reads: one set of days-by-shares arrays per list of shares, built once and kept on disk.

Lists: `POOL` (who was in the S&P 500, the Nasdaq 100, the KOSPI 200 or the KOSDAQ 150 that day, and the shares a club has
written about, in won, from 2008; American ones from 2017), `REPORTS` (the latter alone, Korea and the US, in won, from
2020), `REPORTS_OLD` (the same for 2008-2019, Korea only: no search looks at it, so it can check one), `KOSPI200` and
`KOSDAQ150` (members of the time, delisted ones included). The arrays are private prices and stay in cache/factory. `US` is
no list of its own: the American shares of POOL on New York's sessions, from 2018.

Fields a formula may use:
    open high low close volume value   the share's own prices in its own currency, adjusted for splits; value traded
    cap                                market value (Korean lists only)
    index                              the list's index, one column
    home                               the index of the share's own country, the KOSPI or the S&P 500; POOL only
    in_index                           a test: the share is in one of the four indexes that day; POOL only
    rs                                 0-99 against the 1,000 largest shares of its market, not only the list
    report_age                         sessions since the newest club buy report known at that close; none before the first
    report_count                       buy reports in the last 252 sessions
    report_upside                      % from the price at publication to the target of that newest report
    target                             that target, on the basis of `close`
    report_close                       close on the day of that report
    target_before                      target of the share's report before it, within two years; none if there was none
    report_clubs                       different clubs with a buy report in the last 252 sessions
    reached                            a test: some close since that report was at the target or above
    bio tech industry consumer         tests: the share's broad group (verdict/reports/sectors.py); report lists only
    group_index list_index             level of the share's broad group, and of the whole list, in equal weights; report lists only
    club_record club_average           mean % over the index in the half year after a report, over the 40 newest such reports of
                                       the club behind the share's newest one, and of all clubs, known that day; report lists only

POOL has the report fields and leaves out what is not known for all its shares and years: cap (Korean shares only), rs (its
ranks begin in 2017) and the broad groups (placed for the shares with a report), with them group_index and list_index.
"""
from __future__ import annotations

import functools
import hashlib
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import costs
from verdict.backtest.config import CASH_YIELD_DAILY, SIM_START
from verdict.backtest.trend import YEAR, strength
from verdict.prices.store import PRICE_COLUMNS, read_price_csv
from verdict.reports import sectors

FOLDER = lake.ROOT / "cache" / "factory"
UNIVERSES = ("POOL", "REPORTS", "REPORTS_OLD", "KOSPI200", "KOSDAQ150")
VERSION = 2  # raised when the same prices would give other arrays, so that arrays built before are not taken as current
STALE = 5
COMPLETE = 0.8  # of the shares traded lately must have traded on the last day
OLD = pd.Timestamp("2008-01-02"), pd.Timestamp("2020-01-01")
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
    parked: dict[str, np.ndarray]    # daily returns: cash, allweather, four, index
    first: int                       # the first day anything may be traded
    id: str = ""                     # names every number above and the costs; two results with one name saw the same data


def buy_reports() -> pd.DataFrame:
    table = pd.read_csv(lake.GOLD_REPORT_PERFORMANCE, encoding="utf-8-sig", dtype={"ticker": str},
                        usecols=["school", "market", "ticker", "report_date", "rating_class", "stated_upside_pct", "target_price"])
    table = table[(table["rating_class"] == "buy") & table["market"].isin(["KR", "US"])].dropna(subset=["report_date"])
    return table.assign(share=table["market"] + "_" + table["ticker"], day=pd.to_datetime(table["report_date"])).sort_values("day")


def _report_fields(days: pd.DatetimeIndex, shares: list[str], close: np.ndarray) -> dict[str, np.ndarray]:
    """A report counts from the close of its own day: it is traded at the next open, as the published strategies do."""
    shape = (len(days), len(shares))
    age, count, upside, target = np.full(shape, np.nan), np.zeros(shape), np.full(shape, np.nan), np.full(shape, np.nan)
    reached, start, before = np.zeros(shape, bool), np.full(shape, np.nan), np.full(shape, np.nan)
    clubs = {club: np.zeros(shape, bool) for club in buy_reports()["school"].unique()}
    at = {share: j for j, share in enumerate(shares)}
    for share, rows in buy_reports().groupby("share"):
        if share not in at:
            continue
        j = at[share]
        last = None  # day and target of the report before
        for day, stated, aim, club in zip(rows["day"], rows["stated_upside_pct"], rows["target_price"], rows["school"]):
            i = int(days.searchsorted(day))
            if days[0] <= day and i < len(days):  # an older one is no report of the first day
                age[i:, j] = np.arange(len(days) - i)
                upside[i:, j], target[i:, j] = stated, aim
                with np.errstate(invalid="ignore"):
                    reached[i:, j] = np.logical_or.accumulate(close[i:, j] >= aim)
                start[i:, j] = close[i, j]
                if last is None or day > last[0]:  # two clubs on one day are not one after the other
                    before[i:, j] = last[1] if last and i - last[2] <= REPORT_YEARS * YEAR else np.nan
                    last = day, aim, i
                clubs[club][i:i + YEAR, j] = True
                count[i:i + YEAR, j] += 1
    return {"report_age": age, "report_count": count, "report_upside": upside, "target": target, "reached": reached, "report_close": start, "target_before": before,
            "report_clubs": np.sum(list(clubs.values()), axis=0).astype(float)}


def _index_list(name: str) -> Panel:
    from verdict.market import members
    from verdict.market import shares as market_shares
    m = members.load(name)
    days, codes = m.close.index, list(m.close.columns)
    shares = [f"KR_{c}" for c in codes]
    close = m.close.ffill(limit=STALE)
    # A halted day has no high of its own; left empty, it would keep the share from any 252-day high for a year.
    fields = {"open": m.open, "high": m.high.fillna(close), "low": m.low.fillna(close), "close": close, "volume": m.volume, "value": m.close * m.volume, "cap": _caps(days, codes),
              "rs": _market_rs(close, "KR")}
    fields = {k: v.reindex(index=days, columns=codes).to_numpy(np.float64) for k, v in fields.items()}
    fields |= _report_fields(days, shares, fields["close"])
    first = int(days.searchsorted(pd.Timestamp({"KOSPI200": "2007-04-02", "KOSDAQ150": "2015-10-01"}[name])))
    member = (m.size <= market_shares.LARGEST).to_numpy() & np.isfinite(fields["close"])
    traded = m.volume.fillna(0).rolling(STALE).sum().to_numpy() > 0
    return Panel(name, days, shares, {**fields, "index": m.index.to_numpy(np.float64)[:, None]}, member & traded, m.open.to_numpy(np.float64),
                 m.close.ffill().to_numpy(np.float64), m.gone.to_numpy(), m.total.to_numpy(np.float64), _parked(days, members.total("KOSPI200")), first)


def quoted(names: list[str], days: pd.DatetimeIndex) -> tuple:
    """The stored prices of shares with a report, on `days`, and what their reports say: all a formula needs but the market's ranks.

    fields, member, and the pieces `fills` and _report_list go on with: bars, close, rate, since (sessions without a bar), shares.
    """
    bars = {share: own for share, own in _stored(names).items() if len(own) > YEAR // 2}
    fields, close, rate, since = _on({f: pd.DataFrame({s: b[f] if f in b else np.nan for s, b in bars.items()}, dtype=float) for f in PRICE_COLUMNS}, days)
    fields |= _report_fields(days, list(bars), fields["close"])
    member = (fields["report_age"] <= REPORT_YEARS * YEAR) & np.isfinite(fields["close"])
    return fields, member, bars, close, rate, since, list(bars)


def _stored(names: list[str]) -> dict[str, pd.DataFrame]:
    """The evening's price files of those that have one."""
    files = {share: read_price_csv(path).sort_index() for share in names if (path := lake.SILVER_PRICES / f"{share}.csv").exists()}
    return {share: own[~own.index.duplicated(keep="last") & (own["close"] > 0)] for share, own in files.items()}


def _on(raw: dict[str, pd.DataFrame], days: pd.DatetimeIndex) -> tuple:
    """Bars of shares of both countries, day by share, on the sessions of both: the price fields, then close, rate and since."""
    from verdict.prices.indices import load_usdkrw
    shares = list(raw["close"].columns)
    dollar = load_usdkrw().dropna()
    dollar = dollar.reindex(dollar.index.union(days)).ffill().reindex(days)
    known = raw["close"].index.union(days)
    last_seen = raw["close"].reindex(known).notna().mul(np.arange(len(known)), axis=0).where(raw["close"].reindex(known).notna()).ffill()
    since = pd.DataFrame(np.arange(len(known))[:, None] - last_seen.to_numpy(), index=known, columns=shares).reindex(days)
    close = raw["close"].reindex(known).ffill().reindex(days)
    fresh = since <= STALE
    rate = pd.DataFrame({s: dollar if s.startswith("US") else 1.0 for s in shares}, index=days)
    frames = {f: raw[f].reindex(days) for f in ("open", "high", "low", "volume")}
    # A day only the other market traded repeats the last close, so that windows have no holes; so does a halted day, stored with zeros.
    frames |= {f: frames[f].where(frames[f] > 0).fillna(close).where(fresh) for f in ("high", "low")} | {"close": close.where(fresh), "value": (close * frames["volume"].fillna(0.0) * rate).where(fresh)}
    frames["volume"] = frames["volume"].fillna(0.0)
    return {k: v.reindex(index=days, columns=shares).to_numpy(np.float64) for k, v in frames.items()}, close, rate, since


def sessions(days: pd.DatetimeIndex, shares: list[str]) -> list[tuple[np.ndarray, np.ndarray]]:
    """In a list with American shares, for each country the rows on which its market was open and the columns of its shares, Korea
    first. Empty for a Korean list, whose days are its sessions. Before the indexes begin, in March 2007, every day counts."""
    from verdict.prices.indices import load_kospi, load_sp500
    american = np.array([share.startswith("US_") for share in shares], bool)
    if not american.any():
        return []
    return [(np.flatnonzero(days.isin(level.index) | (days < level.index[0])), np.flatnonzero(own)) for level, own in ((load_kospi(), ~american), (load_sp500(), american)) if own.any()]


def fills(fields: dict[str, np.ndarray], close: pd.DataFrame, rate: pd.DataFrame, since: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """What orders are filled at in won, the closes in won, and which shares are gone."""
    dead = (since > 21).to_numpy() & np.isfinite(close.to_numpy())
    won = (close * rate).to_numpy()
    opened = np.where((fields["open"] > 0) & (fields["volume"] > 0), fields["open"], np.nan) * rate.shift(1).to_numpy()  # Yahoo repeats a price on some holidays
    return np.where(dead, won, opened), won, dead


def _report_list(old: bool = False) -> Panel:
    from verdict.market import members
    from verdict.prices.indices import load_kospi, load_kospi_total_return
    kospi, total = load_kospi(), load_kospi_total_return()
    reports = buy_reports()
    names = sorted(set(reports.loc[(reports["market"] == "KR") & (reports["day"] < OLD[1]), "share"] if old else reports["share"]))
    begin = pd.Timestamp(SIM_START) - pd.DateOffset(years=2)
    markets = {} if old else {market: _whole(market) for market in ("KR", "US")}
    days = kospi.index[kospi.index < OLD[1]] if old else pd.DatetimeIndex(sorted(set().union(*(m.close.loc[begin:].index for m in markets.values()))))
    fields, member, bars, close, rate, since, shares = quoted(names, days)
    rs = [_market_rs(pd.DataFrame({s.split("_", 1)[1]: bars[s]["close"] for s in shares if s.startswith(market)}), market).rename(
        columns=lambda c, market=market: f"{market}_{c}") for market in markets]
    ranks = close * np.nan if old else pd.concat([r.reindex(r.index.union(days)).ffill(limit=STALE).reindex(days) for r in rs], axis=1)
    arrays = fields | {"cap": np.full((len(days), len(shares)), np.nan), "rs": ranks.reindex(index=days, columns=shares).to_numpy(np.float64)} | _groups(shares, len(days))
    opened, won, dead = fills(fields, close, rate, since)
    level, bench = (s.reindex(s.index.union(days)).ffill().reindex(days).to_numpy(np.float64) for s in (kospi, total))
    arrays |= _levels(member, won, {g: arrays[g] for g in sectors.GROUPS}) | _club_records(days, shares, opened, won, bench)
    return Panel("REPORTS_OLD" if old else "REPORTS", days, shares, {**arrays, "index": level[:, None]}, member, opened, won, dead, bench,
                 _parked(days, members.total("KOSPI200")), int(days.searchsorted(OLD[0] if old else pd.Timestamp(SIM_START))))


def _pool() -> Panel:
    """American shares count from 2017: their bars begin in 2016, and a score looks a year back."""
    from verdict.market import members, us_members
    from verdict.prices.indices import load_kospi, load_kospi_total_return, load_sp500
    kospi, sp500 = load_kospi(), load_sp500()
    days = members.level("KOSPI200").index.union(kospi.index).union(sp500.index)
    names = sorted(set(buy_reports()["share"]).union(*(shares for index in members.INDEXES for shares in members.lists(index).values())))
    fields, close, rate, since = _on(members.prices(names, days, _stored(names)), days)
    shares = list(close.columns)
    if absent := sorted(set().union(*members.on(days[-1]).values()) - set(shares)):
        print(f"::warning::{len(absent)} index members have no prices and are left out: {', '.join(absent)}")
    american = np.array([s.startswith("US_") for s in shares])
    level, theirs, bench = (s.reindex(s.index.union(days)).ffill().reindex(days).to_numpy(np.float64)[:, None] for s in (kospi, sp500, load_kospi_total_return()))
    fields |= {"index": level, "home": np.where(american, theirs, level), "in_index": members.inside(days, shares)} | _report_fields(days, shares, fields["close"])
    member = (fields["in_index"] | (fields["report_age"] <= REPORT_YEARS * YEAR)) & np.isfinite(fields["close"])
    member[:days.searchsorted(us_members.FIRST), american] = False
    opened, won, dead = fills(fields, close, rate, since)
    return Panel("POOL", days, shares, fields | _club_records(days, shares, opened, won, bench[:, 0]), member, opened, won, dead, bench[:, 0],
                 _parked(days, members.total("KOSPI200")), int(days.searchsorted(OLD[0])))


def _american() -> Panel:
    """What POOL knows of its American shares, on the sessions of New York."""
    from verdict.prices.indices import load_sp500
    p = load("POOL")
    rows, own = p.days.isin(load_sp500().index) & (p.days >= "2016-01-01"), [s.startswith("US_") for s in p.shares]

    def cut(x: np.ndarray) -> np.ndarray:
        return np.asarray(x)[np.ix_(rows, own)]

    def between(moves: np.ndarray) -> np.ndarray:
        """What was earned on the days left out belongs to the next one."""
        level = np.cumprod(1 + np.asarray(moves))[rows]
        return level / np.concatenate([level[:1], level[:-1]]) - 1
    days = p.days[rows]
    return Panel("US", days, [s for s, ours in zip(p.shares, own) if ours], {k: cut(p.fields[k]) for k in ("open", "high", "low", "close", "volume", "value", "home", "in_index")},
                 cut(p.member), cut(p.trade_open), cut(p.trade_close), cut(p.dead), np.asarray(p.bench)[rows], {k: between(v) for k, v in p.parked.items()},
                 int(days.searchsorted(pd.Timestamp("2018-01-01"))), f"{p.id}-US")


def _groups(shares: list[str], days: int) -> dict[str, np.ndarray]:
    placed = sectors.groups(shares)
    return {g: np.tile([placed[s] == g for s in shares], (days, 1)) for g in sectors.GROUPS}


def _levels(member: np.ndarray, won: np.ndarray, groups: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Equal weights each day in the members of the day before."""
    with np.errstate(all="ignore"):
        moves = won[1:] / won[:-1] - 1

    def level(inside: np.ndarray) -> np.ndarray:
        own = inside[:-1] & np.isfinite(moves)
        return np.concatenate([[1.0], np.cumprod(1 + np.where(own, moves, 0.0).sum(axis=1) / np.maximum(own.sum(axis=1), 1))])
    each = {g: level(member & rows) for g, rows in groups.items()}
    return {"group_index": np.sum([each[g][:, None] * rows for g, rows in groups.items()], axis=0), "list_index": level(member)[:, None]}


def _club_records(days: pd.DatetimeIndex, shares: list[str], opened: np.ndarray, won: np.ndarray, bench: np.ndarray, half: int = YEAR // 2, newest: int = 40) -> dict[str, np.ndarray]:
    """A report counts from half a year after it: nothing about it is known before."""
    at, done, latest = {s: j for j, s in enumerate(shares)}, [], []
    for club, share, day in buy_reports()[["school", "share", "day"]].itertuples(index=False):
        i = int(days.searchsorted(day))
        if share not in at or day < days[0] or i + 1 >= len(days):
            continue
        latest.append((i, at[share], club))
        if i + 1 + half < len(days) and opened[i + 1, at[share]] > 0 and won[i + 1 + half, at[share]] > 0:
            done.append((i + 1 + half, club, 100 * (won[i + 1 + half, at[share]] / opened[i + 1, at[share]] - bench[i + 1 + half] / bench[i])))
    done.sort(key=lambda d: d[0])

    def running(rows: list) -> np.ndarray:
        out, known, k = np.full(len(days), np.nan), [], 0
        for i in range(len(days)):
            while k < len(rows) and rows[k][0] <= i:
                known.append(rows[k][2])
                k += 1
            if len(known) >= 10:
                out[i] = np.mean(known[-newest:])
        return out
    # In a fixed order: a set's changes from run to run, and with it the last digits of the average and the panel's id.
    clubs = {c: running([d for d in done if d[1] == c]) for c in sorted({c for _, _, c in latest})}
    record = np.full((len(days), len(shares)), np.nan)
    for i, j, club in latest:
        record[i:, j] = clubs[club][i:]
    return {"club_record": record, "club_average": np.nanmean([*clubs.values()], axis=0)[:, None] if clubs else np.full((len(days), 1), np.nan)}


def _caps(days: pd.DatetimeIndex, codes: list[str]) -> pd.DataFrame:
    """Market value by day; a day without one keeps the last."""
    from verdict.prices import marcap
    return marcap.worth(days).reindex(columns=codes).ffill()


@functools.cache
def _whole(market: str):
    """The whole market, which three lists rank their shares in."""
    from verdict.market import shares as market_shares
    return market_shares.load(market)


def _market_rs(close: pd.DataFrame, market: str) -> pd.DataFrame:
    """Where each share's strength stands among the market's 1,000 largest that day, 0-99."""
    from verdict.market import shares as market_shares
    m = _whole(market)
    power = strength(close)
    known = m.among(strength(m.close.ffill(limit=STALE)))
    out = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    table = {day: np.sort(row[~np.isnan(row)]) for day, row in zip(known.index, known.to_numpy())}
    for i, day in enumerate(close.index):
        ranks = table.get(day)
        if ranks is not None and len(ranks) >= market_shares.LIQUID:
            row = power.iloc[i].to_numpy()
            out.iloc[i] = np.where(np.isfinite(row), 99 * np.searchsorted(ranks, row) / len(ranks), np.nan)
    return out


def _parked(days: pd.DatetimeIndex, kospi: pd.Series) -> dict[str, np.ndarray]:
    """What money outside shares may earn. US funds are taken at the close of the night before."""
    from verdict.backtest import allweather
    from verdict.prices.indices import with_dividends
    won = allweather.dollar()
    quarter = {}
    for fund in ("SPY", "QQQ", "GLD"):
        price = with_dividends(fund)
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
    return {"cash": np.full(len(days), CASH_YIELD_DAILY), "allweather": allweather.parked(days).to_numpy(), "four": np.array(four)}


# ── Kept on disk ─────────────────────────────────────────────────────────────

def _complete(p: Panel) -> Panel:
    """Without the last days on which most of a market has no trade yet: a calendar can be ahead of the prices."""
    traded, end = p.fields["volume"] > 0, len(p.days)

    def ready(t: int, market: str) -> bool:
        lately = p.member[t - 1] & traded[t - STALE:t].any(axis=0) & [s.startswith(market) for s in p.shares]
        return traded[t, lately].sum() >= COMPLETE * lately.sum()
    while end > p.first and not (ready(end - 1, "KR_") and ready(end - 1, "US_")):
        end -= 1
    if end < len(p.days):
        print(f"{p.name} ends on {p.days[end - 1]:%Y-%m-%d}: the prices of {p.days[end]:%Y-%m-%d} are not in yet")
    return replace(p, days=p.days[:end], **{k: getattr(p, k)[:end] for k in ("member", "trade_open", "trade_close", "dead", "bench")},
                   **{k: {name: v[:end] for name, v in getattr(p, k).items()} for k in ("fields", "parked")})


def _identity(about: dict, arrays: dict[str, np.ndarray]) -> str:
    name = hashlib.sha256(json.dumps([VERSION, asdict(costs.BASE), about["days"], about["shares"], about["first"]]).encode())
    for key in sorted(arrays):
        name.update(f"{key} {arrays[key].dtype} {arrays[key].shape}".encode())
        name.update(arrays[key])
    return name.hexdigest()[:12]


def build(name: str) -> Path:
    p = _complete(_pool() if name == "POOL" else _report_list(name == "REPORTS_OLD") if name.startswith("REPORTS") else _index_list(name))
    folder = FOLDER / name
    folder.mkdir(parents=True, exist_ok=True)
    arrays = {**{f"field.{k}": v for k, v in p.fields.items()}, "member": p.member, "trade_open": p.trade_open, "trade_close": p.trade_close,
              "dead": p.dead, "bench": p.bench, **{f"parked.{k}": v for k, v in p.parked.items()},
              "parked.index": np.nan_to_num(p.bench / np.concatenate([p.bench[:1], p.bench[:-1]]) - 1)}
    arrays = {key: np.ascontiguousarray(value) for key, value in arrays.items()}
    for old in folder.glob("*.npy"):
        if old.stem not in arrays:
            old.unlink()
    for key, value in arrays.items():
        np.save(folder / f"{key}.npy", value)
    about = {"days": [f"{d:%Y-%m-%d}" for d in p.days], "shares": p.shares, "first": p.first}
    (folder / "about.json").write_text(json.dumps({**about, "id": _identity(about, arrays)}), encoding="utf-8")
    return folder


@functools.cache
def load(name: str) -> Panel:
    """Mapped from disk, so many workers share one copy in memory."""
    if name == "US":
        return _american()
    folder = FOLDER / name
    if name not in UNIVERSES:
        raise ValueError(f"no list named {name!r}; there are {', '.join((*UNIVERSES, 'US'))}")
    if not (folder / "about.json").exists():
        raise FileNotFoundError(f"{lake.rel(folder)} is missing; run: uv run va factory build")
    about = json.loads((folder / "about.json").read_text(encoding="utf-8"))
    arrays = {p.stem: np.load(p, mmap_mode="r") for p in folder.glob("*.npy")}
    if about.get("id") != _identity(about, arrays):
        raise ValueError(f"{lake.rel(folder)} was built by other code or at other costs, or only half of it was; run: uv run va factory build")

    def named(prefix: str) -> dict[str, np.ndarray]:
        return {k.removeprefix(prefix): v for k, v in arrays.items() if k.startswith(prefix)}
    return Panel(name, pd.DatetimeIndex(about["days"]), about["shares"], named("field."), arrays["member"], arrays["trade_open"], arrays["trade_close"],
                 arrays["dead"], arrays["bench"], named("parked."), about["first"], about["id"])
