import type { Quote } from "@/lib/prices/contract"
import type { Market, Stage } from "@/lib/schemas"

/** A share held, as published: its close, its weight in the book and the price at which it is sold. */
export type Holding = { market: Market; ticker: string; price: number; weight_pct: number; stop: number | null }
export type Quotes = Record<string, Quote | undefined>

/**
 * A holding in won: against its published value (`since`), and against the close before the latest session (`today`).
 * A US share moves with the exchange rate too; `usdkrw` is the rate it was published at. `today` is null without a price.
 */
export function moveOf(h: Pick<Holding, "market" | "ticker" | "price">, quotes: Quotes, usdkrw: number): { since: number; today: number | null } {
  const quote = quotes[h.ticker]
  if (!quote) return { since: 1, today: null }
  const rate = h.market === "US" ? quotes.USDKRW : undefined
  return {
    since: (quote.price / h.price) * (rate ? rate.price / usdkrw : 1),
    today: quote.previous ? (quote.price / quote.previous) * (rate?.previous ? rate.price / rate.previous : 1) - 1 : null,
  }
}

/** A share held, with the return the model book published for it: fees and the exchange rate at purchase are in it. */
export type Returned = Pick<Holding, "market" | "ticker" | "price"> & { return_pct: number }

/** That return at the latest price. The price paid alone would not do: it leaves out fees, and for a US share the exchange rate. */
export const returnNow = (h: Returned, quotes: Quotes, usdkrw: number) => ((1 + h.return_pct / 100) * moveOf(h, quotes, usdkrw).since - 1) * 100

export type BookNow = { value: number; since: number; today: number; up: number; down: number }

/** The book at the latest prices. What is not a share (cash, the parked index) stays at its published value. Null until there are prices. */
export function bookNow(holdings: Holding[], nav: number, quotes: Quotes, usdkrw: number): BookNow | null {
  const held = holdings.reduce((sum, h) => sum + h.weight_pct, 0)
  let now = 100 - held, before = 100 - held, up = 0, down = 0, priced = 0
  for (const h of holdings) {
    const move = moveOf(h, quotes, usdkrw), value = h.weight_pct * move.since, quote = quotes[h.ticker]
    now += value
    before += value / (1 + (move.today ?? 0))
    if (!quote?.previous) continue
    priced++
    if (quote.price > quote.previous) up++
    else if (quote.price < quote.previous) down++
  }
  return priced ? { value: (nav * now) / 100, since: now - 100, today: (now / before - 1) * 100, up, down } : null
}

/** How far the price may fall before the stop, in % of the price; zero or less is at or below it. */
export const roomTo = (stop: number, price: number) => (1 - stop / price) * 100
/** A room this small can be gone within a day. */
export const NEAR = 3

export type Placed = { market: Market; name: string; weight_pct: number; industry: string | null; stage: Stage | null; rs: number | null }
export type Slice = { market: Market; industry: string | null; stage: Stage | null; rs: number | null; weight: number; names: string[] }

/** The book by industry, largest first. A US and a Korean industry of one name stay apart: their strength differs. */
export function byIndustry(rows: Placed[]): Slice[] {
  const found = new Map<string, Slice>()
  for (const r of rows) {
    const key = r.industry ? `${r.market}:${r.industry}` : ""
    const slice = found.get(key) ?? { market: r.market, industry: r.industry, stage: r.stage, rs: r.rs, weight: 0, names: [] }
    slice.weight += r.weight_pct
    slice.names.push(r.name)
    found.set(key, slice)
  }
  return [...found.values()].sort((a, b) => Number(!a.industry) - Number(!b.industry) || b.weight - a.weight)
}

/** More than this in one industry stands or falls with it. */
export const CROWDED = 100 / 3
export const crowded = (slices: Slice[]) => slices.find((s) => s.industry && s.weight > CROWDED) ?? null
