import type { Market, Report } from "@/lib/schemas"

import { atOrBefore, epochDay, type Daily } from "./bars.ts"

const HORIZON = 730 // days a target is given to be reached, as in the published hit rate
const ROUNDING = 0.002 // the upside is published to 0.1%: closer than this, the two are the same number

export type Call = Pick<Report, "id" | "date" | "stance" | "target" | "upside_pct" | "target_hit" | "days_to_target">
/** A report's target on the chart: a level that runs from the day of the report to the day it was reached, or for 24 months. Daily indices. */
export type TargetLine = { from: number; to: number; price: number; reached: boolean }

/**
 * Where a target sits on the chart's own prices. The published upside is a pure ratio to the close of its day, so it
 * survives splits and rights issues that the chart and the pipeline adjust for differently. American closes in the
 * pipeline also leave out dividends, which puts a printed target too high here: then the published number is the level,
 * unless the two are so far apart that the pipeline had rescaled the target as well (its own limits, 0.67 and 1.5).
 */
export function targetPrice(call: Pick<Call, "target" | "upside_pct">, close: number, market: Market): number | null {
  if (call.upside_pct == null) return null
  const level = close * (1 + call.upside_pct / 100), drift = call.target ? level / call.target : 0
  const same = Math.abs(drift - 1) < ROUNDING || (market === "US" && drift > 0.67 && drift < 1.5)
  return same ? call.target : level
}

/** The day a report counts from: its own, or the last one traded before it. -1 when the chart starts later. */
export const dayOf = (daily: Daily, date: string | null) => (date ? atOrBefore(daily.day, epochDay(date)) : -1)

export function targetLine(call: Call, daily: Daily, market: Market): TargetLine | null {
  const from = dayOf(daily, call.date)
  if (from < 0) return null
  const price = targetPrice(call, daily.close[from]!, market)
  if (price == null) return null
  const published = epochDay(call.date!), end = atOrBefore(daily.day, published + HORIZON)
  const reached = Boolean(call.target_hit) && call.days_to_target != null && call.days_to_target <= HORIZON
  if (!reached) return { from, to: end, price, reached }
  // The verdict is the published one; the day is where the chart's own candles touch the line.
  const down = price < daily.close[from]!
  let to = from + 1
  while (to <= end && (down ? daily.low[to]! > price : daily.high[to]! < price)) to++
  return { from, to: to <= end ? to : Math.max(from, atOrBefore(daily.day, published + call.days_to_target!)), price, reached }
}

/** Marks closer than `gap` px become one. `x` ascends; the result holds first and last index of each group. */
export function crowd(x: number[], gap: number): [number, number][] {
  const out: [number, number][] = []
  x.forEach((at, i) => {
    const last = out.at(-1)
    if (last && at - x[last[1]]! < gap) last[1] = i
    else out.push([i, i])
  })
  return out
}
