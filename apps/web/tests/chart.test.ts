import assert from "node:assert/strict"
import { test } from "node:test"

import { atOrBefore, average, barOf, epochDay, isoOf, join, unitFor, volumeText, withQuote, type Daily } from "../lib/bars.ts"
import { crowd, targetLine, targetPrice, type Call } from "../lib/calls.ts"

/** Weekdays from `from`, one close each; the day's range is 1% either side. */
function daily(from: string, close: number[]): Daily {
  const day: number[] = []
  for (let d = epochDay(from); day.length < close.length; d++) if ((d + 3) % 7 < 5) day.push(d)
  return { day, close, open: close, high: close.map((c) => c * 1.01), low: close.map((c) => c * 0.99), volume: close.map(() => 100) }
}
const call = (over: Partial<Call>): Call => ({ id: "r", date: "2024-01-03", stance: "buy", target: 150, upside_pct: 50, target_hit: false, days_to_target: null, ...over })

test("weeks run from Monday and keep the first open, the extremes, the last close and the sum of volume", () => {
  const bars = join(daily("2024-01-03", [10, 12, 8, 20, 21]), "week") // Wed Thu Fri | Mon Tue
  assert.deepEqual([bars.start, bars.end], [[0, 3], [2, 4]])
  assert.deepEqual([bars.open, bars.close, bars.volume], [[10, 20], [8, 21], [300, 200]])
  assert.deepEqual([bars.high[0], bars.low[0]], [12 * 1.01, 8 * 0.99])
  assert.deepEqual([0, 2, 3, 4].map((i) => barOf(bars, i)), [0, 0, 1, 1])
})

test("a week can cross the year, a month cannot", () => {
  const days = daily("2024-12-30", [1, 2, 3, 4])
  assert.equal(join(days, "week").end.length, 1)
  assert.deepEqual(join(days, "month").end, [1, 3])
  assert.equal(join(days, "day").end.length, 4)
})

test("candles stay wide enough to read", () => {
  assert.equal(unitFor(250, 1000), "day")
  assert.equal(unitFor(740, 1000), "week") // three years on a desktop
  assert.equal(unitFor(125, 290), "day")
  assert.equal(unitFor(250, 290), "week") // one year on a phone
  assert.equal(unitFor(2500, 290), "month")
})

test("an average starts once it has its days", () => {
  assert.deepEqual(average([1, 2, 3, 4], 2), [null, 1.5, 2.5, 3.5])
  assert.deepEqual(average([1], 50), [null])
})

test("the last entry at or before a value", () => {
  assert.deepEqual([4, 5, 7, 9, 99].map((v) => atOrBefore([5, 7, 9], v)), [-1, 0, 1, 2, 2])
})

test("a live trade moves the last day, opens the next, and never rewrites an older one", () => {
  const days = daily("2024-01-03", [100, 100]), today = days.day[1]!
  const quote = { price: 103, previous: 100, at: 0, day: [99, 104] }
  assert.deepEqual([withQuote(days, quote, today).close, withQuote(days, quote, today).high[1]], [[100, 103], 103])
  const next = withQuote(days, quote, today + 1)
  assert.deepEqual([next.open[2], next.high[2], next.low[2], next.close[2], next.day.length], [99, 104, 99, 103, 3])
  assert.equal(withQuote(days, quote, today - 1), days)
  assert.equal(withQuote(days, undefined, today), days)
})

test("a target survives a split: 5 for 1 after a report at 500,000 won", () => {
  // The chart shows 100,000 on that day; the report's target of 700,000 is published on the split basis as 140,000.
  assert.equal(targetPrice({ target: 140_000, upside_pct: 40 }, 100_000, "KR"), 140_000)
  // Printed before the split and never restated: only the ratio is right.
  assert.equal(targetPrice({ target: 700_000, upside_pct: 40 }, 100_000, "KR"), 140_000)
  assert.equal(targetPrice({ target: 700_000, upside_pct: null }, 100_000, "KR"), null)
})

test("a split in America keeps the ratio, a dividend keeps the printed number", () => {
  // 10 for 1, target printed as 1,200 on a day the chart shows at 90.
  assert.ok(Math.abs(targetPrice({ target: 1200, upside_pct: 33.3 }, 90, "US")! - 120) < 0.1)
  // The pipeline's close of the day is 25.6 without later dividends, the chart's is 28: 33.17 is what the report said.
  assert.equal(targetPrice({ target: 33.17, upside_pct: 29.5 }, 28, "US"), 33.17)
})

test("a target line ends where the candles touch it, or after 24 months", () => {
  const rising = daily("2024-01-03", [...Array(300).fill(100), ...Array(600).fill(160)] as number[])
  const hit = targetLine(call({ target_hit: true, days_to_target: 420 }), rising, "KR")!
  assert.deepEqual([hit.from, hit.to, hit.price, hit.reached], [0, 300, 150, true])
  const missed = targetLine(call({ target: 400, upside_pct: 300 }), rising, "KR")!
  assert.equal(missed.reached, false)
  assert.equal(isoOf(rising.day[missed.to]!), "2026-01-02")
  const late = targetLine(call({ target_hit: true, days_to_target: 800 }), rising, "KR")!
  assert.equal(late.reached, false) // reached after the 24 months that count
  const sold = targetLine(call({ stance: "sell", upside_pct: -30, target: 70, target_hit: true, days_to_target: 3 }), daily("2024-01-03", [100, 90, 80, 60, 60]), "KR")!
  assert.deepEqual([sold.to, sold.price], [3, 70])
})

test("a report counts from the last session before it, and has no line before the chart starts", () => {
  const days = daily("2024-01-03", [100, 200, 300, 400])
  assert.equal(targetLine(call({ date: "2024-01-07" }), days, "KR")!.price, 450) // a Sunday: Friday's close
  assert.equal(targetLine(call({ date: "2024-01-02" }), days, "KR"), null)
  assert.equal(targetLine(call({ date: null }), days, "KR"), null)
})

test("marks that would overlap become one", () => {
  assert.deepEqual(crowd([0, 10, 50, 58, 66, 200], 20), [[0, 1], [2, 4], [5, 5]])
  assert.deepEqual(crowd([], 20), [])
})

test("volume in Korean units", () => {
  assert.deepEqual([950, 12_340_000, 123_000_000, 25_000_000_000].map(volumeText), ["950", "1,234만", "1.23억", "250억"])
})
