"""Write the website's page models from the gold layer.

The only writer of apps/web/data/. Each file is shaped for its pages and holds only what they read; the web build parses
it with zod (apps/web/lib/schemas.ts), so a bad file fails the build. The same gold gives the same files.

  reports.json   every report, one compact row each (home archive, club pages)
  clubs.json     club scorecards and yearly results
  stats.json     what the reports looked like before they doubled
  ideas.json     what the strategy holds now, what it decided, and how that has done
  nav.json       daily value of the strategy and of every index beside it, and what trading costs
  market.json    industries by relative strength
  stocks.json    every ranked share, one compact row each
  sectors.json   three years of weeks per industry, and how the clubs' calls on its shares did
  universe.json  every share with a page, ranked or reported: what the search looks through and prices are asked for
  rs-history.json  a year of weekly ranks per share
  lab.json       backtests of relative-strength rules and slot rotation (not the published strategy)
  calendar.json  holidays and unusual hours of the two exchanges, for the clock in the browser

Run after the pipeline: uv run python -m verdict.site.export
"""
from __future__ import annotations

import json
import sys

from verdict import lake
from verdict.prices.calendars import unusual_days
from verdict.site.factory import build_factory, build_growth
from verdict.site.lab import build_lab, build_overfit, build_trend
from verdict.site.market import build_market, build_rs_history, build_sectors, build_universe
from verdict.site.page import load, write
from verdict.site.reports import build_reports, build_stats, share_names
from verdict.site.strategy import build_nav

SINCE = 2026  # no price on the site is older than this


def main() -> int:
    rs, history = load(lake.GOLD_MARKET_RS), load(lake.GOLD_MARKET_HISTORY)
    dataset = load(lake.GOLD_REPORT_DATASET)
    names = share_names(rs, dataset["records"])
    reports, clubs, rows = build_reports(dataset, names)
    stats = build_stats(load(lake.GOLD_REPORT_STATS))
    market, stocks = build_market(rs, names)
    lab = build_lab(load(lake.GOLD_MARKET_TESTS))
    overfit = build_overfit(load(lake.GOLD_PARAMETERS))
    trend = build_trend(load(lake.GOLD_INDEX_TREND), load(lake.GOLD_MARKET_TESTS))
    factory = build_factory(load(lake.GOLD_FACTORY))
    growth = build_growth(load(lake.GOLD_REPORT_GRAPH), load(lake.GOLD_REPORT_GROWTH), load(lake.GOLD_REPORT_SIGNALS), load(lake.GOLD_REPORT_PATTERNS),
                          [json.loads(line) for line in lake.GOLD_REPORT_TRIALS.read_text(encoding="utf-8").splitlines()])
    universe = build_universe(rs, stocks["stocks"], rows, names, load(lake.SILVER_BOARDS))
    sectors = build_sectors(history, market["industries"], universe["shares"], rows)
    for name, payload in (("reports.json", reports), ("clubs.json", clubs), ("stats.json", stats), ("nav.json", build_nav(load(lake.GOLD_NAV))),
                          ("market.json", market), ("stocks.json", stocks), ("universe.json", universe), ("sectors.json", sectors), ("rs-history.json", build_rs_history(history)),
                          ("lab.json", lab), ("overfit.json", overfit), ("ideas.json", load(lake.GOLD_IDEAS)), ("trend.json", trend), ("factory.json", factory), ("growth.json", growth),
                          ("calendar.json", {market: unusual_days(market, SINCE) for market in ("KR", "US")})):
        write(name, payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
