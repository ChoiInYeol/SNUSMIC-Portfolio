import type { Earned, Followed, IdeaItem, Ideas, Purchase, Sold } from "@/lib/schemas"

import { moveOf, type Quotes } from "./book.ts"
import { date, num, pct, price } from "./format.ts"
import { monthDay } from "./moments.ts"
import { INSTRUMENTS } from "./prices/instruments.ts"

/**
 * What the shares of a strategy have made since they entered its portfolio, and what the same money would have made elsewhere. The
 * pages and the bot say it in the words of a broker's model portfolio: 편입 and 편출, 현재 수익률 while a share is held and 실현 수익률
 * once it is sold, 벤치마크. The figures are those of verdict/portfolio/signals.py.
 */
export type FundOf = Purchase["index"]
export const fundOf = (index: FundOf) => `${INSTRUMENTS[index].name} ETF`
/** Which ETF that is (verdict/prices/indices.py). */
export const ETFS: Record<FundOf, string> = { KOSPI: "KODEX 코스피TR", SP500: "SPY", NASDAQ100: "QQQ" }

/** What the published figures stand on. */
export type Levels = Pick<Ideas, "indices" | "usdkrw">
/** What a strategy holds, with the purchase it came in by. */
export const entryOf = ({ market, ticker, name, price, signal }: Pick<IdeaItem, "market" | "ticker" | "name" | "price" | "signal">): Purchase | null =>
  signal && { market, ticker, name, status: signal.entry_date ? "held" : "waiting", exit_date: null, last: price, ...signal }
/** A held share up to the price now: what was published, carried on with the price, the won and the index. */
export function upToNow<T extends Purchase>(p: T, quotes: Quotes, { indices, usdkrw }: Levels): T {
  if (p.status !== "held" || p.last === null) return p
  const on = (made: number | null, held: Parameters<typeof moveOf>[0]) => (made === null ? null : ((1 + made / 100) * moveOf(held, quotes, usdkrw).since - 1) * 100)
  return {
    ...p, last: quotes[p.ticker]?.price ?? p.last, return_pct: on(p.return_pct, { ...p, price: p.last }),
    index_pct: on(p.index_pct, { market: INSTRUMENTS[p.index].market, ticker: p.index, price: indices[p.index][1].close }),
  }
}

/** "08.21", or "2025.08.21" for a day of another year than the last close. */
export const dayBy = (day: string, asOf: string) => (day.slice(0, 4) === asOf.slice(0, 4) ? monthDay(day) : date(day))

/** The purchase of a held share in a line; null before its first open. One from before the strategy was published is the backtest's. */
export function entryText(p: Purchase, { as_of, record: { since } }: Pick<Followed, "as_of" | "record">): string | null {
  if (!p.entry_date) return null
  const told = since !== null && p.day >= since ? "" : "(백테스트)"
  return `편입일 ${dayBy(p.entry_date, as_of)}${told}, 편입가 ${price(p.price, p.market)}, 현재 수익률 ${pct(p.return_pct)}${p.index_pct === null ? "" : `, 벤치마크(${fundOf(p.index)}) ${pct(p.index_pct)}`}`
}

/** What a strategy did before its first published decision is; null when none of these days is of that time. */
export const earlyText = (days: (string | null | undefined)[], since: string) =>
  days.some((day) => day && day < since) ? `${date(since)} 공개 전의 편입과 편출은 같은 규칙을 과거 시세에 적용한 백테스트입니다.` : null

/** From when on the whole is counted, and that a part of it is the backtest when that was before the strategy was published. */
export const sinceText = ({ day, entry_date }: Earned, asOf: string, published: string) => `${dayBy(entry_date, asOf)} 편입 이후${day < published ? ", 백테스트 포함" : ""}`
/** What a strategy has made since the first of what it holds now came in, beside ETFs of its indexes, in a line; null before the first open. */
export function earnedText({ as_of, signal, record: { since } }: { as_of: string; signal: Earned | null; record: Pick<Followed["record"], "since"> }): string | null {
  if (!signal) return null
  const beside = signal.indexes.flatMap(({ key, return_pct }) => (return_pct === null ? [] : [`${fundOf(key)} ${pct(return_pct)}`]))
  return `누적 수익률 ${pct(signal.return_pct)}(${sinceText(signal, as_of, since ?? as_of)})${beside.length ? `. 벤치마크 ${beside.join(", ")}` : ""}`
}
/** What the shares sold within a year have brought. */
export const winsOf = ({ scored, won }: Sold) => ({ rate: `${num((100 * won) / scored)}%`, of: `${num(scored)}종목 중 ${num(won)}종목`, count: num(scored) })

/** What a sum has become, in won. */
export const grown = (won: number, made: number) => won * (1 + made / 100)
/** The same money kept elsewhere meanwhile, as cash and in the index funds. `against`: by how much it did better than the strategy, in won; below zero, what the reader has missed. */
export const elsewhere = ({ return_pct, indexes }: Earned, won: number) =>
  [{ name: "현금", made: 0 as number | null }, ...indexes.map((i) => ({ name: fundOf(i.key), made: i.return_pct }))]
    .flatMap(({ name, made }) => (made === null ? [] : [{ name, made, worth: grown(won, made), against: (won * (made - return_pct)) / 100 }]))
