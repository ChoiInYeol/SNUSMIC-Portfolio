import "server-only"

import clubsJson from "@/data/clubs.json"
import factoryJson from "@/data/factory.json"
import growthJson from "@/data/growth.json"
import ideasJson from "@/data/ideas.json"
import labJson from "@/data/lab.json"
import marketJson from "@/data/market.json"
import navJson from "@/data/nav.json"
import overfitJson from "@/data/overfit.json"
import reportsJson from "@/data/reports.json"
import rsHistoryJson from "@/data/rs-history.json"
import sectorsJson from "@/data/sectors.json"
import statsJson from "@/data/stats.json"
import stocksJson from "@/data/stocks.json"
import strategyJson from "@/data/strategy.json"
import trendJson from "@/data/trend.json"
import { CONTRACT } from "@/lib/contract"
import { defaultView, REPORT_PAGE } from "@/lib/report-rows"
import type { Market, Report } from "@/lib/schemas"

export { shareOf, universeData } from "@/lib/universe"

// Parsed once when the build loads this module: invalid data fails `next build`, never a page at runtime.
export const reportsData = CONTRACT.reports.parse(reportsJson)
export const clubsData = CONTRACT.clubs.parse(clubsJson)
export const statsData = CONTRACT.stats.parse(statsJson)
export const strategyData = CONTRACT.strategy.parse(strategyJson)
export const navData = CONTRACT.nav.parse(navJson)
export const marketData = CONTRACT.market.parse(marketJson)
export const stocksData = CONTRACT.stocks.parse(stocksJson)
export const sectorsData = CONTRACT.sectors.parse(sectorsJson)
export const rsHistoryData = CONTRACT["rs-history"].parse(rsHistoryJson)
export const ideasData = CONTRACT.ideas.parse(ideasJson)
export const labData = CONTRACT.lab.parse(labJson)
export const overfitData = CONTRACT.overfit.parse(overfitJson)
export const factoryData = CONTRACT.factory.parse(factoryJson)
export const growthData = CONTRACT.growth.parse(growthJson)
export const trendData = CONTRACT.trend.parse(trendJson)

const labels = new Map(clubsData.clubs.map((c) => [c.key, c.label]))
export const clubLabel = (key: string) => labels.get(key) ?? key

const ranked = new Map(stocksData.stocks.map((s) => [s.ticker, s]))
/** A share's ranks and returns; undefined for one too small to be ranked. Every share has a `shareOf`. */
export const stockOf = (ticker: string) => ranked.get(ticker)

const industries = new Map(marketData.industries.map((i) => [`${i.market}:${i.name}`, i]))
const sectors = new Map(sectorsData.industries.map((i) => [`${i.market}:${i.name}`, i]))
/** An industry's state now, and its weekly past. Undefined with fewer than five ranked shares. */
export const industryOf = (market: Market, name: string | null | undefined) => industries.get(`${market}:${name}`)
export const sectorOf = (market: Market, name: string | null | undefined) => sectors.get(`${market}:${name}`)

// The strategy the model book follows: the headline, or yesterday's if today's book failed to rebuild.
export const bookStrategy = strategyData.strategies.find((s) => s.key === strategyData.portfolio.strategy)!

/** The report table's server-rendered first page and the size of its default view; the rest loads in the browser. */
export function reportPreview(rows: Report[]) {
  const view = defaultView(rows)
  return { initial: view.slice(0, REPORT_PAGE), total: view.length }
}
