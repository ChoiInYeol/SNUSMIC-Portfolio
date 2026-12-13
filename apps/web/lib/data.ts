import "server-only"

import clubsJson from "@/data/clubs.json"
import reportsJson from "@/data/reports.json"
import statsJson from "@/data/stats.json"
import strategyJson from "@/data/strategy.json"
import type { WallReport } from "@/components/verdict-wall"
import { defaultView, REPORT_PAGE } from "@/lib/report-rows"
import { ClubsSchema, ReportsSchema, StatsSchema, StrategyPageSchema, type Report } from "@/lib/schemas"

// Parsed once when the build loads this module: invalid data fails `next build`, never a page at runtime.
export const reportsData = ReportsSchema.parse(reportsJson)
export const clubsData = ClubsSchema.parse(clubsJson)
export const statsData = StatsSchema.parse(statsJson)
export const strategyData = StrategyPageSchema.parse(strategyJson)

const labels = new Map(clubsData.clubs.map((c) => [c.key, c.label]))
export const clubLabel = (key: string) => labels.get(key) ?? key

// The strategy the model book follows: the headline, or yesterday's if today's book failed to rebuild.
export const bookStrategy = strategyData.strategies.find((s) => s.key === strategyData.portfolio.strategy)!

/** The wall shows scored calls only (modern buy reports with a date), trimmed to the fields a cell needs. */
export function wallReports(rows: Report[]): WallReport[] {
  return rows
    .filter((r) => r.modern && r.stance === "buy" && r.date)
    .map((r) => ({
      id: r.id, club: r.club, date: r.date!, name: r.name, ticker: r.ticker, bucket: r.bucket, bucket_peak: r.bucket_peak,
      return_pct: r.return_pct, peak_pct: r.peak_pct, target_hit: r.target_hit,
    }))
}

/** The report table's server-rendered first page and the size of its default view; the rest loads in the browser. */
export function reportPreview(rows: Report[]) {
  const view = defaultView(rows)
  return { initial: view.slice(0, REPORT_PAGE), total: view.length }
}
