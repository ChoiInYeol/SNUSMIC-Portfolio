import type { Report } from "./schemas.ts"

/** What an industry's page counts itself. The rest is published: lib/data.ts industryOf and sectorOf. */

const middle = (values: number[]) => {
  const sorted = [...values].sort((a, b) => a - b), half = sorted.length >> 1
  return sorted.length ? (sorted.length % 2 ? sorted[half]! : (sorted[half - 1]! + sorted[half]!) / 2) : null
}
const portion = (part: number, whole: number) => (whole ? (part / whole) * 100 : null)

export type Tally = { reports: number; targets: number; hits: number; hit_pct: number | null; win_pct: number | null; median_return: number | null; median_alpha: number | null }

/**
 * The clubs' score on any set of reports, counted like the published one: buy reports since the clubs' modern years. Small
 * industries have no published score, and one way of counting serves all; tests/industry.test.ts holds the two together.
 */
export function tally(reports: Report[]): Tally {
  const scored = reports.filter((r) => r.modern && r.stance === "buy" && r.date), priced = scored.filter((r) => r.return_pct != null)
  const targeted = priced.filter((r) => r.target_hit != null), hits = targeted.filter((r) => r.target_hit).length
  return {
    reports: scored.length, targets: targeted.length, hits, hit_pct: portion(hits, targeted.length), win_pct: portion(priced.filter((r) => r.return_pct! > 0).length, priced.length),
    median_return: middle(priced.map((r) => r.return_pct!)), median_alpha: middle(priced.flatMap((r) => r.alpha_pct ?? [])),
  }
}

/** The `count` items around the one at `at`, itself left out: as many before as after, except near an end. Without a place (-1), the first ones. */
export function around<T>(items: T[], at: number, count: number): T[] {
  if (at < 0) return items.slice(0, count)
  const start = Math.min(Math.max(0, at - Math.floor(count / 2)), Math.max(0, items.length - count - 1))
  return items.slice(start, start + count + 1).filter((item) => item !== items[at])
}
