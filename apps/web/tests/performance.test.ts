import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"

import { ACCOUNT, byYear, heldFor, leadByStart, pastOf, payIns, payLeadByStart, rateOf, worstFalls, worthOf } from "../lib/performance.ts"
import { fallsFrom, measure, periodEnds } from "../lib/ranges.ts"

const read = (file: string) => JSON.parse(readFileSync(new URL(`../data/${file}.json`, import.meta.url), "utf8"))
const nav = read("nav") as { dates: string[]; lines: { key: string; values: number[] }[] }

const dates = Array.from({ length: 1462 }, (_, i) => new Date(Date.UTC(2020, 0, 1) + i * 86_400_000).toISOString().slice(0, 10)) // four years, 2020-01-01 to 2024-01-01
const growing = (rate: number) => dates.map((_, i) => 100 * (1 + rate) ** (i / 365.25))
const near = (a: number, b: number, by: number) => assert.ok(Math.abs(a - b) <= by, `${a} is not within ${by} of ${b}`)

test("the lead from any first day is the difference of the yearly rates, given wherever those are", () => {
  const line = growing(0.2), lead = leadByStart(dates, line, growing(0.05)), last = dates.length - 1
  near(lead[0]!, 15, 1e-6)
  near(lead[1000]!, 15, 1e-6)
  assert.ok(lead.every((v, i) => i === last || (v === null) === (measure(dates, line, i, last)!.cagr === null)))
})

test("holding periods count every start and say how many do not overlap", () => {
  const line = growing(0.1), index = dates.map((_, i) => 100 + (i > 731 ? 60 : 0)) // the index jumps once, after two years
  const one = heldFor(dates, line, index, 1)!
  assert.deepEqual([one.years, one.apart], [1, 4])
  near(one.ahead, (1 - 365 / one.starts) * 100, 0.2) // behind only while the jump lies inside the year held
  assert.equal(heldFor(dates, line, index, 5), null)
  assert.equal(heldFor(dates, line, index, 4)!.starts, 1)
})

test("years follow the last trading day of the one before", () => {
  const years = byYear(["2023-12-28", "2023-12-29", "2024-01-02", "2024-12-30", "2025-01-02"], [100, 110, 121, 132, 66])
  assert.deepEqual(Object.keys(years), ["2023", "2024", "2025"])
  near(years["2023"]!, 10, 1e-9)
  near(years["2024"]!, 20, 1e-9)
  near(years["2025"]!, -50, 1e-9)
})

test("what a line did is told for 2020 to 2023 and since then, with its deepest fall and its days worse than -10%", () => {
  const days = ["2019-12-31", "2020-12-31", "2023-12-29", "2024-06-28", "2024-07-01", "2025-12-31"], past = pastOf(days, [100, 120, 200, 400, 340, 392])
  near(past.early, (2 ** (365.25 / 1459) - 1) * 100, 0.01) // from the end of 2019 to that of 2023, 1,459 days: from 100 to 200
  near(past.late, (1.96 ** (365.25 / 733) - 1) * 100, 0.01) // 733 days more: from 200 to 392
  near(past.mdd, -15, 1e-9)
  near(past.now, -2, 1e-9)
  assert.equal(past.crashes, 1)
})

test("falls end when the old high is back; the last one may still be open", () => {
  assert.deepEqual(worstFalls([100, 80, 100, 120, 60, 90, 120, 130, 117], 5), [
    { peak: 3, low: 4, back: 6, depth: -50 }, { peak: 0, low: 1, back: 2, depth: (80 / 100 - 1) * 100 }, { peak: 7, low: 8, back: null, depth: (117 / 130 - 1) * 100 },
  ])
  assert.deepEqual(worstFalls([1, 2, 3], 5), [])
})

test("the pane of falls and the MDD beside it count from the same day", () => {
  for (const { values } of nav.lines) for (const from of [0, 700, 1500]) near(Math.min(...fallsFrom(values, from).flatMap((v) => (v === null ? [] : [v]))), measure(nav.dates, values, from, values.length - 1)!.mdd, 1e-9)
  assert.deepEqual(fallsFrom([5, null, 4, 8, 6], 2), [null, null, 0, 0, -25])
})

test("a chart's table keeps to a few rows and always has the last day", () => {
  assert.equal(periodEnds(dates, 0, 20).length, 21) // days
  assert.deepEqual(periodEnds(dates, 0, 100).map((i) => dates[i]), ["2020-01-31", "2020-02-29", "2020-03-31", "2020-04-10"])
  assert.equal(periodEnds(dates, 0, dates.length - 1).length, 17) // quarters, and the first day of 2024
})

test("money paid in earns nothing before its day", () => {
  const worth = worthOf(["2024-01-31", "2024-02-01", "2024-02-02"], 0, [100, 110, 121]) // 10M × 1.1 + 1M, not (10M + 1M) × 1.1; then × 1.1
  ;[10_000_000, 12_000_000, 13_200_000].forEach((amount, i) => near(worth[i]!, amount, 0.01))
})

test("the rate on money paid in weighs it by the time it was there", () => {
  const paid = payIns(dates, 0), to = dates.length - 1
  assert.deepEqual([paid[0], paid[1], paid[24]].map((p) => [dates[p!.day], p!.amount]), [["2020-01-01", 10_000_000], ["2020-02-01", 1_000_000], ["2022-01-01", 2_000_000]])
  near(rateOf(dates, paid, to, worthOf(dates, 0, growing(0.12))[to]!)!, 12, 1e-6)
  near(rateOf(dates, paid, to, worthOf(dates, 0)[to]!)!, 0, 1e-6)
  assert.equal(rateOf(dates, payIns(dates, to - 100), to, 1e7), null)
  assert.equal(worthOf(dates, 5)[4], null)
})

test("the mock account pays in 50M won, then 2M a month and 3M after two years", () => {
  const from = dates.indexOf("2020-07-03"), paid = payIns(dates, from, dates.length - 1, ACCOUNT) // the day of the month it began on; 42 payments to December 2023
  assert.deepEqual([paid.length, paid[0]!.amount, paid[1]!.amount, paid[23]!.amount, paid[24]!.amount], [43, 52_000_000, 2_000_000, 2_000_000, 3_000_000])
  assert.equal(paid.slice(0, 42).reduce((sum, p) => sum + p.amount, 0), 152_000_000)
})

test("the lead on money paid in is the same from any day as working that day out alone", () => {
  const [line, index] = [nav.lines[0]!.values, nav.lines[2]!.values], lead = payLeadByStart(nav.dates, line, index), last = nav.dates.length - 1
  for (const from of [1, 400, 1111]) near(lead[from]!, (worthOf(nav.dates, from, line)[last]! / worthOf(nav.dates, from, index)[last]! - 1) * 100, 1e-6)
  assert.equal(lead.at(-1), null)
})
