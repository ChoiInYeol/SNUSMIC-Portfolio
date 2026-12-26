import "server-only"

import { ideasData } from "@/lib/ideas"
import type { Close, Market } from "@/lib/schemas"
import { shareOf } from "@/lib/universe"

import type { Quote } from "./contract.ts"
import { INSTRUMENTS, isInstrument } from "./instruments.ts"
import { closeBefore } from "./session.ts"
import { quotes } from "./yahoo.ts"

/** What the indices last closed at. Not the won: it trades past midnight, so the day of its price is Yahoo's to tell. */
const { KOSPI, KOSDAQ, SP500, NASDAQ100 } = ideasData.indices
const CLOSES: Record<string, readonly Close[]> = { KOSPI, KOSDAQ, SP500, NASDAQ100 }

type Known = { key: string; symbol: string; market: Market }
/** What a key is called at the source. Keys that are not on the site are left out. */
export const knownOf = (keys: string[]): Known[] => keys.flatMap((key) => {
  const { symbol, market } = isInstrument(key) ? INSTRUMENTS[key] : (shareOf(key) ?? { symbol: null, market: "KR" as const })
  return symbol ? [{ key, symbol, market }] : []
})

/** The latest price of each. One without a trade is left out; throws when the source does not answer. */
export async function latest(known: Known[]): Promise<Record<string, Quote>> {
  const found = await quotes(known.map((k) => k.symbol)), out: Record<string, Quote> = {}
  for (const { key, symbol, market } of known) {
    const quote = found.get(symbol)
    if (quote) out[key] = { ...quote, previous: closeBefore(market, quote, CLOSES[key]) }
  }
  return out
}
