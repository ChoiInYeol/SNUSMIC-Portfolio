"""Write the website's page models from the gold layer.

The only writer of apps/web/data/. Each file is shaped for one page, carries schema_version,
and is parsed with zod by the web build (apps/web/lib/schemas.ts), so a bad file fails the build.

  reports.json   every report, one compact row each (home archive, club pages)
  clubs.json     club scorecards and yearly results
  stats.json     what the reports looked like before they doubled
  strategy.json  headline strategy, all variants, model portfolio, the owner's funded account, forward record, robustness
  nav.json       daily value of every strategy and index, and of the funded account beside what was paid in
  market.json    industries by relative strength, where the model book sits among them
  stocks.json    every ranked share, one compact row each
  sectors.json   three years of weeks per industry, and how the clubs' calls on its shares did
  universe.json  every share with a page, ranked or reported: what the search looks through and prices are asked for
  rs-history.json  a year of weekly ranks per share
  lab.json       backtests of relative-strength rules and slot rotation (not the published strategies)

Run after the pipeline: uv run python -m verdict.site.export
"""
from __future__ import annotations

import datetime as dt
import json
import sys

from verdict import lake
from verdict.prices import marcap
from verdict.site.factory import build_factory, build_growth
from verdict.site.lab import build_lab, build_overfit, build_trend
from verdict.site.market import build_market, build_rs_history, build_sectors, build_universe
from verdict.site.page import SCHEMA_VERSION, load, write
from verdict.site.reports import build_reports, build_stats
from verdict.site.strategy import build_nav, build_strategy


def main() -> int:
    dataset = load(lake.GOLD_REPORT_DATASET)
    reports, clubs, rows = build_reports(dataset)
    model = load(lake.GOLD_BACKTEST)
    funded = load(lake.GOLD_FUNDED_ACCOUNT) if lake.GOLD_FUNDED_ACCOUNT.exists() else None
    book = load(lake.GOLD_SOTA_PORTFOLIO)
    strategy = build_strategy(model, book, load(lake.GOLD_FORWARD_RECORD), load(lake.GOLD_ROBUSTNESS), funded)
    stats = build_stats(load(lake.GOLD_REPORT_STATS))
    rs, history = load(lake.GOLD_MARKET_RS), load(lake.GOLD_MARKET_HISTORY)
    market, stocks = build_market(rs, book)
    lab = build_lab(load(lake.GOLD_MARKET_TESTS))
    overfit = build_overfit(load(lake.GOLD_PARAMETERS))
    trend = build_trend(load(lake.GOLD_INDEX_TREND), load(lake.GOLD_MARKET_TESTS))
    factory = build_factory(load(lake.GOLD_FACTORY))
    growth = build_growth(load(lake.GOLD_REPORT_GRAPH), load(lake.GOLD_REPORT_GROWTH), load(lake.GOLD_REPORT_SIGNALS), load(lake.GOLD_REPORT_PATTERNS),
                          [json.loads(line) for line in lake.GOLD_REPORT_TRIALS.read_text(encoding="utf-8").splitlines()])
    ideas = {**load(lake.GOLD_IDEAS), "schema_version": SCHEMA_VERSION}
    ideas["lists"] = [{"decision": [], **group} for group in ideas["lists"]]
    funds = [*trend["parked"], *(i for group in ideas["lists"] for i in (*group["items"], *group["waiting"]) if i["market"] == "US")]
    universe = build_universe(rs, stocks["stocks"], rows, marcap.boards(), funds)
    sectors = build_sectors(history, market["industries"], universe["shares"], rows)
    generated_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for name, payload in (("reports.json", reports), ("clubs.json", clubs), ("stats.json", stats), ("strategy.json", strategy), ("nav.json", build_nav(load(lake.GOLD_NAV), funded)),
                          ("market.json", market), ("stocks.json", stocks), ("universe.json", universe), ("sectors.json", sectors), ("rs-history.json", build_rs_history(history)),
                          ("lab.json", lab), ("overfit.json", overfit), ("ideas.json", ideas), ("trend.json", trend), ("factory.json", factory), ("growth.json", growth)):
        write(name, {**payload, "generated_at": generated_at})
    return 0


if __name__ == "__main__":
    sys.exit(main())
