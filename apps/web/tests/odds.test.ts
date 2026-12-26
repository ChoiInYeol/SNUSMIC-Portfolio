import assert from "node:assert/strict"
import { test } from "node:test"

import { chanceText, monthsOf, oddsOf, spanText, type MonthLine } from "../lib/odds.ts"

const line = (key: string, index: string, months: number[]): MonthLine => ({ key, name: key, index, months })
const flat = (yearly: number) => Array.from({ length: 24 }, () => Math.log(1 + yearly) / 12)
const near = (a: number, b: number, by: number) => assert.ok(Math.abs(a - b) <= by, `${a} is not within ${by} of ${b}`)

test("months run from one last trading day to the next, and one that is not over is left out", () => {
  const months = monthsOf(["2024-01-02", "2024-01-31", "2024-02-01", "2024-02-29", "2024-03-04"], [100, 110, 100, 121, 999])
  assert.deepEqual(months.map((m) => Math.round(1000 * Math.exp(m))), [1100, 1100])
})

test("a line that always grows alike has one future, taxed as its market is", () => {
  const plan = { start: 100_000_000, monthly: 0, goal: 130_000_000, years: 2 }
  const [untaxed] = oddsOf([line("KOSPI", "KOSPI", flat(0.2))], plan)["KOSPI"]!
  near(untaxed!.mid, 144_000_000, 1)
  assert.deepEqual([untaxed!.reached, untaxed!.loss, untaxed!.half], [100, 0, 18]) // 1.2 ** (17/12) is under 1.3, 1.2 ** (18/12) over it
  // Held to the end: 22% of the 44M won gained but for the first 2.5M.
  near(oddsOf([line("NASDAQ100", "NASDAQ100", flat(0.2))], plan)["NASDAQ100"]![0]!.mid, 144_000_000 - 0.22 * 41_500_000, 1)
  // Traded all the time: each year's gain is taxed at its end, and only the rest grows on.
  const after = (sum: number) => 1.2 * sum - 0.22 * (0.2 * sum - 2_500_000)
  near(oddsOf([line("top3", "NASDAQ100", flat(0.2)), line("NASDAQ100", "NASDAQ100", flat(0.2))], plan)["top3"]![0]!.mid, after(after(100_000_000)), 1)
})

test("half of the lead is half of the way back to the index, and none of it is the index's own growth", () => {
  const plan = { start: 100_000_000, monthly: 1_000_000, goal: 1_000_000_000, years: 5 }, swing = Array.from({ length: 24 }, (_, i) => (i % 2 ? 0.09 : -0.05))
  const lines = [line("dual", "KOSPI", swing), line("KOSPI", "KOSPI", flat(0.1))], odds = oddsOf(lines, plan)
  const [same, half, none] = odds["dual"]!
  assert.ok(same!.mid > half!.mid && half!.mid > none!.mid && odds["KOSPI"]!.length === 1)
  assert.ok(none!.low < odds["KOSPI"]![0]!.low, "its swings stay")
  // The same question gives the same answer, and slower markets a worse one.
  assert.deepEqual(oddsOf(lines, plan), odds)
  assert.ok(oddsOf(lines, plan, 0.5)["KOSPI"]![0]!.mid < odds["KOSPI"]![0]!.mid)
})

test("a stretch of months is told in years and months, and no chance as nothing or as certain", () => {
  assert.deepEqual([spanText(8), spanText(24), spanText(76)], ["8개월", "2년", "6년 4개월"])
  assert.deepEqual([0, 0.4, 1, 35.6, 99, 99.4, 100].map(chanceText), ["1% 미만", "1% 미만", "1%", "36%", "99%", "99% 이상", "99% 이상"])
})
