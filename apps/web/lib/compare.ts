import { atOrBefore } from "./bars.ts"

/** Another market's or index's closes on these days: the last one known on each, null before its first. */
export function onDays(day: number[], close: number[], wanted: number[]): (number | null)[] {
  return wanted.map((d) => close[atOrBefore(day, d)] ?? null)
}

const HELD = 7 // days the last weekly value stands for the week that is not finished yet

/** A weekly index on each day: a straight line between two week ends, which is what a chart draws anyway. Null outside its weeks. */
export function weeklyOnDays(week: number[], values: (number | null)[], wanted: number[]): (number | null)[] {
  return wanted.map((d) => {
    const at = atOrBefore(week, d), from = values[at]
    if (from == null) return null
    const [end, to] = [week[at + 1], values[at + 1]]
    if (end == null || to == null) return d - week[at]! <= HELD ? from : null
    return from + (to - from) * ((d - week[at]!) / (end - week[at]!))
  })
}
