import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"

import { beyondLuck, factorsOf } from "../lib/factors.ts"
import { matcher, storiesOf, wallFilters } from "../lib/report-filter.ts"
import { compareReports, DEFAULT_SORT, nextSort, readSort, SORTS, writeSort } from "../lib/report-sort.ts"
import { ReportsSchema, StatsSchema } from "../lib/schemas.ts"
import { captionsOf, groupsOf, wallRows } from "../lib/wall.ts"

const read = (file: string): unknown => JSON.parse(readFileSync(new URL(`../data/${file}.json`, import.meta.url), "utf8"))
const all = ReportsSchema.parse(read("reports")).reports, wall = wallRows(all), none = () => null
const lit = (filters: Parameters<typeof matcher>[0]) => Uint8Array.from(wall, (r) => Number(matcher(wallFilters(filters), none)(r)))
const sum = (values: number[]) => values.reduce((total, v) => total + v, 0)

test("a story's button promises as many squares as it lights", () => {
  for (const story of storiesOf(wall)) assert.equal(sum([...lit(story.filters)]), story.count, story.label)
})

test("captions count the lit squares, and the lit ones among all when a result is picked", () => {
  const years = groupsOf(wall, "year", "now", {}), club = lit({ club: "smic" }), tens = lit({ now: "ten" })
  const byClub = captionsOf(years, wall, club, "now", false), byResult = captionsOf(years, wall, tens, "now", true)
  assert.equal(sum(byClub.map((c) => c.whole)), wall.filter((r) => r.club === "smic").length)
  assert.equal(sum(byResult.map((c) => c.whole)), wall.length)
  assert.equal(sum(byResult.map((c) => c.part)), wall.filter((r) => r.bucket === "Tenbagger").length)
  assert.ok(byClub.every((c) => !c.best || wall[c.best.at]!.club === "smic"))
})

test("an order survives the address, and an unknown one is the newest first", () => {
  for (const { key } of SORTS) for (const desc of [true, false]) assert.deepEqual(readSort(writeSort({ key, desc })), { key, desc })
  for (const text of [null, "", "price", "date"]) assert.deepEqual(readSort(text), DEFAULT_SORT)
  assert.deepEqual(nextSort(DEFAULT_SORT, "days_to_target"), { key: "days_to_target", desc: false })
  assert.deepEqual(nextSort({ key: "return_pct", desc: true }, "return_pct"), { key: "return_pct", desc: false })
})

test("reports without a value stand last whichever way the list runs", () => {
  for (const desc of [true, false]) {
    const values = [...all].sort((a, b) => compareReports(a, b, { key: "peak_pct", desc })).map((r) => r.peak_pct)
    assert.ok(values.slice(values.indexOf(null)).every((v) => v === null))
  }
})

test("a syllable still being typed does not empty the list", () => {
  const found = (q: string) => all.filter(matcher({ q }, none)).length
  assert.ok(found("에코") > 0)
  assert.equal(found("에코ㅍ"), found("에코"))
  assert.equal(found("없는종목"), 0)
})

test("a factor counts as different only beyond chance, the widest difference first", () => {
  const stats = StatsSchema.parse(read("stats")), factors = factorsOf(stats), gap = factors.map((f) => Math.abs(f.thirds[2]!.odds.mid - f.thirds[0]!.odds.mid))
  assert.deepEqual(gap, [...gap].sort((a, b) => b - a))
  for (const f of factors) assert.ok(sum(f.thirds.map((g) => g.n)) <= stats.universe.n_reports, f.label)
  const bins = (hits: number) => [{ label: "", lo: null, hi: 1, n: 300, success: 100, p_pct: 0, lift: 1 }, { label: "", lo: 1, hi: 2, n: 300, success: 100, p_pct: 0, lift: 1 }, { label: "", lo: 2, hi: null, n: 300, success: hits, p_pct: 0, lift: 1 }]
  const one = (hits: number) => factorsOf({ features: [{ ...stats.features[0]!, key: "x" }], lift: { x: { ...Object.values(stats.lift)[0]!, bins: bins(hits) } } })[0]!.apart
  assert.equal(one(110), false)
  assert.equal(one(140), true)
  assert.deepEqual(beyondLuck([0.04]), [true])
  assert.deepEqual(beyondLuck([0.04, ...Array(10).fill(0.5)]), Array(11).fill(false)) // one of eleven at 4% is what luck gives
  assert.deepEqual(beyondLuck([0.0099, 0.0008, 0.0035, ...Array(8).fill(0.4)]), [true, true, true, ...Array(8).fill(false)])
})
