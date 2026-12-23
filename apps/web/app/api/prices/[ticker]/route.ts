import { INSTRUMENTS, isInstrument } from "@/lib/prices/instruments"
import { shelfLife } from "@/lib/prices/session"
import { history, UnknownSymbol } from "@/lib/prices/yahoo"
import { shareOf } from "@/lib/universe"

const YEAR = 365 * 86_400_000
const YEARS = 5 // at least; further back when a club wrote about the share earlier

/** Daily bars of one share or index for its chart. Answers are kept at Vercel's CDN, so Yahoo is asked once for all readers. */
export async function GET(_: Request, { params }: RouteContext<"/api/prices/[ticker]">) {
  const { ticker } = await params
  const share = shareOf(ticker)
  const known = share ? { symbol: share.symbol, market: share.market } : isInstrument(ticker) ? INSTRUMENTS[ticker] : null
  if (!known?.symbol) return answer({ error: "unknown" }, 404, 86_400)
  const written = share?.since ? Date.parse(share.since) - YEAR : Infinity
  try {
    const body = await history(ticker, known.symbol, new Date(Math.min(Date.now() - YEARS * YEAR, written)))
    return answer(body, 200, ...shelfLife([known.market], [120, 600], [1800, 7200]))
  } catch (error) {
    // Yahoo has said "no such symbol" of shares that trade. One that is ranked did so last week: the reader may try again.
    if (error instanceof UnknownSymbol && share?.rs == null) return answer({ error: "unknown" }, 404, 3600)
    console.error(`prices ${ticker}:`, error)
    return answer({ error: "unavailable" }, 503, 20)
  }
}

/** Kept at the CDN for `fresh` seconds, then handed out for `stale` more while a new answer is fetched. */
function answer(body: unknown, status: number, fresh: number, stale = 0) {
  return Response.json(body, { status, headers: { "Cache-Control": `public, max-age=30, s-maxage=${fresh}, stale-while-revalidate=${stale}` } })
}
