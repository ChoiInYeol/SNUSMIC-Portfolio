"""market.json, stocks.json, universe.json, sectors.json and rs-history.json: relative strength by share and industry."""
from __future__ import annotations

from verdict.backtest.allweather import SMALLER
from verdict.prices import marcap
from verdict.site.catalog import PARKED
from verdict.site.page import SCHEMA_VERSION, num, pct
from verdict.site.reports import scorecard

LEADERS = 8
FUNDS = PARKED | {small: PARKED[large] for large, small in SMALLER.items()}  # what the all-weather mix is bought with
STANDINGS = ("size", "earnings", "book", "roe", "growth", "foreign", "dividend")  # market/publish.py standings()


def build_market(rs: dict, book: dict, names: dict[tuple[str, str], str]) -> tuple[dict, dict]:
    """Industries with the RS of every share in them, the model book's place among them, and the share list."""
    stocks = [{
        "market": r["market"], "ticker": r["ticker"], "name": names[r["market"], r["ticker"]], "industry": r["industry"] or None, "rs": round(r["rs"]),
        **{k: None if r[k] is None else round(r[k]) for k in ("rs_month_ago", "rs_12m", "rs_6m", "rs_3m", "rs_1m", *STANDINGS)},
        **{k: num(r[k], 1) for k in ("return_1m", "return_3m", "return_12m", "from_high")},
    } for r in rs["stocks"]]
    members: dict[tuple, list[dict]] = {}
    for s in stocks:  # already strongest first
        members.setdefault((s["market"], s["industry"]), []).append(s)
    industries = []
    for g in rs["industries"]:
        own = members[g["market"], g["industry"]]
        industries.append({
            "market": g["market"], "name": g["industry"], "stage": g["stage"], "stocks": len(own),
            "rs": num(g["rs"], 1), "rs_month_ago": num(g["rs_month_ago"], 1), "return_1m": num(g["return_1m"], 1),
            "return_3m": num(g["return_3m"], 1), "strong_pct": pct(sum(s["rs"] >= 80 for s in own), len(own)),
            "spread": [s["rs"] for s in own],
            "leaders": [{"ticker": s["ticker"], "name": s["name"], "rs": s["rs"]} for s in own[:LEADERS]],
        })
    by_ticker = {(s["market"], s["ticker"]): s for s in stocks}
    stage = {(g["market"], g["name"]): g["stage"] for g in industries}
    positions = []
    for p in sorted(book["positions"], key=lambda p: -p["weight_pct"]):
        s = by_ticker.get((p["market"], p["ticker"]), {})
        positions.append({
            "market": p["market"], "ticker": p["ticker"], "name": names.get((p["market"], p["ticker"]), p["name"]),
            "weight_pct": num(p["weight_pct"]), "return_pct": num(p["return_pct"]), "rs": s.get("rs"), "rs_month_ago": s.get("rs_month_ago"),
            "industry": s.get("industry"), "stage": stage.get((p["market"], s.get("industry"))),
        })
    as_of = max(rs["as_of"].values())
    market = {"schema_version": SCHEMA_VERSION, "as_of": as_of, "as_of_by_market": rs["as_of"], "industries": industries,
              "book": {"strategy": book["strategy"], "as_of": book["as_of"], "positions": positions}}
    return market, {"schema_version": SCHEMA_VERSION, "as_of": as_of, "stocks": stocks}


def build_universe(rs: dict, stocks: list[dict], rows: list[dict], names: dict[tuple[str, str], str], boards: dict[str, str]) -> dict:
    """Every share with a page, and the all-weather funds. `symbol` is what Yahoo calls it; a Korean share
    without one is no longer listed."""
    written: dict[tuple, list[dict]] = {}
    for r in rows:
        written.setdefault((r["market"], r["ticker"]), []).append(r)
    ranked = {(s["market"], s["ticker"]): s for s in stocks}
    small = {(s["market"], s["ticker"]): s for s in rs["unranked"]}
    shares = []
    for market, ticker in [*ranked, *sorted(written.keys() - ranked.keys())]:
        calls = written.get((market, ticker), [])
        known = ranked.get((market, ticker)) or small.get((market, ticker)) or {"industry": None}
        suffix = marcap.YAHOO_SUFFIX.get(boards.get(ticker, ""), None) if market == "KR" else ""
        shares.append({
            "market": market, "ticker": ticker, "name": names[market, ticker], "industry": known["industry"], "symbol": None if suffix is None else ticker + suffix,
            "rs": known.get("rs"), "reports": len(calls), "since": min((c["date"] for c in calls if c["date"]), default=None),
        })
    known = {s["ticker"] for s in shares}
    shares += [{"market": "US", "ticker": t, "name": name, "industry": None, "symbol": t, "rs": None, "reports": 0, "since": None}
               for t, name in sorted(FUNDS.items()) if t not in known]
    if len({s["ticker"] for s in shares}) != len(shares):
        raise ValueError("a ticker stands for two shares: pages are addressed by ticker alone")
    return {"schema_version": SCHEMA_VERSION, "as_of": max(rs["as_of"].values()), "shares": shares}


def build_sectors(history: dict, industries: list[dict], shares: list[dict], rows: list[dict]) -> dict:
    """Index levels start at 100 and grow by the mean weekly return of the members, equally weighted."""
    def level(changes: list) -> list:
        out, at = [], None
        for change in changes:
            at = at * (1 + change / 100) if at is not None and change is not None else 100.0 if at is None and change is not None else at
            out.append(num(at, 1))
        return out

    place = {s["ticker"]: (s["market"], s["industry"]) for s in shares}
    written: dict[tuple, list[dict]] = {}
    for r in rows:
        written.setdefault(place[r["ticker"]], []).append(r)
    out = []
    for g in industries:
        past = history[g["market"]]["industries"].get(g["name"])
        if past is None:
            continue
        out.append({"market": g["market"], "name": g["name"], "rs": past["rs"], "breadth": past["breadth"], "index": level(past["change"]),
                    "score": scorecard(written.get((g["market"], g["name"]), []))})
    return {"schema_version": SCHEMA_VERSION, "as_of": max(h["dates"][-1] for h in history.values()),
            "weeks": {m: h["dates"] for m, h in history.items()}, "all": {m: level(h["market"]) for m, h in history.items()}, "industries": out}


def build_rs_history(history: dict) -> dict:
    """Two digits a week per share, "00" for a week without a rank."""
    return {"schema_version": SCHEMA_VERSION, "as_of": max(h["dates"][-1] for h in history.values()),
            "weeks": {m: h["shares"]["dates"] for m, h in history.items()}, "shares": {t: line for h in history.values() for t, line in h["shares"]["rs"].items()}}
