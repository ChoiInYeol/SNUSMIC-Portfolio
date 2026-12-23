import assert from "node:assert/strict"
import test from "node:test"

import { daysTo, gapNow, toLine } from "../lib/trend.ts"

const at = (time: string) => Date.parse(`${time}+09:00`) / 1000

test("the live gap moves with the fund on the session after the published close, and on no other day", () => {
  const quote = { price: 102, previous: 100, at: at("2026-12-24T11:00") }
  assert.ok(Math.abs(gapNow(-20, "2026-12-23", quote)! - -18.4) < 1e-9)
  assert.equal(gapNow(-20, "2026-12-24", quote), null) // the published close is this session's own
  assert.equal(gapNow(-20, "2026-12-22", quote), null) // a session is missing in between
  assert.equal(gapNow(-20, "2026-12-23", { ...quote, previous: null }), null)
  assert.equal(gapNow(-20, "2026-12-23", undefined), null)
  assert.ok(gapNow(-20, "2026-12-18", { ...quote, at: at("2026-12-21T09:20") })) // Friday, then Monday
  assert.equal(gapNow(-20, "2026-12-18", { ...quote, at: at("2026-12-22T09:20") }), null)
})

test("what a fall takes to win back", () => {
  assert.ok(Math.abs(toLine(-20) - 25) < 1e-9)
  assert.ok(Math.abs(toLine(25) - -20) < 1e-9)
})

test("days are counted on the Seoul calendar", () => {
  assert.equal(daysTo("2026-12-30", new Date("2026-12-23T16:00:00Z")), 6) // already the 24th in Seoul
  assert.equal(daysTo("2026-12-24", new Date("2026-12-24T03:00:00Z")), 0)
})
