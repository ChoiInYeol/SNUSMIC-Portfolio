import assert from "node:assert/strict"
import test from "node:test"

import { daysTo, toLine } from "../lib/trend.ts"

test("what a fall takes to win back", () => {
  assert.ok(Math.abs(toLine(-20) - 25) < 1e-9)
  assert.ok(Math.abs(toLine(25) - -20) < 1e-9)
})

test("days are counted on the Seoul calendar", () => {
  assert.equal(daysTo("2026-12-30", new Date("2026-12-23T16:00:00Z")), 6) // already the 24th in Seoul
  assert.equal(daysTo("2026-12-24", new Date("2026-12-24T03:00:00Z")), 0)
})
