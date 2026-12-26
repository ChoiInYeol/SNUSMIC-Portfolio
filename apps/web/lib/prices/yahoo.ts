import { z } from "zod"

import type { History, Quote } from "./contract.ts"

/**
 * Prices from Yahoo's public chart service, asked for when a reader opens a page and never stored. It is unofficial:
 * it can change or refuse without notice, so every caller must have something to show without it.
 */
const HOST = "https://query1.finance.yahoo.com"
const TIMEOUT = 6_000
export const SPARK_LIMIT = 20 // symbols per request; more is refused
const DAY = 86_400

const maybe = z.number().nullable()
const Meta = z.object({
  symbol: z.string(), longName: z.string().nullish(), currency: z.string().nullish(), gmtoffset: z.number(),
  regularMarketPrice: z.number().optional(), regularMarketTime: z.number().optional(),
  chartPreviousClose: z.number().nullish(), previousClose: z.number().nullish(),
})
const Series = z.object({
  meta: Meta,
  timestamp: z.array(z.number()).optional(),
  indicators: z.object({ quote: z.array(z.object({
    open: z.array(maybe).optional(), high: z.array(maybe).optional(), low: z.array(maybe).optional(), close: z.array(maybe).optional(), volume: z.array(maybe).optional(),
  })).min(1) }),
})
type Series = z.infer<typeof Series>
const Chart = z.object({ chart: z.object({ result: z.array(Series).min(1) }) })
const SparkSeries = Series.partial({ indicators: true })
type SparkSeries = z.infer<typeof SparkSeries>
const Spark = z.object({ spark: z.object({ result: z.array(z.object({ symbol: z.string(), response: z.array(SparkSeries).min(1) })) }) })

/** Yahoo has no such symbol: asking again will not help. */
export class UnknownSymbol extends Error {}

async function ask(path: string, params: Record<string, string>): Promise<unknown> {
  const response = await fetch(`${HOST}${path}?${new URLSearchParams(params)}`, { cache: "no-store", signal: AbortSignal.timeout(TIMEOUT) })
  if (response.status === 404) throw new UnknownSymbol(path)
  if (!response.ok) throw new Error(`Yahoo answered HTTP ${response.status}`)
  return response.json()
}

type Bar = { day: number; open: number; high: number; low: number; close: number; volume: number }
/** Yahoo sends 137.9199981689453 for 137.92. */
const clean = (value: number) => Number(value.toPrecision(7))

/** Bars that hold a price, by the exchange's calendar day. A day Yahoo has not filled in yet comes as nulls or zeros. */
export function bars({ meta, timestamp = [], indicators }: Series): Bar[] {
  const { open = [], high = [], low = [], close = [], volume = [] } = indicators.quote[0]!
  return timestamp.flatMap((time, i) => {
    const [o, h, l, c] = [open[i], high[i], low[i], close[i]]
    if (!o || !h || !l || !c) return []
    return [{ day: Math.floor((time + meta.gmtoffset) / DAY), open: o, high: h, low: l, close: c, volume: volume[i] ?? 0 }]
  })
}

/** Bars of a few minutes added up to one a day. */
export function daily(minutes: Bar[]): Bar[] {
  const out: Bar[] = []
  for (const bar of minutes) {
    const last = out.at(-1)
    if (last?.day !== bar.day) { out.push({ ...bar }); continue }
    last.high = Math.max(last.high, bar.high)
    last.low = Math.min(last.low, bar.low)
    last.close = bar.close
    last.volume += bar.volume
  }
  return out
}

/**
 * The daily bars, with the last days Yahoo has not filled in yet (often the session that just ended) built from
 * 15-minute bars. A share's days without volume are left out: they repeat the price before a halt or a missed bar.
 * Minutes stop short of the closing auction, so the last two closes come from the prices Yahoo states for them.
 */
