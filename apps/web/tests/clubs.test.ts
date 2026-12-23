import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"

import { clubScores, verdictOf } from "../lib/club-scores.ts"
import { industriesOf, industryLookup, industryScores } from "../lib/report-industries.ts"
import { ClubsSchema, ReportsSchema, SectorsSchema, UniverseSchema } from "../lib/schemas.ts"
import { wallRows } from "../lib/wall.ts"

const read = (file: string): unknown => JSON.parse(readFileSync(new URL(`../data/${file}.json`, import.meta.url), "utf8"))
const reports = ReportsSchema.parse(read("reports")).reports, clubs = ClubsSchema.parse(read("clubs"))
const close = (a: number | null | undefined, b: number | null, what: string) => assert.ok(a == null ? b === null : Math.abs(a - b!) < 0.0501, `${what}: ${a} against ${b}`)

test("the pages count clubs as the published scores do", () => {
  for (const score of clubScores(wallRows(reports), clubs.clubs)) {
    const published = clubs.clubs.find((c) => c.key === score.key)!
    assert.equal(score.reports, published.score.reports)
    close(score.hit?.mid, published.score.hit_rate_pct, `${score.label} hit rate`)
    close(score.change?.mid, published.score.median_return_pct, `${score.label} median`)
    assert.deepEqual(score.years.map((y) => [y.year, y.reports, y.hits]), published.yearly.filter((y) => y.reports).map((y) => [y.year, y.reports, y.target_hits]))
  }
})

test("and industries", () => {
  const share = new Map(UniverseSchema.parse(read("universe")).shares.map((s) => [s.ticker, s])), wall = wallRows(reports)
  const scores = industryScores(wall, industryLookup(industriesOf(reports, (ticker) => share.get(ticker))))
  for (const { market, name, score } of SectorsSchema.parse(read("sectors")).industries) {
    const mine = scores.find((s) => s.market === market && s.name === name)
    assert.equal(mine?.reports ?? 0, score.reports, name)
    close(mine?.hit?.mid, score.hit_rate_pct, `${name} hit rate`)
    close(mine?.change?.mid, score.median_return_pct, `${name} median`)
  }
})

test("a club is called better only when chance does not explain it", () => {
  assert.equal(verdictOf({ hit: { mid: 70, range: [64, 76] }, usual: 60 }), 1)
  assert.equal(verdictOf({ hit: { mid: 70, range: [50, 85] }, usual: 60 }), 0)
  assert.equal(verdictOf({ hit: { mid: 44, range: [35, 54] }, usual: 58 }), -1)
  assert.equal(verdictOf({ hit: { mid: 100, range: null }, usual: 58 }), 0)
})
