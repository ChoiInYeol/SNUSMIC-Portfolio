import type { History } from "./prices/contract.ts"
import type { Report } from "./schemas.ts"

const DAY = 86_400_000
const LEAD = 90 // days shown before the report, to see what it was written into
const LATE = 14 // the scoring's limit for the first trade after publication
const WATCHED = 730 // the scoring looks for the peak this long

export const dayOf = (iso: string) => Math.round(Date.parse(iso) / DAY)
export const isoOf = (day: number) => new Date(day * DAY).toISOString().slice(0, 10)

/**
 * A share's path around a report, in % of the close on the publication day. The published target is a price of its
 * time, and these prices are adjusted for later splits: compare the target's upside, never its won.
 */
export type CallPath = {
  day: number[]
  change: number[]
  start: number // the publication day, in `day`
  hit: number | null // the day the target was reached
  peak: number // the day of the highest price within 24 months
  high: number // that price, in %
}

export function callPath(history: Pick<History, "day" | "high" | "close">, report: Pick<Report, "date" | "target_hit" | "days_to_target">): CallPath | null {
  if (!report.date) return null
  const published = dayOf(report.date)
  const at = history.day.findIndex((day) => day >= published)
  if (at < 0 || history.day[at]! - published > LATE) return null
  const from = history.day.findIndex((day) => day >= published - LEAD), base = history.close[at]!
  const day = history.day.slice(from), change = history.close.slice(from).map((close) => (close / base - 1) * 100)
  const start = at - from
  let peak = start, high = 0
  for (let i = start + 1; i < day.length && day[i]! <= day[start]! + WATCHED; i++) {
    const value = (history.high[from + i]! / base - 1) * 100
    if (value > high) { high = value; peak = i }
  }
  const reached = report.target_hit && report.days_to_target != null ? day.findIndex((d) => d >= published + report.days_to_target!) : -1
  return { day, change, start, hit: reached < 0 ? null : reached, peak, high }
}

/** Round multiples of the publication price inside a range, for the horizontal lines of a chart with a log scale. */
export function multiples(low: number, high: number): number[] {
  const all = [0.05, 0.1, 0.25, 0.5, 1, 2, 4, 10, 25, 50, 100]
  return all.filter((m) => m >= 1 + low / 100 && m <= 1 + high / 100)
}
