"""The account's append-only files (lake.BRONZE_FUNDED), written once each and never changed:

  account.json                              genesis: epoch, frozen config, bootstrap candidates, known report ids
  contributions/{installment:04d}.json      one cash-flow event per installment (the file name is the dedupe key)
  signals/{report_id[:24]}.json             buy reports first observed after the epoch
  sessions/{KR|US}/{date}.json              completed session bars (open/close/ATR) and observed USDKRW
  plans/{KR|US}/{date}/{policy}/rNN.json    next-open order plans frozen after the close; revisions explicit
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
from pathlib import Path

from verdict import lake
from verdict.files import publish_new
from verdict.portfolio.account.rules import (
    ACCOUNT_ID, KST, MARKETS, SCHEMA_VERSION, contribution_amount, contribution_date, first_installment, parse_instant, schedule_anchor,
)
from verdict.prices.calendars import is_trading_day, market_open, next_trading_day
from verdict.prices.clock import closed_bar_end


def bronze_folder() -> Path:
    return lake.BRONZE_FUNDED


def publish_json(path: Path, doc: dict) -> None:
    publish_new(path, json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=1).encode())


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_sha256(doc: dict) -> str:
    """Line-ending independent content hash used for the backtest seed provenance."""
    return hashlib.sha256(json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def load_backtest(seed: dict) -> dict:
    """The Silver backtest artifact a seeded genesis points to, verified against the recorded hash."""
    doc = json.loads((lake.ROOT / seed["artifact"]).read_text(encoding="utf-8"))  # absolute paths pass through /
    if canonical_sha256(doc) != seed["artifact_sha256"] or doc["run_id"] != seed["run_id"]:
        raise ValueError("backtest artifact differs from the one recorded in the genesis seed")
    return doc


def load_bronze() -> dict | None:
    base = bronze_folder()
    if not (base / "account.json").exists():
        return None
    genesis = read_json(base / "account.json")
    if genesis.get("schema_version") != SCHEMA_VERSION or genesis.get("account_id") != ACCOUNT_ID:
        raise ValueError("unexpected funded account genesis")
    epoch = parse_instant(genesis["epoch_at"])
    anchor = schedule_anchor(genesis)
    contributions = [read_json(p) for p in sorted((base / "contributions").glob("*.json"))]
    for n, c in enumerate(contributions, first_installment(genesis)):
        if (c["account_id"], c["installment"]) != (ACCOUNT_ID, n):
            raise ValueError("contributions must be one record per installment, contiguous from the first live one")
        if c["amount_krw"] != contribution_amount(n, genesis["config"]) or \
                c["scheduled_date"] != contribution_date(n, anchor, genesis["config"]).isoformat():
            raise ValueError(f"contribution {n} does not match the frozen schedule")
        parse_instant(c["recorded_at"])
    sessions = {}
    for market in MARKETS:
        # {date}.json is the session record; {date}~NN.json addenda add bars for tickers first seen later.
        for path in sorted((base / "sessions" / market).glob("*.json")):
            doc = read_json(path)
            day = dt.date.fromisoformat(doc["session_date"])
            observed = parse_instant(doc["observed_at"])
            key = (market, doc["session_date"])
            addendum = "~" in path.stem
            if doc["market"] != market or path.stem.split("~")[0] != doc["session_date"] or not is_trading_day(day, market) \
                    or addendum != (key in sessions):
                raise ValueError(f"invalid session record {path.name}")
            if closed_bar_end(market, now=observed) < day:
                raise ValueError(f"session {market} {day} recorded before its bar was complete")
            for ticker, bar in doc["bars"].items():
                if bar is not None and (not isinstance(bar.get("close"), (int, float)) or not math.isfinite(bar["close"]) or bar["close"] <= 0):
                    raise ValueError(f"invalid close {market} {ticker} {day}")
            if not addendum:
                sessions[key] = {**doc, "bars": dict(doc["bars"]), "fx_usdkrw": list(doc["fx_usdkrw"])}
                continue
            if set(doc["bars"]) & set(sessions[key]["bars"]):
                raise ValueError(f"session addendum may not restate recorded bars: {path.name}")
            sessions[key]["bars"].update(doc["bars"])
            sessions[key]["fx_usdkrw"] += doc["fx_usdkrw"]
    signals = [read_json(p) for p in sorted((base / "signals").glob("*.json"))]
    for s in signals:
        if parse_instant(s["observed_at"]) < epoch or s["report_date"] > parse_instant(s["observed_at"]).astimezone(KST).date().isoformat():
            raise ValueError(f"invalid signal availability {s['id']}")
    plans = []
    for path in sorted((base / "plans").glob("*/*/*/r*.json")):
        plan = read_json(path)
        frozen = parse_instant(plan["frozen_at"])
        day = dt.date.fromisoformat(plan["trading_day"])
        basis = sessions.get((plan["market"], plan["basis_session"]))
        if plan["policy_version"] != genesis["config"]["policy_version"] or basis is None:
            raise ValueError(f"plan {plan['plan_id']} has no recorded basis session or wrong policy")
        if frozen >= market_open(day, plan["market"]) or parse_instant(basis["observed_at"]) > frozen:
            raise ValueError(f"plan {plan['plan_id']} was not frozen from available data before its open")
        if day != next_trading_day(dt.date.fromisoformat(plan["basis_session"]), plan["market"]):
            raise ValueError(f"plan {plan['plan_id']} does not target the next real trading day")
        plans.append(plan)
    plans.sort(key=lambda p: (p["market"], p["trading_day"], p["revision"]))
    for previous, plan in zip([None, *plans], plans):
        same = previous and (previous["market"], previous["trading_day"]) == (plan["market"], plan["trading_day"])
        if plan["revision"] != (previous["revision"] + 1 if same else 1) or \
                plan.get("supersedes") != (previous["plan_id"] if same else None):
            raise ValueError(f"plan revisions must be explicit and contiguous: {plan['plan_id']}")
    return {"genesis": genesis, "contributions": contributions, "sessions": sessions, "signals": signals, "plans": plans}
