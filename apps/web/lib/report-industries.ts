import { medianSpan, rateSpan, type Span } from "./intervals.ts"
import type { Market, Report } from "./schemas.ts"

/** Each reported share's industry. 4 KB instead of the 52 KB list of every share, so the wall can group by it at once. */
export type Industries = { market: Market; names: string[]; of: Record<string, number> }[]

/** On the server, from the shares behind the reports. The most written-about industry comes first. */
export function industriesOf(reports: Report[], shareOf: (ticker: string) => { market: Market; industry: string | null } | undefined): Industries {
  const counts = new Map<string, number>()
  const found = new Map<string, { market: Market; name: string }>()
  for (const r of reports) {
    const share = shareOf(r.ticker)
    if (!share?.industry) continue
    found.set(r.ticker, { market: share.market, name: share.industry })
    counts.set(share.industry, (counts.get(share.industry) ?? 0) + 1)
  }
  return (["KR", "US"] as const).map((market) => {
    const mine = [...found].filter(([, s]) => s.market === market)
    const names = [...new Set(mine.map(([, s]) => s.name))].sort((a, b) => counts.get(b)! - counts.get(a)! || a.localeCompare(b, "ko"))
    return { market, names, of: Object.fromEntries(mine.map(([ticker, s]) => [ticker, names.indexOf(s.name)])) }
  })
}

export function industryLookup(industries: Industries): (r: Report) => string | null {
  return (r) => {
    for (const { names, of } of industries) {
      const at = of[r.ticker]
      if (at !== undefined) return names[at]!
    }
    return null
  }
}

/** What became of the buy reports on one industry. `name` is null for every US share together: no US industry has ten. */
export type IndustryScore = { market: Market; name: string | null; reports: number; hit: Span | null; change: Span | null; year: number | null }

/** One line per industry from a list of scored buy reports. The reports do not carry their one-year returns: `yearOf` does. */
export function industryScores(reports: Report[], industryOf: (r: Report) => string | null, yearOf: (market: Market, name: string) => number | null = () => null): IndustryScore[] {
  const groups = new Map<string, { market: Market; name: string | null; rows: Report[] }>()
  const add = (market: Market, name: string | null, r: Report) => {
    const key = `${market}:${name ?? ""}`, group = groups.get(key)
    if (group) group.rows.push(r)
    else groups.set(key, { market, name, rows: [r] })
  }
  for (const r of reports) {
    const market = r.market === "US" ? "US" : "KR", name = industryOf(r)
    if (name) add(market, name, r)
    if (market === "US") add("US", null, r)
  }
  return [...groups.values()].map(({ market, name, rows }) => ({
    market, name, reports: rows.length, year: name ? yearOf(market, name) : null,
    hit: rateSpan(rows.filter((r) => r.target_hit).length, rows.filter((r) => r.target_hit != null).length),
    change: medianSpan(rows.flatMap((r) => (r.return_pct == null ? [] : [r.return_pct]))),
  }))
}
