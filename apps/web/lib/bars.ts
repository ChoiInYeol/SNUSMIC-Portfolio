import type { History, Quote } from "@/lib/prices/contract"

/** Daily bars as columns, oldest first, and the same days joined into weeks or months for long stretches of time. */
type Unit = "day" | "week" | "month"
type Columns = Pick<History, "open" | "high" | "low" | "close" | "volume">
export type Daily = Columns & Pick<History, "day">
/** `start` and `end` are the first and last day in each bar, as indices into the daily columns. */
export type Bars = Columns & { unit: Unit; start: number[]; end: number[] }

const DAY = 86_400_000
export const epochDay = (iso: string) => Math.floor(Date.parse(iso) / DAY)
export const isoOf = (day: number) => new Date(day * DAY).toISOString().slice(0, 10)

const BUCKET: Record<Unit, (day: number) => number> = {
  day: (day) => day,
  week: (day) => Math.floor((day + 3) / 7), // Monday to Sunday: day 0 was a Thursday
  month: (day) => { const at = new Date(day * DAY); return at.getUTCFullYear() * 12 + at.getUTCMonth() },
}

export function join(daily: Daily, unit: Unit): Bars {
  const out: Bars = { unit, start: [], end: [], open: [], high: [], low: [], close: [], volume: [] }
  let bucket = NaN
  daily.day.forEach((day, i) => {
    const [high, low, close, volume] = [daily.high[i]!, daily.low[i]!, daily.close[i]!, daily.volume[i]!]
    const key = BUCKET[unit](day), at = out.end.length - 1
    if (key !== bucket) {
      bucket = key
      out.start.push(i); out.end.push(i); out.open.push(daily.open[i]!); out.high.push(high); out.low.push(low); out.close.push(close); out.volume.push(volume)
      return
    }
    out.end[at] = i
    out.high[at] = Math.max(out.high[at]!, high)
    out.low[at] = Math.min(out.low[at]!, low)
    out.close[at] = close
    out.volume[at]! += volume
  })
  return out
}

const LEAST = 2.2 // px: thinner than this, a candle is a line

/** The bar that keeps candles readable when `days` trading days share `width` px: a day, then a week, then a month. */
export function unitFor(days: number, width: number): Unit {
  if (width / days >= LEAST) return "day"
  return (width / days) * 5 >= LEAST ? "week" : "month"
}

/** The mean of the last `n` closes on each day; null until there are that many. */
export function average(close: number[], n: number): (number | null)[] {
  let sum = 0
  return close.map((value, i) => {
    sum += value - (i >= n ? close[i - n]! : 0)
    return i >= n - 1 ? sum / n : null
  })
}

/** Index of the last entry at or before `value` in an ascending list; -1 before the first. */
export function atOrBefore(sorted: number[], value: number): number {
  let low = 0, high = sorted.length
  while (low < high) {
    const middle = (low + high) >> 1
    if (sorted[middle]! <= value) low = middle + 1
    else high = middle
  }
  return low - 1
}

/** The bar that holds a daily index. */
export const barOf = (bars: Bars, index: number) => atOrBefore(bars.start, index)

/** The bars with the latest trade in them: it moves the last day, or opens the session the history does not have yet. */
export function withQuote(daily: Daily, quote: Quote | undefined, day: number): Daily {
  const last = daily.day.length - 1, known = daily.day[last]!
  if (!quote || !(quote.price > 0) || day < known) return daily
  const { price } = quote
  if (day > known) {
    const path = [...quote.day, price]
    return {
      day: [...daily.day, day], open: [...daily.open, path[0]!], high: [...daily.high, Math.max(...path)], low: [...daily.low, Math.min(...path)],
      close: [...daily.close, price], volume: [...daily.volume, 0],
    }
  }
  const moved = (column: number[], value: number) => [...column.slice(0, -1), value]
  return { ...daily, close: moved(daily.close, price), high: moved(daily.high, Math.max(daily.high[last]!, price)), low: moved(daily.low, Math.min(daily.low[last]!, price)) }
}

/** 1,234만, 1.23억: how Korean readers count shares traded. */
export function volumeText(value: number): string {
  if (value >= 1e8) return `${(value / 1e8).toFixed(value >= 1e10 ? 0 : 2)}억`
  if (value >= 1e4) return `${Math.round(value / 1e4).toLocaleString("ko-KR")}만`
  return Math.round(value).toLocaleString("ko-KR")
}
