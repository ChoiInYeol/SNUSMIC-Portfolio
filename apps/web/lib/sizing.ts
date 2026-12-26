import type { Quotes } from "@/lib/book"
import type { IdeaItem, Market } from "@/lib/schemas"

import { PLACE } from "./moments.ts"

/** Buying costs set aside per order, so the shares counted here can really be paid for. */
export const BUY_COST = 0.003
/** With a tenth of it, up to half of the shares the strategy holds would come to less than one. The evening message counts for the same amount. */
export const DEFAULT_CAPITAL = 100_000_000
const LEAST = 100_000, MOST = 100_000_000_000
/** The sums a reader may name, for where one cannot be read. */
export const LIMITS = "10만원에서 1,000억원 사이"

/** "3000만", "3천만원", "천만원", "1억 5천", "1.5억", "30,000,000", and a bare "3000" (만원). Null when it is not an amount, or not from `least` to the most. */
export function parseAmount(text: string, least = LEAST): number | null {
  const s = text.replace(/[\s,]/g, "").replace(/원$/, "").replace(/(^|억)(?=[천백]만)/g, "$11")
  let won: number
  if (/^\d+(\.\d+)?$/.test(s)) {
    const n = Number(s)
    won = n < 100_000 ? n * 10_000 : n
  } else {
    const m = /^(?:(\d+(?:\.\d+)?)억)?(?:(\d+(?:\.\d+)?)천만?)?(?:(\d+(?:\.\d+)?)백만?)?(?:(\d+(?:\.\d+)?)만)?$/.exec(s)
    if (!s || !m) return null
    won = [1e8, 1e7, 1e6, 1e4].reduce((sum, unit, i) => sum + Number(m[i + 1] ?? 0) * unit, 0)
  }
  won = Math.round(won)
  return won >= least && won <= MOST ? won : null
}

/** 3,000만원, 1억원, 1억 5,000만원, 0원. parseAmount reads it back. */
export function amountText(won: number): string {
  if (!won) return "0원"
  const eok = Math.floor(won / 1e8), man = Math.round((won % 1e8) / 1e4)
  return [eok && `${eok.toLocaleString("ko-KR")}억`, (man || !eok) && `${man.toLocaleString("ko-KR")}만`].filter(Boolean).join(" ") + "원"
}

export type Priced = { market: "KR" | "US"; price: number }
export type Order<T> = T & { shares: number; cost_krw: number }

/** Whole shares that `weight_pct` of the money buys at the last close. */
export function order<T extends Priced>(item: T, weight_pct: number, capital: number, usdkrw: number): Order<T> {
  const each = item.price * (item.market === "US" ? usdkrw : 1) * (1 + BUY_COST)
  const shares = Math.floor(capital * weight_pct / 100 / each + 1e-9)
  return { ...item, shares, cost_krw: Math.round(shares * each) }
}

export type Basis = "now" | "close"
export type Sized<T> = Order<T> & { /** The latest price against the close that chose it, in %. */ moved: number | null }

/** Orders at the latest prices, or at the closes that chose the shares. How a share stands now is told either way. */
export function sized<T extends Priced & { ticker: string; weight_pct: number }>(items: T[], capital: number, usdkrw: number, quotes: Quotes, basis: Basis): Sized<T>[] {
  const rate = (basis === "now" && quotes.USDKRW?.price) || usdkrw
  return items.map((i) => {
    const now = quotes[i.ticker]?.price ?? null
    return { ...order({ ...i, price: (basis === "now" && now) || i.price }, i.weight_pct, capital, rate), moved: now === null ? null : (now / i.price - 1) * 100 }
  })
}

type Item = Pick<IdeaItem, "market" | "rs" | "weight_pct">
export type Group<T> = { key: Market | "FUNDS"; name: string; weight: number; items: T[] }

/** What the money is in: Korean shares, American shares, the all-weather funds. A fund is known by having no RS. A share is held in steps of 1.25%, so quarters of a percent are exact. */
export function groupsOf<T extends Item>(items: T[]): Group<T>[] {
  const own = (key: Market) => ({ key, name: `${PLACE[key]} 종목`, items: items.filter((i) => i.rs !== null && i.market === key) })
  return [own("KR"), own("US"), { key: "FUNDS" as const, name: "올웨더", items: items.filter((i) => i.rs === null) }]
    .filter((g) => g.items.length).map((g) => ({ ...g, weight: Math.round(4 * g.items.reduce((sum, i) => sum + i.weight_pct, 0)) / 4 }))
}
export const weightText = (weight: number) => `${Number(weight.toFixed(2))}%`
/** "올웨더 100%", "미국 종목 75%, 올웨더 25%" */
export const holdsText = (items: Item[]) => groupsOf(items).map((g) => `${g.name} ${weightText(g.weight)}`).join(", ")
export const holdsShares = (items: Item[], market: Market) => items.some((i) => i.rs !== null && i.market === market)

/** An order this large beside a day's trading moves the price: 1% of the middle day. */
export const thin = (o: { cost_krw: number; traded_krw: number | null }) => o.traded_krw != null && o.cost_krw > o.traded_krw / 100
/** Why it is held: the indexes a share is in and its newest report, or what a fund holds. */
export const reasonOf = (i: { rs: number | null; reason: string }) => (i.rs === null ? `${i.reason} ETF` : i.reason)
