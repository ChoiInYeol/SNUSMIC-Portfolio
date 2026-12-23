import { ideasData, industryOf, navData, shareOf, strategyData } from "@/lib/data"
import { weekdayAfter } from "@/lib/moments"
import type { Market, Stage } from "@/lib/schemas"

const { portfolio, account } = strategyData

/** The name people know a share by, and the industry it belongs to with its stage and median RS. */
export function placeOf(market: Market, ticker: string, name: string): { name: string; rs: number | null; industry: string | null; stage: Stage | null; industry_rs: number | null } {
  const share = shareOf(ticker), industry = industryOf(market, share?.industry)
  return { name: share?.name ?? name, rs: share?.rs ?? null, industry: share?.industry ?? null, stage: industry?.stage ?? null, industry_rs: industry?.rs ?? null }
}

/** The model book for the browser: what it holds as of the published closes. */
export const HELD = portfolio.positions.map((p) => ({
  market: p.market, ticker: p.ticker, ...placeOf(p.market, p.ticker, p.name),
  price: p.price, weight_pct: p.weight_pct, stop: p.stop, leaving: p.exit_pending, return_pct: p.return_pct, entry_price: p.entry_price, entry_date: p.entry_date,
}))
export type HeldShare = (typeof HELD)[number]

/** The rate the book's US shares were valued at. Without any, no return depends on it. */
export const BOOK_USDKRW = portfolio.usdkrw ?? ideasData.usdkrw

// The book's own last day, in %, for before the first prices arrive and when none do.
const line = navData.dates.at(-1) === portfolio.as_of ? navData.lines.find((l) => l.key === portfolio.strategy)?.values : undefined
export const DAY_CHANGE = line ? (line.at(-1)! / line.at(-2)! - 1) * 100 : null

/** The session at whose open tonight's decisions are traded. The account's order plans know the holidays. */
export function nextSession(market: Market): string {
  const plan = account && !account.stale ? account.orders.find((o) => o.market === market) : undefined
  return plan?.trading_day ?? (market === "US" ? strategyData.as_of : weekdayAfter(strategyData.as_of)) // New York opens the same evening
}

const signals = ideasData.lists.find((l) => l.key === "signal")!.items.map((i) => ({
  side: "buy" as const, market: i.market, ticker: i.ticker, name: placeOf(i.market, i.ticker, i.name).name, price: i.price, weight_pct: i.weight_pct, note: i.reason, day: nextSession(i.market),
}))
const funded = new Set(portfolio.buy_candidates.filter((b) => b.funded).map((b) => b.ticker))

/** What the last close sends to the next open: shares below their stop are sold, new buy reports are bought. */
export const PENDING = [
  ...HELD.filter((h) => h.leaving).map((h) => ({ side: "sell" as const, market: h.market, ticker: h.ticker, name: h.name, price: h.price, weight_pct: h.weight_pct, note: "손절가 이탈", day: nextSession(h.market) })),
  ...signals.filter((s) => funded.has(s.ticker)),
]
export type Pending = (typeof PENDING)[number]
/** New buy reports the book has no money left for, so it does not buy them. */
export const UNFUNDED: Pending[] = signals.filter((s) => !funded.has(s.ticker))
