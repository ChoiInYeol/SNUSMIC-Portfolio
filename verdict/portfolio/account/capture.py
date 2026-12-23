"""One evening of the account: record new reports, closed sessions and due contributions, then freeze the next plans."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import math
from pathlib import Path

import pandas as pd

from verdict import lake
from verdict.backtest import fx
from verdict.portfolio.account.bronze import bronze_folder, canonical_sha256, load_bronze, publish_json, read_json
from verdict.portfolio.account.plans import build_plan, freeze_plan
from verdict.portfolio.account.replay import write
from verdict.portfolio.account.rules import (
    ACCOUNT_ID, ATR_COLUMN, BENCHMARKS, CONFIG, CONTRIBUTION_LEAD, KST, MARKETS, RESTATED, SCHEMA_VERSION, contribution_amount, contribution_date,
    contribution_day_rule, expected_session, first_installment, parse_instant, schedule_anchor,
)
from verdict.prices.calendars import is_trading_day, market_open, next_trading_day
from verdict.prices.clock import closed_bar_end


def report_id(day, ticker, source):
    return hashlib.sha256(f"{day}|{ticker}|{source}".encode()).hexdigest()


NEW_REPORT_DAYS = 7  # a file held longer has been through earlier runs; the slack covers failed ones


def already_held(epoch: dt.datetime, now: dt.datetime) -> set[str]:
    """Report files that cannot be new: held when the account opened, or for over a week.

    report_id hashes the date and the ticker, so correcting either gives an old report a new id, and a rating
    read at last turns it into a buy. The account buys reports it sees for the first time; those are not.
    """
    if not lake.SILVER_REPORT_FIRST_SEEN.exists():
        return set()
    first_seen = json.loads(lake.SILVER_REPORT_FIRST_SEEN.read_text(encoding="utf-8"))["first_seen"]
    since = max(epoch, now - dt.timedelta(days=NEW_REPORT_DAYS)).astimezone(dt.timezone.utc).date().isoformat()
    return {Path(path).name for path, day in first_seen.items() if day < since}


def start_account(*, epoch: dt.datetime, contribution_day: dict, as_of: str, positions: dict, reports: list, policy: dict,
                  seed: dict | None = None) -> dict:
    """Write the genesis. Every caller passes the epoch and contribution-day rule explicitly.

    `seed` (from `seed_from_backtest`) starts the live segment from a backtest end state; its queued signals
    become the bootstrap and its known reports stay known, so nothing is re-signalled or lost at the seam.
    """
    now = epoch
    if now.tzinfo is None:
        raise ValueError("epoch requires a timezone")
    for key in ("atr_period", "atr_mult", "max_positions"):
        if policy.get(key) != CONFIG[key]:
            raise ValueError(f"published W {key} differs from the funded config; a new account epoch is required")
    bootstrap = [{"id": f"bootstrap:{t}", "ticker": t, "market": p.get("market", "KR"), "name": p.get("display_name", t),
                  "source": "bootstrap-published-holding", "clubs": p.get("n_clubs", 1), "report_date": as_of,
                  "observed_at": now.isoformat()} for t, p in sorted(positions.items())]
    known = sorted({report_id(d, t, s) for d, t, s, _ in reports if d.isoformat() <= as_of})
    anchor = None
    if seed:
        if parse_instant(seed["end_at"]) >= now:
            raise ValueError("the backtest seed must end before the live epoch")
        bootstrap, known, anchor = seed.pop("queued_signals"), seed.pop("known_report_ids"), seed["schedule_anchor"]
    genesis = {"schema_version": SCHEMA_VERSION, "account_id": ACCOUNT_ID, "epoch_at": now.isoformat(),
               "as_of": as_of, "config": {**CONFIG, "contribution_day": contribution_day}, "bootstrap": bootstrap,
               "known_report_ids": known, "schedule_anchor": anchor, "seed": seed}
    publish_json(bronze_folder() / "account.json", genesis)
    return genesis


def record_signals(genesis: dict, *, as_of: str, reports: list, ticker_reports: dict, now: dt.datetime) -> int:
    known = set(genesis["known_report_ids"]); added = 0
    seen = already_held(parse_instant(genesis["epoch_at"]), now)
    seen |= {read_json(path)["source"] for path in (bronze_folder() / "signals").glob("*.json")}
    for day, ticker, source, clubs in reports:
        key = report_id(day, ticker, source)
        path = bronze_folder() / "signals" / f"{key[:24]}.json"
        if day.isoformat() > as_of or key in known or source in seen:
            continue
        info = next((r for r in (ticker_reports or {}).get(ticker, []) if Path(r["source_file"]).name == source), {})
        publish_json(path, {"id": key, "ticker": ticker, "source": source, "clubs": clubs, "report_date": day.isoformat(),
                            "observed_at": now.isoformat(), "market": info.get("market", "KR" if ticker.isdigit() else "US"),
                            "name": info.get("display_name", ticker)})
        added += 1
    return added


def _bar(frame: pd.DataFrame | None, day: dt.date, atr_column: str) -> dict | None:
    ts = pd.Timestamp(day)
    if frame is None or ts not in frame.index:
        return None
    row = frame.loc[ts]
    if isinstance(row, pd.DataFrame):
        row = row.iloc[-1]
    def num(key):
        v = row.get(key)
        return float(v) if v is not None and pd.notna(v) and math.isfinite(float(v)) else None
    close = num("close")
    if close is None or close <= 0:
        raise ValueError(f"invalid closing bar {day}")
    return {"open": num("open"), "high": num("high"), "low": num("low"), "close": close,
            "volume": num("volume"), "atr": num(atr_column)}


def _restated(folder: Path, market: str, prices: dict, held: list[dict]) -> dict[str, float]:
    """How many shares of today one share has become since its last recorded close, for each share whose close of that day now reads differently.

    A price source puts every earlier close on the basis of the newest one: after a 5-for-1 split the 10,000 won written down
    yesterday reads 2,000. Recorded bars stay as they were seen, so the ratio is written beside the session that follows.
    A share's last close may be some sessions back (no bar since), or the one it was handed over with when the account
    opened (`held`); a ratio already written after it is not counted again."""
    last = {p["ticker"]: (p["quote_date"], p["last_close"]) for p in held}
    for path in sorted(folder.glob("*.json")):
        session = read_json(path)
        last |= {t: (last[t][0], last[t][1] / ratio) for t, ratio in session.get("restated", {}).items() if t in last}
        last |= {t: (session["session_date"], bar["close"]) for t, bar in session["bars"].items() if bar}
    ratios = {}
    for ticker, (day, close) in last.items():
        frame = prices.get(ticker)
        now = frame["close"].get(pd.Timestamp(day)) if frame is not None else None
        if now is not None and now > 0 and abs(close / now - 1) > RESTATED[market]:
            ratios[ticker] = close / float(now)
    return ratios


def _quoted(universe: list[str], prices: dict, day: dt.date) -> bool:
    """Whether at least half of the shares that still trade have the bar of `day`. The index had one for 2026-12-22 when
    Yahoo had none for any share, and the session went on record empty."""
    last = [bars.index[-1].date() for t in universe if (frame := prices.get(t)) is not None and len(bars := frame.loc[:pd.Timestamp(day)])]
    trading = [d for d in last if (day - d).days <= 7]
    return 2 * sum(d == day for d in trading) >= len(trading)


def record_sessions(market: str, *, universe: list[str], prices: dict, benchmark: pd.Series, fx_series: pd.Series,
                    atr_column: str, now: dt.datetime, after: str | None = None, held: list[dict] = ()) -> dict:
    """Record every completed, data-ready session up to this market's own cutoff. Never a future bar."""
    folder = bronze_folder() / "sessions" / market
    # Addenda ({date}~NN.json) are observations of the same session, not later dates.
    recorded = sorted({read_json(p)["session_date"] for p in folder.glob("*.json")})
    cap = expected_session(market, now)
    bench = benchmark.dropna()
    # `after`: a seeded account's last backtest mark; sessions since then are recorded (closes only, no plans).
    last = recorded[-1] if recorded else after
    window_start = dt.date.fromisoformat(last) if last else cap - dt.timedelta(days=14)
    for ts in bench.index:
        if window_start < ts.date() <= cap and not is_trading_day(ts.date(), market):
            raise ValueError(f"{market} benchmark has a bar on calendar holiday {ts.date()}: fix prices/calendars.py")
    days = [cap] if not last else []
    if last:
        day = dt.date.fromisoformat(last)
        while (day := next_trading_day(day, market)) <= cap:
            days.append(day)
    fx_cap = closed_bar_end("FX", now=now)
    restated = _restated(folder, market, prices, held)
    written = []
    for day in days:
        if pd.Timestamp(day) not in bench.index or not _quoted(universe, prices, day):
            break  # data not ready: later sessions wait too, so fills stay in order
        rates = fx_series.dropna().loc[:pd.Timestamp(min(day, fx_cap))].tail(5)
        doc = {"schema_version": SCHEMA_VERSION, "account_id": ACCOUNT_ID, "market": market,
               "session_date": day.isoformat(), "observed_at": now.isoformat(),
               "bars": {t: _bar(prices.get(t), day, atr_column) for t in sorted(universe)},
               # Sessions written in one evening share one basis: the first of them carries the change.
               "restated": restated if not written else {},
               "fx_usdkrw": [{"date": i.date().isoformat(), "value": float(v)} for i, v in rates.items()]}
        publish_json(folder / f"{day.isoformat()}.json", doc)
        written.append(day.isoformat())
    latest = (written or recorded or [None])[-1]
    if latest and not written:
        # A signal first observed after its basis session was recorded still needs that session's close.
        known = set()
        for path in sorted(folder.glob(f"{latest}*.json")):
            known |= set(read_json(path)["bars"])
        missing = sorted(set(universe) - known)
        if missing:
            day = dt.date.fromisoformat(latest)
            seq = len(list(folder.glob(f"{latest}~*.json"))) + 1
            publish_json(folder / f"{latest}~{seq:02d}.json", {
                "schema_version": SCHEMA_VERSION, "account_id": ACCOUNT_ID, "market": market, "session_date": latest,
                "observed_at": now.isoformat(), "bars": {t: _bar(prices.get(t), day, atr_column) for t in missing},
                "fx_usdkrw": []})
    return {"market": market, "expected_session": cap.isoformat(), "recorded_through": latest,
            "ready": latest == cap.isoformat(), "written": written}


