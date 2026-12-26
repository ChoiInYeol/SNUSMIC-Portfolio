import "server-only"

import { strategiesData, universeData } from "@/lib/data"
import type { Marks } from "@/lib/screen"
import { standingOf } from "@/lib/todo"

const stands = strategiesData.flatMap((s) => [...s.items, ...s.waiting].map((i) => i.ticker).concat(s.trades.flatMap((t) => t.sell)).map((ticker) => ({ ticker, state: standingOf(s, ticker)!.state })))
const held = new Set(stands.flatMap(({ ticker, state }) => (state === "next" || state === "listed" ? [] : ticker)))
/** Shares with club reports, shares that one of the strategies holds or is about to trade, and others that one would buy next. */
export const marks: Marks = {
  reports: new Set(universeData.shares.flatMap((s) => (s.reports ? s.ticker : []))),
  held, waiting: new Set(stands.flatMap(({ ticker, state }) => (state === "next" && !held.has(ticker) ? ticker : []))),
}

/** The same for a few shares: a page sends no more than it shows. */
export function marksOf(tickers: string[]): Marks {
  const few = (all: Set<string>) => new Set(tickers.filter((t) => all.has(t)))
  return { reports: few(marks.reports), held: few(marks.held), waiting: few(marks.waiting) }
}
