import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"

import { around, tally } from "../lib/industry.ts"
import type { Report, Score, Sector, Share } from "../lib/schemas.ts"

const read = (name: string) => JSON.parse(readFileSync(new URL(`../data/${name}.json`, import.meta.url), "utf8"))

test("the score of an industry's reports is the published one, for every industry that has one", () => {
  const { reports } = read("reports") as { reports: Report[] }, { shares } = read("universe") as { shares: Share[] }
  const { industries } = read("sectors") as { industries: Sector[] }, place = new Map(shares.map((s) => [s.ticker, `${s.market}:${s.industry}`]))
  const same = (mine: number | null, published: number | null, what: string) => assert.ok(mine === published || Math.abs(mine! - published!) <= 0.051, `${what}: ${mine} and ${published}`)
  const compare = (rows: Report[], score: Score, name: string) => {
    const mine = tally(rows)
    assert.deepEqual([mine.reports, mine.targets, mine.hits], [score.reports, score.with_target, score.target_hits], name)
    same(mine.hit_pct, score.hit_rate_pct, name)
    same(mine.win_pct, score.win_rate_pct, name)
    same(mine.median_return, score.median_return_pct, name)
    same(mine.median_alpha, score.median_alpha_pct, name)
  }
  for (const g of industries) compare(reports.filter((r) => place.get(r.ticker) === `${g.market}:${g.name}`), g.score, `${g.market} ${g.name}`)
  compare(reports, read("clubs").all, "all")
})

test("neighbours: as many above as below, and as many as asked at either end", () => {
  const ten = [..."abcdefghij"]
  assert.deepEqual(around(ten, 4, 4), ["c", "d", "f", "g"])
  assert.deepEqual(around(ten, 0, 4), ["b", "c", "d", "e"])
  assert.deepEqual(around(ten, 9, 4), ["f", "g", "h", "i"])
  assert.deepEqual(around(ten, -1, 4), ["a", "b", "c", "d"])
  assert.deepEqual(around(["a", "b"], 1, 4), ["a"])
})
