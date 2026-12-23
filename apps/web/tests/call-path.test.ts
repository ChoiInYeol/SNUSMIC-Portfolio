import assert from "node:assert/strict"
import test from "node:test"

import { callPath, dayOf, isoOf, multiples } from "../lib/call-path.ts"

const start = dayOf("2023-03-01") // a holiday: the first trade is the day after
const day = Array.from({ length: 1000 }, (_, i) => start - 200 + i).filter((d) => d !== start && d % 7 !== 3)
const close = day.map((d) => (d <= start ? 50 : 50 + (d - start) / 10))
const history = { day, close, high: close.map((c) => c * 1.02) }
const report = { date: "2023-03-01", target_hit: true, days_to_target: 100 }

test("the path starts from the first close on or after publication, whatever splits did to the price", () => {
  const path = callPath(history, report)!
  assert.equal(isoOf(path.day[path.start]!), "2023-03-02")
  assert.equal(path.change[path.start], 0)
  const halved = callPath({ ...history, close: close.map((c) => c / 2), high: history.high.map((c) => c / 2) }, report)!
  path.change.forEach((value, i) => assert.ok(Math.abs(value - halved.change[i]!) < 1e-9))
  assert.ok(path.day[0]! >= start - 90 && path.day[0]! < start - 80)
})

test("the target is marked on its day, and the peak within 24 months", () => {
  const path = callPath(history, report)!
  assert.ok(path.day[path.hit!]! - start >= 100 && path.day[path.hit!]! - start < 103)
  assert.ok(path.day[path.peak]! <= path.day[path.start]! + 730 && path.day[path.peak]! > path.day[path.start]! + 720)
  assert.equal(callPath(history, { ...report, target_hit: false, days_to_target: null })!.hit, null)
})

test("a share without trades near the publication has no path", () => {
  assert.equal(callPath(history, { ...report, date: "2019-01-01" }), null)
  assert.equal(callPath(history, { ...report, date: "2030-01-01" }), null)
  assert.equal(callPath(history, { ...report, date: null }), null)
})

test("grid lines are round multiples inside the range", () => {
  assert.deepEqual(multiples(-60, 450), [0.5, 1, 2, 4])
  assert.deepEqual(multiples(-10, 20), [1])
})
