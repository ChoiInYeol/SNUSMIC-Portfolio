import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import test from "node:test"

import { expectedRate, medianInterval, rateInterval } from "../lib/intervals.ts"
import { matcher, readFilters, toggleResult, wallFilters } from "../lib/report-filter.ts"
import { ClubsSchema, ReportsSchema } from "../lib/schemas.ts"
import { groupsOf, nearest, placesOf, seedGroups, seedOf, step, tally, wallRows, type Box } from "../lib/wall.ts"

const read = (file: string) => JSON.parse(readFileSync(new URL(`../data/${file}.json`, import.meta.url), "utf8"))
const { reports } = ReportsSchema.parse(read("reports"))
const clubs = ClubsSchema.parse(read("clubs"))
const rows = wallRows(reports)
const industry = () => null

test("the numbers above the wall are the published scores while nothing is filtered", () => {
  const all = tally(rows, "now")
  assert.deepEqual([all.reports, all.targets, all.hits], [clubs.all.reports, clubs.all.with_target, clubs.all.target_hits])
  assert.ok(Math.abs(all.median! - clubs.all.median_return_pct!) < 0.006)
  for (const club of clubs.clubs) {
    const own = tally(wallRows(reports, club.key), "now")
    assert.deepEqual([own.reports, own.targets, own.hits], [club.score.reports, club.score.with_target, club.score.target_hits], club.key)
  }
})

test("the squares sent by the server are the ones the browser draws from the full list", () => {
  const seed = seedOf(rows)
  for (const basis of ["now", "peak"] as const) assert.deepEqual(seedGroups(seed, basis), groupsOf(rows, "year", basis, {}))
  assert.equal(seed.now.length, rows.length)
})

test("every report keeps exactly one square however the wall is grouped, and the best come first", () => {
  const some = new Map(rows.map((r, i) => [r.ticker, i % 9 ? `업종 ${i % 40}` : null]))
  for (const by of ["year", "industry", "club"] as const) {
    const groups = groupsOf(rows, by, "now", { industry: (r) => some.get(r.ticker) ?? null })
    assert.deepEqual(groups.flatMap((g) => g.items).sort((a, b) => a - b), rows.map((_, i) => i))
    if (by === "year") continue
    for (const g of groups) assert.equal(g.best?.at, g.items[0])
    const ranked = groups.filter((g) => g.name !== "그 밖의 업종").map((g) => g.doubled)
    assert.deepEqual(ranked, [...ranked].sort((a, b) => b - a))
  }
})

// Two groups in a box four squares wide: 0-5 on two lines, 6-8 on one.
const groups = [{ key: "a", name: "a", items: [0, 1, 2, 3, 4, 5], doubled: 0, best: null }, { key: "b", name: "b", items: [6, 7, 8], doubled: 0, best: null }]
const boxes: Box[] = [{ left: 100, top: 0, width: 40 }, { left: 100, top: 50, width: 40 }]
const places = placesOf(groups, boxes, 8, 2, 9)

test("squares wrap as the browser wraps them, and a point finds the nearest", () => {
  assert.deepEqual([...places.x], [100, 110, 120, 130, 100, 110, 100, 110, 120])
  assert.deepEqual([...places.y], [0, 0, 0, 0, 10, 10, 50, 50, 50])
  assert.equal(nearest(places, 8, 109, 4, 10), 0) // in the gap, a little nearer to the first
  assert.equal(nearest(places, 8, 110, 4, 10), 1)
  assert.equal(nearest(places, 8, 110, 4, 20, (at) => at > 3), 5)
  assert.equal(nearest(places, 8, 200, 200, 20), null)
})

test("arrows follow what the eye sees and pass over dimmed squares", () => {
  const go = (key: string, from: number, lit?: (at: number) => boolean) => step(key, from, groups, places, lit)
  assert.deepEqual([go("ArrowRight", 5), go("ArrowLeft", 0), go("ArrowDown", 1), go("ArrowDown", 3), go("ArrowDown", 5), go("ArrowUp", 8)], [6, null, 5, 5, 7, 5])
  assert.deepEqual([go("Home", 4), go("End", 1), go("PageDown", 2), go("PageUp", 7)], [0, 5, 6, 0])
  const lit = (at: number) => at === 0 || at === 8
  assert.deepEqual([go("ArrowRight", 0, lit), go("ArrowDown", 0, lit), go("PageDown", 0, lit), go("End", 0, lit)], [8, 8, 8, 0])
})

test("filters in the address select the same reports for the wall and the table", () => {
  const of = (query: string) => readFilters(new URLSearchParams(query))
  const count = (query: string) => reports.filter(matcher(of(query), industry)).length
  assert.equal(count(""), reports.filter((r) => r.modern).length)
  assert.equal(count("period=all"), reports.length)
  assert.equal(count("period=archive"), reports.filter((r) => !r.modern).length)
  assert.equal(count("period=2023&stance=buy"), rows.filter((r) => r.date.startsWith("2023")).length)
  assert.equal(count("now=multi.ten&stance=buy"), rows.filter((r) => r.return_pct != null && r.return_pct >= 300).length)
  assert.equal(count("hit=yes"), reports.filter((r) => r.modern && r.target_hit).length)
  assert.equal(count("industry=none"), count(""))
  assert.deepEqual(wallFilters(of("stance=sell&period=archive&club=smic")), { club: "smic" })
  assert.deepEqual(wallFilters(of("period=2023")), { period: "2023" })
})

test("results are toggled in a fixed order", () => {
  assert.equal(toggleResult(undefined, "ten"), "ten")
  assert.equal(toggleResult("ten", "double"), "double.ten")
  assert.equal(toggleResult("double.ten", "double"), "ten")
  assert.equal(toggleResult("ten", "ten"), null)
})

test("intervals widen as samples shrink and stay within what is possible", () => {
  const [low, high] = rateInterval(8, 10)
  assert.ok(Math.abs(low - 49.0) < 0.1 && Math.abs(high - 94.3) < 0.1) // the textbook example
  assert.deepEqual(rateInterval(0, 0), [0, 100])
  assert.ok(rateInterval(5, 5)[0] > 50 && rateInterval(5, 5)[1] <= 100)
  assert.equal(medianInterval([1, 2, 3]), null)
  assert.deepEqual(medianInterval(Array.from({ length: 100 }, (_, i) => i + 1)), [40, 61])
})

test("a club that wrote in good years is expected to have hit more often", () => {
  const all = new Map([[2020, { hits: 80, n: 100 }], [2024, { hits: 20, n: 100 }]])
  assert.equal(expectedRate([{ year: 2020, n: 10 }, { year: 2024, n: 10 }], all), 50)
  assert.equal(expectedRate([{ year: 2020, n: 10 }], all), 80)
  assert.equal(expectedRate([{ year: 1999, n: 10 }], all), null)
})
