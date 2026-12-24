import type { Quote } from "@/lib/prices/contract"
import type { Market, Stage } from "@/lib/schemas"

/** A share held, as published: its close and its weight in the whole. */
export type Holding = { market: Market; ticker: string; price: number; weight_pct: number }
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

/** What the holdings have made since they were published and in the latest session, in %. Cash stays as it is. Null until there are prices. */
export function bookNow(holdings: Holding[], quotes: Quotes, usdkrw: number): { since: number; today: number } | null {
  const held = holdings.reduce((sum, h) => sum + h.weight_pct, 0)
  let now = 100 - held, before = 100 - held, priced = 0
  for (const h of holdings) {
    const move = moveOf(h, quotes, usdkrw), value = h.weight_pct * move.since
    now += value
    before += value / (1 + (move.today ?? 0))
    if (move.today !== null) priced++
  }
  return priced ? { since: now - 100, today: (now / before - 1) * 100 } : null
}

export type Placed = { market: Market; weight_pct: number; industry: string | null; stage: Stage | null }
export type Slice = { market: Market; industry: string; stage: Stage | null; weight: number }

/** More than this in one industry stands or falls with it. */
export const CROWDED = 100 / 3
/** The industry that carries more than a third of the money, if there is one. A US and a Korean industry of one name stay apart. */
export function crowded(rows: Placed[]): Slice | null {
  const found = new Map<string, Slice>()
  for (const { market, industry, stage, weight_pct } of rows) {
    if (!industry) continue
    const key = `${market}:${industry}`, slice = found.get(key) ?? { market, industry, stage, weight: 0 }
    slice.weight += weight_pct
    found.set(key, slice)
  }
  return [...found.values()].find((s) => s.weight > CROWDED) ?? null
}
