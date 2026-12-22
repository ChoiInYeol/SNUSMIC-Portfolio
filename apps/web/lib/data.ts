import "server-only"

import clubsJson from "@/data/clubs.json"
import factoryJson from "@/data/factory.json"
import growthJson from "@/data/growth.json"
import ideasJson from "@/data/ideas.json"
import labJson from "@/data/lab.json"
import marketJson from "@/data/market.json"
import overfitJson from "@/data/overfit.json"
import reportsJson from "@/data/reports.json"
import statsJson from "@/data/stats.json"
import stocksJson from "@/data/stocks.json"
import strategyJson from "@/data/strategy.json"
import trendJson from "@/data/trend.json"
import { defaultView, REPORT_PAGE } from "@/lib/report-rows"
import { ClubsSchema, FactorySchema, GrowthSchema, IdeasSchema, LabSchema, MarketSchema, OverfitSchema, ReportsSchema, StatsSchema, StocksSchema, StrategyPageSchema, TrendSchema, type Report } from "@/lib/schemas"

// Parsed once when the build loads this module: invalid data fails `next build`, never a page at runtime.
export const reportsData = ReportsSchema.parse(reportsJson)
export const clubsData = ClubsSchema.parse(clubsJson)
export const statsData = StatsSchema.parse(statsJson)
export const strategyData = StrategyPageSchema.parse(strategyJson)
export const marketData = MarketSchema.parse(marketJson)
export const stocksData = StocksSchema.parse(stocksJson)
export const ideasData = IdeasSchema.parse(ideasJson)
export const labData = LabSchema.parse(labJson)
export const overfitData = OverfitSchema.parse(overfitJson)
export const factoryData = FactorySchema.parse(factoryJson)
export const growthData = GrowthSchema.parse(growthJson)
export const trendData = TrendSchema.parse(trendJson)

const labels = new Map(clubsData.clubs.map((c) => [c.key, c.label]))
export const clubLabel = (key: string) => labels.get(key) ?? key

// Shares a club has written about: each has a page at /stocks/[ticker].
export const reportedTickers: ReadonlySet<string> = new Set(reportsData.reports.map((r) => r.ticker))

// The strategy the model book follows: the headline, or yesterday's if today's book failed to rebuild.
export const bookStrategy = strategyData.strategies.find((s) => s.key === strategyData.portfolio.strategy)!

/** The wall shows scored calls only (modern buy reports with a date), trimmed to the fields a cell needs. */
/** The report table's server-rendered first page and the size of its default view; the rest loads in the browser. */
export function reportPreview(rows: Report[]) {
  const view = defaultView(rows)
  return { initial: view.slice(0, REPORT_PAGE), total: view.length }
}
