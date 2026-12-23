import type { StrategyPage } from "@/lib/schemas"

type Fill = StrategyPage["portfolio"]["fills"][number]

/** One purchase of the model book and its sale; `exit_date` is null while it is held. */
export type Trade = {
  entry_date: string; entry_price: number
  exit_date: string | null; exit_price: number | null
  return_pct: number | null; reason: string | null
}

export const buyId = (t: Trade) => `buy-${t.entry_date}`
export const sellId = (t: Trade) => `sell-${t.exit_date}`

/**
 * What a held share has cost per piece, fees and exchange rate included: measured from here, the latest price gives the return
 * the model book would publish. From the bare price paid, a US position is off by a point or more.
 */
export const costOf = (held: { price: number; return_pct: number }) => held.price / (1 + held.return_pct / 100)

/** The fills of one share joined into purchases, newest first. */
export function tradesOf(fills: Fill[]): Trade[] {
  const sold = new Map(fills.filter((f) => f.side === "sell").map((f) => [f.entry_date, f]))
  return fills.filter((f) => f.side === "buy").map((buy) => {
    const sale = sold.get(buy.date)
    return { entry_date: buy.date, entry_price: buy.price, exit_date: sale?.date ?? null, exit_price: sale?.price ?? null, return_pct: sale?.return_pct ?? null, reason: sale?.reason ?? null }
  })
}
