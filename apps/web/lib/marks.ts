import "server-only"

import { ideasData, marketData, universeData } from "@/lib/data"
import type { Marks } from "@/lib/screen"

/** Shares with club reports, shares the model holds, and today's candidates. A share on two lists counts as the stronger. */
export const marks: Marks = {
  reports: new Set(universeData.shares.flatMap((s) => (s.reports ? s.ticker : []))),
  held: new Set(marketData.book.positions.map((p) => p.ticker)),
  ideas: new Map([
    ...ideasData.lists.flatMap((l) => l.waiting.map((i) => [i.ticker, "매수 대기"] as const)),
    ...ideasData.lists.flatMap((l) => l.items.map((i) => [i.ticker, "매수 후보"] as const)),
  ]),
}

/** The same for a few shares: a page sends no more than it shows. */
export function marksOf(tickers: string[]): Marks {
  const { reports, held, ideas } = marks
  return { reports: new Set(tickers.filter((t) => reports.has(t))), held: new Set(tickers.filter((t) => held.has(t))), ideas: new Map(tickers.flatMap((t) => (ideas.has(t) ? [[t, ideas.get(t)!] as const] : []))) }
}