export function joined(history: Series, recent: Series): Bar[] {
  const counted = !/^\^|=X$/.test(history.meta.symbol) // indices and currencies have no volume of their own
  const past = bars(history).filter((bar) => !counted || bar.volume > 0)
  const held = new Set(past.map((bar) => bar.day))
  const first = past[0]?.day ?? 0
  const added = daily(bars(recent)).filter((bar) => !held.has(bar.day) && bar.day > first)
  const all = [...past, ...added].sort((a, b) => a.day - b.day)
  const { regularMarketPrice: price, regularMarketTime: at, previousClose: previous } = recent.meta
  const last = all.at(-1), before = all.at(-2)
  if (last && price && at && Math.floor((at + recent.meta.gmtoffset) / DAY) === last.day) {
    close(last, price)
    if (before && previous && added.includes(before)) close(before, previous)
  }
  return all
}

function close(bar: Bar, price: number) {
  bar.close = price
  bar.high = Math.max(bar.high, price)
  bar.low = Math.min(bar.low, price)
}

export async function history(ticker: string, symbol: string, since: Date): Promise<History> {
  const path = `/v8/finance/chart/${encodeURIComponent(symbol)}`
  const seconds = (at: number) => String(Math.floor(at / 1000))
  const [long, short] = await Promise.all([
    ask(path, { period1: seconds(since.getTime()), period2: seconds(Date.now() + DAY * 1000), interval: "1d" }).then((json) => Chart.parse(json).chart.result[0]!),
    ask(path, { range: "5d", interval: "15m" }).then((json) => Chart.parse(json).chart.result[0]!),
  ])
  const all = joined(long, short)
  const last = all.at(-1)
  if (!last) throw new UnknownSymbol(symbol)
  const column = (key: keyof Bar) => all.map((bar) => clean(bar[key]))
  return {
    ticker, name: long.meta.longName ?? null, currency: short.meta.currency ?? long.meta.currency ?? "", price: clean(last.close),
    previous: all.length > 1 ? clean(short.meta.previousClose ?? all.at(-2)!.close) : null,
    at: short.meta.regularMarketTime ?? last.day * DAY,
    day: all.map((bar) => bar.day), open: column("open"), high: column("high"), low: column("low"), close: column("close"), volume: all.map((bar) => Math.round(bar.volume)),
  }
}

const HOLD = 20_000 // ms
const held = new Map<string, { quote: Quote | null; at: number }>()

/**
 * The latest price of each symbol. A symbol Yahoo does not know, or has no trade for, is left out. An answer serves
 * every request of the next seconds: pages share most of their symbols, and however a request is worded, Yahoo is
 * asked for a symbol no more often than that.
 */
export async function quotes(symbols: string[], now = Date.now()): Promise<Map<string, Quote>> {
  const wanted = symbols.filter((symbol) => now - (held.get(symbol)?.at ?? -Infinity) >= HOLD)
  const batches = Array.from({ length: Math.ceil(wanted.length / SPARK_LIMIT) }, (_, i) => wanted.slice(i * SPARK_LIMIT, (i + 1) * SPARK_LIMIT))
  await Promise.all(batches.map(async (batch) => {
    const answer = Spark.parse(await ask("/v7/finance/spark", { symbols: batch.join(","), range: "1d", interval: "15m" }))
    const found = new Map(answer.spark.result.map(({ symbol, response }) => [symbol, quoteOf(response[0]!)]))
    for (const symbol of batch) held.set(symbol, { quote: found.get(symbol) ?? null, at: now })
  }))
  return new Map(symbols.flatMap((symbol) => { const quote = held.get(symbol)?.quote; return quote ? [[symbol, quote]] : [] }))
}

function quoteOf({ meta, indicators }: SparkSeries): Quote | null {
  if (!meta.regularMarketPrice || !meta.regularMarketTime) return null
  const previous = meta.previousClose ?? meta.chartPreviousClose
  return {
    price: clean(meta.regularMarketPrice), previous: previous ? clean(previous) : null, at: meta.regularMarketTime,
    day: (indicators?.quote[0]?.close ?? []).flatMap((v) => (v ? [clean(v)] : [])),
  }
}