def record_due_contributions(genesis: dict, *, until: dt.datetime, now: dt.datetime) -> list[int]:
    """Record installments whose deposit lands at or before `until` (the latest planned open)."""
    anchor = schedule_anchor(genesis)
    folder = bronze_folder() / "contributions"; added = []; n = first_installment(genesis)
    while True:
        day = contribution_date(n, anchor, genesis["config"])
        if market_open(day, "KR") - CONTRIBUTION_LEAD > until:
            return added
        path = folder / f"{n:04d}.json"
        if not path.exists():
            publish_json(path, contribution_record(genesis, n, day, now))
            added.append(n)
        n += 1


def contribution_record(genesis: dict, n: int, day: dt.date, now: dt.datetime) -> dict:
    return {"schema_version": SCHEMA_VERSION, "account_id": ACCOUNT_ID, "installment": n,
            "amount_krw": contribution_amount(n, genesis["config"]), "scheduled_date": day.isoformat(),
            "recorded_at": now.isoformat(), "rule_status": genesis["config"]["contribution_day"]["status"],
            "rule_label": genesis["config"]["contribution_day"]["label"]}


def capture(*, as_of, positions, prices, core, reports, ticker_reports, policy, now=None, **_) -> dict | None:
    """Capture inputs under the genesis mandate, independently of research reoptimization.

    Does nothing until an operator ran `va account init` (no implicit start).
    `policy` describes today's research run; it never replaces the funded account's frozen config.
    """
    instant = now or dt.datetime.now(dt.timezone.utc)
    if not (bronze_folder() / "account.json").exists():
        return None
    genesis = load_bronze()["genesis"]
    frozen_policy = {key: genesis["config"][key] for key in ("atr_period", "atr_mult", "max_positions")}
    if any(policy.get(key) != value for key, value in frozen_policy.items()):
        logging.getLogger(__name__).warning(
            "Research policy %s differs from funded account %s; continuing with frozen policy %s",
            policy, genesis["account_id"], frozen_policy,
        )
    if fx.usdkrw is None:
        raise ValueError("funded account requires observed USDKRW, not a constant fallback")
    record_signals(genesis, as_of=as_of, reports=reports, ticker_reports=ticker_reports, now=instant)
    bronze = load_bronze()
    atr_column = ATR_COLUMN[genesis["config"]["atr_period"]]
    readiness = {}
    for market in MARKETS:
        held = [p for p in (genesis.get("seed") or {}).get("positions", []) if p["market"] == market]
        universe = [s["ticker"] for s in genesis["bootstrap"] + bronze["signals"] if s["market"] == market] + [p["ticker"] for p in held]
        readiness[market] = record_sessions(market, universe=universe, prices=prices, benchmark=core[BENCHMARKS[market]],
                                            fx_series=fx.usdkrw, atr_column=atr_column, now=instant,
                                            after=(genesis.get("seed") or {}).get("marks", {}).get(market), held=held)
    bronze = load_bronze()
    targets = {}
    for market in MARKETS:
        recorded = sorted(d for m, d in bronze["sessions"] if m == market)
        if recorded:
            targets[market] = market_open(next_trading_day(dt.date.fromisoformat(recorded[-1]), market), market)
    if targets:
        record_due_contributions(genesis, until=max(targets.values()), now=instant)
    for market in sorted(targets, key=targets.get):  # earlier open first: later plans see its reservations
        body = build_plan(load_bronze(), market, instant)
        if body is not None:
            freeze_plan(body, instant)
    write()
    return readiness


