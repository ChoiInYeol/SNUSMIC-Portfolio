import type { NextRequest } from "next/server"

import { ideasData } from "@/lib/ideas"
import type { Quote } from "@/lib/prices/contract"
import { INSTRUMENTS, isInstrument, MAX_KEYS } from "@/lib/prices/instruments"
import { closeBefore, shelfLife } from "@/lib/prices/session"
import { quotes } from "@/lib/prices/yahoo"
import type { Close } from "@/lib/schemas"
import { shareOf } from "@/lib/universe"

/** What the indices last closed at. Not the won: it trades past midnight, so the day of its price is Yahoo's to tell. */
const { KOSPI, KOSDAQ, SP500, NASDAQ100 } = ideasData.indices
const CLOSES: Record<string, readonly Close[]> = { KOSPI, KOSDAQ, SP500, NASDAQ100 }

/** Latest prices: /api/quotes?of=005930,KOSPI,NVDA. Keys that are not on the site are left out of the answer. */
export async function GET(request: NextRequest) {
  const keys = [...new Set((request.nextUrl.searchParams.get("of") ?? "").split(","))].filter(Boolean)
  if (!keys.length || keys.length > MAX_KEYS) return answer({ error: `of: 1 to ${MAX_KEYS} keys` }, 400, 3600)
  const known = keys.flatMap((key) => {
    const { symbol, market } = isInstrument(key) ? INSTRUMENTS[key] : (shareOf(key) ?? { symbol: null, market: "KR" as const })
    return symbol ? [{ key, symbol, market }] : []
  })
  if (!known.length) return answer({ quotes: {} }, 200, 3600)
  try {
    const found = await quotes(known.map((k) => k.symbol))
    const out: Record<string, Quote> = {}
    for (const { key, symbol, market } of known) {
      const quote = found.get(symbol)
      if (quote) out[key] = { ...quote, previous: closeBefore(market, quote, CLOSES[key]) }
    }
    return answer({ quotes: out }, 200, ...shelfLife(known.map((k) => k.market), [30, 10], [900, 3600]))
  } catch (error) {
    console.error("quotes:", error)
    return answer({ error: "unavailable" }, 503, 20)
  }
}

/** Kept at the CDN for `fresh` seconds, then handed out for `stale` more while a new answer is fetched. */
function answer(body: unknown, status: number, fresh: number, stale = 0) {
  return Response.json(body, { status, headers: { "Cache-Control": `public, max-age=0, s-maxage=${fresh}, stale-while-revalidate=${stale}` } })
}
