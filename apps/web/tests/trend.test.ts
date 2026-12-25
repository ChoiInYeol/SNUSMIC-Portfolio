import assert from "node:assert/strict"
import test from "node:test"

import { daysTo } from "../lib/trend.ts"

test("days are counted on the Seoul calendar", () => {
  assert.equal(daysTo("2026-12-30", new Date("2026-12-23T16:00:00Z")), 6) // already the 24th in Seoul
  assert.equal(daysTo("2026-12-24", new Date("2026-12-24T03:00:00Z")), 0)
})