def seed_from_backtest(path: Path) -> dict:
    """Explicit live seed: the backtest end state plus its provenance (artifact path, content hash, run id)."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("segment") != "backtest" or doc.get("account_id") != ACCOUNT_ID:
        raise ValueError("not a funded-account backtest artifact")
    end = doc["end_state"]
    path = Path(path).resolve()
    artifact = lake.rel(path) if path.is_relative_to(lake.ROOT) else path.as_posix()
    return {"source": "backtest", "artifact": artifact, "artifact_sha256": canonical_sha256(doc),
            "run_id": doc["run_id"], "availability": doc["availability"], "start_at": doc["start_at"],
            "end_at": doc["end_at"], "schedule_anchor": doc["schedule_anchor"],
            "contribution_day": doc["config"]["contribution_day"], **{k: end[k] for k in (
                "cash_krw", "principal_krw", "nav_krw", "installments_applied", "marks", "positions",
                "queued_signals", "known_report_ids")}}


def init(*, epoch: dt.datetime, contribution_day: str, status: str, now: dt.datetime | None = None,
         seed_path: Path | None = None) -> dict:
    """Operator start. Bootstrap = W holdings published before the epoch; known reports = buy reports so far.

    The epoch must be explicit, timezone-aware, not in the future and at most a day old: an old epoch would
    record months of contributions late and pretend the account existed before anyone decided to start it.
    Subsequent captures use the genesis's frozen ATR/slot policy even if research is reoptimized.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    if epoch.tzinfo is None or not now - dt.timedelta(days=1) <= epoch <= now:
        raise ValueError("--epoch must be a timezone-aware instant within the last 24 hours")
    if seed_path is not None:
        seed = seed_from_backtest(seed_path)
        rule = seed.pop("contribution_day")
        if (rule["day_of_month"], rule["status"]) != (contribution_day_rule(contribution_day, status)["day_of_month"],
                                                      contribution_day_rule(contribution_day, status)["status"]):
            raise ValueError("--contribution-day/--contribution-day-status disagree with the backtest's rule")
        return start_account(epoch=epoch, contribution_day=rule, as_of=epoch.astimezone(KST).date().isoformat(),
                             positions={}, reports=[], seed=seed,
                             policy={k: CONFIG[k] for k in ("atr_period", "atr_mult", "max_positions")})
    rule = contribution_day_rule(contribution_day, status)
    published = json.loads(lake.GOLD_BACKTEST.read_text(encoding="utf-8"))
    if parse_instant(published["generated_at"]) > epoch:
        raise ValueError("published W holdings are newer than the epoch; choose a later epoch")
    positions = {p["ticker"]: {"market": p["market"], "display_name": p["display_name"],
                               "n_clubs": len(p.get("trigger_schools") or []) or 1}
                 for p in published["signals"]["open_positions"]}
    perf = pd.read_csv(lake.GOLD_REPORT_PERFORMANCE, encoding="utf-8-sig", dtype={"ticker": str})
    perf = perf[perf["ticker"].notna() & perf["report_date"].notna() & (perf["rating_class"] == "buy")]
    reports = []
    for row in perf.itertuples():
        try:
            day = dt.date.fromisoformat(str(row.report_date))
        except ValueError:
            continue
        ticker = str(row.ticker).zfill(6) if str(row.market) == "KR" else str(row.ticker)
        reports.append((day, ticker, Path(str(row.source_file)).name, 1))
    return start_account(epoch=epoch, contribution_day=rule, as_of=epoch.astimezone(KST).date().isoformat(),
                         positions=positions, reports=reports,
                         policy={k: CONFIG[k] for k in ("atr_period", "atr_mult", "max_positions")})
