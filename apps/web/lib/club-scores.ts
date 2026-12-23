import { expectedRate, medianSpan, rateSpan, type Span } from "./intervals.ts"
import type { Report } from "./schemas.ts"
import { DOUBLED, resultOf, RESULTS, UNPRICED, type WallReport } from "./wall.ts"

export type Call = Pick<Report, "id" | "name" | "ticker" | "date" | "return_pct">
/** `hits` of `n` reports with a target reached it. */
export type YearScore = { year: number; reports: number; hits: number; n: number }
export type ClubScore = {
  key: string
  label: string
  reports: number
  results: number[] // how many reports ended in each of RESULTS
  hit: Span | null
  usual: number | null // the hit rate that reports of the same years had, all clubs together
  beat: Span | null // did better than its index
  change: Span | null
  mean: number | null
  rest: number | null // the mean without the best twentieth
  left: number // how many reports that leaves out
  best: Call[]
  years: YearScore[]
}

const mean = (values: number[]) => (values.length ? values.reduce((sum, v) => sum + v, 0) / values.length : null)
const callOf = ({ id, name, ticker, date, return_pct }: Report): Call => ({ id, name, ticker, date, return_pct })
/** Reports with a price, best first. */
export const byReturn = (rows: Report[]) => rows.filter((r) => r.return_pct !== null).sort((a, b) => b.return_pct! - a.return_pct!)

/** The share of reports, in %, that did better than their index. */
export function beatShare(rows: Report[]): number | null {
  const indexed = rows.filter((r) => r.alpha_pct !== null)
  return indexed.length ? (indexed.filter((r) => r.alpha_pct! > 0).length / indexed.length) * 100 : null
}

export function yearScores(rows: WallReport[]): YearScore[] {
  const years = new Map<number, YearScore>()
  for (const r of rows) {
    const year = Number(r.date.slice(0, 4)), score = years.get(year) ?? { year, reports: 0, hits: 0, n: 0 }
    score.reports++
    if (r.target_hit !== null) score.n++
    if (r.target_hit) score.hits++
    years.set(year, score)
  }
  return [...years.values()].sort((a, b) => a.year - b.year)
}

/** Every club measured the same way. `rows` are the scored buy reports of all of them. */
export function clubScores(rows: WallReport[], clubs: { key: string; label: string }[]): ClubScore[] {
  const everyone = new Map(yearScores(rows).map((y) => [y.year, y]))
  return clubs.map(({ key, label }) => {
    const mine = rows.filter((r) => r.club === key), best = byReturn(mine), returns = best.map((r) => r.return_pct!), left = Math.ceil(returns.length / 20)
    const judged = mine.filter((r) => r.target_hit !== null), indexed = mine.filter((r) => r.alpha_pct !== null), years = yearScores(mine)
    return {
      key, label, reports: mine.length, years,
      results: RESULTS.map((_, i) => mine.filter((r) => resultOf(r, "now") === i).length),
      hit: rateSpan(judged.filter((r) => r.target_hit).length, judged.length), usual: expectedRate(years, everyone),
      beat: rateSpan(indexed.filter((r) => r.alpha_pct! > 0).length, indexed.length),
      change: medianSpan(returns), mean: mean(returns), rest: mean(returns.slice(left)), left, best: best.slice(0, 3).map(callOf),
    }
  })
}

/** Better or worse than reports of the same years beyond what chance explains; 0 when one cannot tell. */
export function verdictOf({ hit, usual }: Pick<ClubScore, "hit" | "usual">): 1 | 0 | -1 {
  if (!hit?.range || usual === null) return 0
  return hit.range[0] > usual ? 1 : hit.range[1] < usual ? -1 : 0
}

const part = (results: number[], from: number, to: number) => {
  const priced = results.slice(0, UNPRICED).reduce((sum, n) => sum + n, 0)
  return priced ? (results.slice(from, to).reduce((sum, n) => sum + n, 0) / priced) * 100 : null
}
/** The share of reports, in %, that doubled and that stand at a loss. */
export const doubledShare = (results: number[]) => part(results, DOUBLED, UNPRICED)
export const lostShare = (results: number[]) => part(results, 0, 2)
