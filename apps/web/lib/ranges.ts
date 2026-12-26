/** Stretches of time a chart can show, and what a series did over one of them. */
export const RANGES = [
  { key: "3M", label: "3개월", days: 92 }, { key: "6M", label: "6개월", days: 183 }, { key: "1Y", label: "1년", days: 366 },
  { key: "3Y", label: "3년", days: 1096 }, { key: "5Y", label: "5년", days: 1827 }, { key: "10Y", label: "10년", days: 3653 }, { key: "ALL", label: "전체", days: Infinity },
] as const
export type RangeKey = (typeof RANGES)[number]["key"]

const DAY = 86_400_000

/** The ranges worth offering for these dates: those that hold a few points and are shorter than the whole. */
export function rangesFor(dates: string[]): RangeKey[] {
  const span = (Date.parse(dates.at(-1)!) - Date.parse(dates[0]!)) / DAY
  return RANGES.filter((r) => r.key === "ALL" || (r.days < span * 0.95 && dates.length - startOf(dates, r.key) >= 8)).map((r) => r.key)
}

/** Index of the first date of the last so many days. */
export function startIn(dates: string[], days: number): number {
  const from = Date.parse(dates.at(-1)!) - days * DAY
  return Math.max(0, dates.findIndex((d) => Date.parse(d) >= from))
}
/** Index of the first date inside the range that ends with the last date. */
export const startOf = (dates: string[], key: RangeKey) => startIn(dates, RANGES.find((r) => r.key === key)!.days)

/** From how many years on a change is given as a yearly rate. */
export const A_YEAR = 0.95

export type Stretch = { change: number; cagr: number | null; mdd: number }

/** Change, yearly growth (from about a year up) and deepest fall between two indices, in %. Null where the series has no two values. */
export function measure(dates: string[], values: (number | null)[], from: number, to: number): Stretch | null {
  let first = -1, last = -1, peak = -Infinity, mdd = 0
  for (let i = from; i <= to; i++) {
    const value = values[i]
    if (value == null) continue
    if (first < 0) first = i
    last = i
    peak = Math.max(peak, value)
    mdd = Math.min(mdd, value / peak - 1)
  }
  if (first < 0 || last === first || !(values[first]! > 0)) return null
  const ratio = values[last]! / values[first]!, years = (Date.parse(dates[last]!) - Date.parse(dates[first]!)) / DAY / 365.25
  return { change: (ratio - 1) * 100, cagr: years >= A_YEAR ? (ratio ** (1 / years) - 1) * 100 : null, mdd: mdd * 100 }
}

/** How far each value stands below the highest one since `from`, in %; null before it and where the series has no value. The lowest one is the MDD `measure` gives. */
export function fallsFrom(values: (number | null)[], from: number): (number | null)[] {
  let peak = 0
  return values.map((value, i) => {
    if (i < from || value == null) return null
    peak = Math.max(peak, value)
    return peak > 0 ? (value / peak - 1) * 100 : null
  })
}

/** Indices of the last day of each year, quarter or month in view (whichever gives the most rows up to `most`), for a table of a chart. */
export function periodEnds(dates: string[], from: number, to: number, most = 36): number[] {
  const units = [(d: string) => d, (d: string) => d.slice(0, 7), (d: string) => `${d.slice(0, 4)}Q${Math.ceil(Number(d.slice(5, 7)) / 3)}`, (d: string) => d.slice(0, 4)]
  for (const unit of units) {
    const ends: number[] = []
    for (let i = from; i <= to; i++) if (i === to || unit(dates[i]!) !== unit(dates[i + 1]!)) ends.push(i)
    if (ends.length <= most || unit === units.at(-1)) return ends
  }
  return []
}
