import "server-only"

import clubsJson from "@/data/clubs.json"
import reportsJson from "@/data/reports.json"
import statsJson from "@/data/stats.json"
import strategyJson from "@/data/strategy.json"
import { ClubsSchema, ReportsSchema, StatsSchema, StrategyPageSchema } from "@/lib/schemas"

// Parsed once when the build loads this module: invalid data fails `next build`, never a page at runtime.
export const reportsData = ReportsSchema.parse(reportsJson)
export const clubsData = ClubsSchema.parse(clubsJson)
export const statsData = StatsSchema.parse(statsJson)
export const strategyData = StrategyPageSchema.parse(strategyJson)

const labels = new Map(clubsData.clubs.map((c) => [c.key, c.label]))
export const clubLabel = (key: string) => labels.get(key) ?? key

export const headline = strategyData.strategies.find((s) => s.key === strategyData.headline)!
