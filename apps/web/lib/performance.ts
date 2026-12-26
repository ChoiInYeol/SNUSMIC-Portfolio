import { A_YEAR, fallsFrom, measure } from "./ranges.ts"

/** What a line of daily values did, and how it compares with another one from any first day on. Rates are % a year, leads %p. */
const DAY = 86_400_000
export const yearsBetween = (from: string, to: string) => (Date.parse(to) - Date.parse(from)) / DAY / 365.25
const yearly = (values: number[], from: number, to: number, years: number) => ((values[to]! / values[from]!) ** (1 / years) - 1) * 100

/** For each first day, the line's yearly growth less the index's, both held to the last day. Null where that is too short for a yearly rate. */
export function leadByStart(dates: string[], line: number[], index: number[]): (number | null)[] {
  const last = dates.length - 1
  return dates.map((day, i) => {
    const years = yearsBetween(day, dates[last]!)
    return years < A_YEAR ? null : yearly(line, i, last, years) - yearly(index, i, last, years)
  })
}

/** On how many first days a yearly rate can be given, and the share of them (in %) on which the line was ahead. */
export function aheadOf(leads: (number | null)[]): { starts: number; share: number } {
  const known = leads.flatMap((lead) => lead ?? [])
  return { starts: known.length, share: (known.filter((lead) => lead > 0).length / known.length) * 100 }
}

export type Held = { years: number; starts: number; apart: number; ahead: number; low: number; mid: number; high: number }

/**
 * The leads over every stretch of so many years: how often the line was ahead, the median, and the range of the middle 80%.
 * Stretches a day apart are nearly the same one; `apart` is how many fit without overlapping, which is how much evidence there is.
 */
export function heldFor(dates: string[], line: number[], index: number[], years: number): Held | null {
  const leads: number[] = []
  let end = 0
  for (let i = 0; i < dates.length; i++) {
    const until = `${Number(dates[i]!.slice(0, 4)) + years}${dates[i]!.slice(4)}`
    while (end < dates.length && dates[end]! < until) end++
    if (end === dates.length) break
    leads.push(yearly(line, i, end, years) - yearly(index, i, end, years))
  }
  if (!leads.length) return null
  const sorted = [...leads].sort((a, b) => a - b), at = (share: number) => sorted[Math.round(share * (sorted.length - 1))]!
  return {
    years, starts: leads.length, apart: Math.floor(yearsBetween(dates[0]!, dates.at(-1)!) / years + 0.01),
    ahead: (leads.filter((lead) => lead > 0).length / leads.length) * 100, low: at(0.1), mid: at(0.5), high: at(0.9),
  }
}

/** Change over each calendar year, in %; the first counts from the first day. */
export function byYear(dates: string[], values: number[]): Record<string, number> {
  const out: Record<string, number> = {}
  let start = 0
  dates.forEach((day, i) => {
    const year = day.slice(0, 4)
    if (dates[i + 1]?.slice(0, 4) === year) return
    out[year] = (values[i]! / values[start]! - 1) * 100
    start = i
  })
  return out
}

export type Past = { early: number; late: number; mdd: number; now: number; /** On how many days it lost more than a tenth. */ crashes: number }
/** What a daily line did in 2020~2023 and since: two markets that were nothing alike, told apart on every page. Yearly rates and falls in %. */
export function pastOf(dates: string[], values: number[]): Past {
  const last = dates.length - 1, turn = dates.findIndex((day) => day >= "2024") - 1, rate = (from: number, to: number) => measure(dates, values, from, to)!
  return {
    early: rate(0, turn).cagr!, late: rate(turn, last).cagr!, mdd: rate(0, last).mdd, now: fallsFrom(values, 0)[last]!,
    crashes: values.filter((value, i) => i > 0 && value / values[i - 1]! < 0.9).length,
  }
}

export type Fall = { peak: number; low: number; /** The day the old high was reached again; null while it is not. */ back: number | null; depth: number }

/** The deepest falls from a high until that high was back, deepest first. */
export function worstFalls(values: number[], most: number): Fall[] {
  const falls: Fall[] = []
  let peak = 0, low = 0
  const close = (back: number | null) => { if (low > peak) falls.push({ peak, low, back, depth: (values[low]! / values[peak]! - 1) * 100 }) }
  values.forEach((value, i) => {
    if (value >= values[peak]!) { close(i); peak = low = i }
    else if (value < values[low]! || low === peak) low = i
  })
  close(null)
  return [...falls].sort((a, b) => a.depth - b.depth).slice(0, most)
}

/** Paying in: so much at the start, then every month on its first day, and 1M won more a month every two years. */
export type Plan = { first: number; monthly: number }
const STEP = 1_000_000, STEP_MONTHS = 24
/** What the chart compares: 10M won at the start, then 1M a month. */
export const SAVINGS: Plan = { first: 10_000_000, monthly: 1_000_000 }
/** The mock account: 50M won and the first monthly payment together, then 2M a month. */
export const ACCOUNT: Plan & { start: string } = { start: "2023-07-03", first: 52_000_000, monthly: 2_000_000 }
/** What the `n`th monthly payment is, counted from the start. */
const payment = ({ monthly }: Plan, n: number) => monthly + STEP * Math.floor(n / STEP_MONTHS)

export function payIns(dates: string[], from: number, to = dates.length - 1, plan = SAVINGS): { day: number; amount: number }[] {
  const paid = [{ day: from, amount: plan.first }]
  for (let i = from + 1; i <= to; i++) if (dates[i]!.slice(0, 7) !== dates[i - 1]!.slice(0, 7)) paid.push({ day: i, amount: payment(plan, paid.length) })
  return paid
}

/** For each first day, how much more the line made of the money paid in than the index did by the last day, in %. */
export function payLeadByStart(dates: string[], line: number[], index: number[]): (number | null)[] {
  const last = dates.length - 1, months = payIns(dates, 0).slice(1).map((p) => p.day)
  return dates.map((day, i) => {
    if (yearsBetween(day, dates[last]!) < A_YEAR) return null
    let units = SAVINGS.first / line[i]!, other = SAVINGS.first / index[i]!, n = 1
    for (const month of months) if (month > i) {
      const amount = payment(SAVINGS, n++)
      units += amount / line[month]!
      other += amount / index[month]!
    }
    return ((units * line[last]!) / (other * index[last]!) - 1) * 100
  })
}

/** What the money paid in since `from` was worth each day; null before it. Without a line, the money itself. */
export function worthOf(dates: string[], from: number, line?: number[], plan = SAVINGS): (number | null)[] {
  const paid = payIns(dates, from, dates.length - 1, plan)
  let next = 0, units = 0
  return dates.map((_, i) => {
    if (i < from) return null
    const price = line ? line[i]! : 1
    if (paid[next]?.day === i) units += paid[next++]!.amount / price
    return units * price
  })
}

/** The yearly rate at which the money paid in would have grown to `worth` by day `to`, in %: later money counts for less time. */
export function rateOf(dates: string[], paid: { day: number; amount: number }[], to: number, worth: number): number | null {
  if (yearsBetween(dates[paid[0]!.day]!, dates[to]!) < A_YEAR) return null
  const flows = paid.map(({ day, amount }) => ({ amount, years: yearsBetween(dates[day]!, dates[to]!) }))
  let low = -0.99, high = 10
  for (let i = 0; i < 60; i++) {
    const rate = (low + high) / 2
    if (flows.reduce((sum, { amount, years }) => sum + amount * (1 + rate) ** years, 0) < worth) low = rate
    else high = rate
  }
  return low * 100
}
