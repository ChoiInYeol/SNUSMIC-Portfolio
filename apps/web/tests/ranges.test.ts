import assert from "node:assert/strict"
import { test } from "node:test"

import { toColumns, toRows } from "../lib/columns.ts"
import { measure, rangesFor, startOf } from "../lib/ranges.ts"

const daily = Array.from({ length: 1500 }, (_, i) => new Date(Date.UTC(2022, 10, 14) + i * 86_400_000).toISOString().slice(0, 10))

test("only ranges shorter than the data and with a few points in them are offered", () => {
  assert.deepEqual(rangesFor(daily), ["3M", "6M", "1Y", "3Y", "ALL"])
  const monthly = daily.filter((d) => d.endsWith("-01"))
  assert.deepEqual(rangesFor(monthly), ["1Y", "3Y", "ALL"]) // three points say nothing about three months
  assert.equal(startOf(daily, "ALL"), 0)
  assert.equal(daily[startOf(daily, "1Y")], new Date(Date.parse(daily.at(-1)!) - 366 * 86_400_000).toISOString().slice(0, 10))
})

test("growth and the deepest fall are those of the days in view, past gaps in the data", () => {
  const dates = ["2024-01-01", "2024-07-01", "2025-01-01", "2026-01-01"]
  const all = measure(dates, [100, 200, 100, 400], 0, 3)!
  assert.equal(all.change, 300)
  assert.equal(all.mdd, -50)
  assert.ok(Math.abs(all.cagr! - 100) < 0.5)
  const half = measure(dates, [null, 200, 150, null], 0, 3)!
  assert.deepEqual([half.change, half.mdd, half.cagr], [-25, -25, null])
  assert.equal(measure(dates, [null, 5, null, null], 0, 3), null)
})

test("rows survive the trip as columns", () => {
  const rows = [{ ticker: "005930", rs: 70, industry: null }, { ticker: "NVDA", rs: null, industry: "반도체" }]
  assert.deepEqual(toRows(JSON.parse(JSON.stringify(toColumns(rows)))), rows)
  assert.deepEqual(toRows(toColumns([])), [])
})
