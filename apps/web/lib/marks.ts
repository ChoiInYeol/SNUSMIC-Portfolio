import "server-only"

import { ideasData, universeData } from "@/lib/data"
import type { Marks } from "@/lib/screen"

const { items, waiting } = ideasData
/** Shares with club reports, shares the strategy holds, and shares it would buy next. */
export const marks: Marks = {
  reports: new Set(universeData.shares.flatMap((s) => (s.reports ? s.ticker : []))),
  held: new Set(items.map((i) => i.ticker)), waiting: new Set(waiting.map((i) => i.ticker)),
}

/** The same for a few shares: a page sends no more than it shows. */
export function marksOf(tickers: string[]): Marks {
  const few = (all: Set<string>) => new Set(tickers.filter((t) => all.has(t)))
  return { reports: few(marks.reports), held: few(marks.held), waiting: few(marks.waiting) }
}
