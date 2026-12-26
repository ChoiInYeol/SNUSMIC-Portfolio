import type { NextRequest } from "next/server"

import { MAX_KEYS } from "@/lib/prices/instruments"
import { knownOf, latest } from "@/lib/prices/latest"
import { shelfLife } from "@/lib/prices/session"

/** Latest prices: /api/quotes?of=005930,KOSPI,NVDA. Keys that are not on the site are left out of the answer. */
export async function GET(request: NextRequest) {
  const keys = [...new Set((request.nextUrl.searchParams.get("of") ?? "").split(","))].filter(Boolean)
  if (!keys.length || keys.length > MAX_KEYS) return answer({ error: `of: 1 to ${MAX_KEYS} keys` }, 400, 3600)
  const known = knownOf(keys)
  if (!known.length) return answer({ quotes: {} }, 200, 3600)
  try {
    return answer({ quotes: await latest(known) }, 200, ...shelfLife(known.map((k) => k.market), [30, 10], [900, 3600]))
  } catch (error) {
    console.error("quotes:", error)
    return answer({ error: "unavailable" }, 503, 20)
  }
}

/** Kept at the CDN for `fresh` seconds, then handed out for `stale` more while a new answer is fetched. */
function answer(body: unknown, status: number, fresh: number, stale = 0) {
  return Response.json(body, { status, headers: { "Cache-Control": `public, max-age=0, s-maxage=${fresh}, stale-while-revalidate=${stale}` } })
}
