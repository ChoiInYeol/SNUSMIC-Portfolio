import assert from "node:assert/strict"
import { test } from "node:test"

import { onDays, weeklyOnDays } from "../lib/compare.ts"

test("an index closed for a day keeps its last close, and has no value before its first", () => {
  assert.deepEqual(onDays([10, 11, 14], [100, 110, 140], [9, 10, 12, 14, 15]), [null, 100, 110, 140, 140])
  assert.deepEqual(onDays([], [], [1]), [null])
})

test("a weekly index runs straight between two weeks, and its last value stands for one week at most", () => {
  const on = (values: (number | null)[], days: number[]) => weeklyOnDays([7, 14, 21], values, days)
  assert.deepEqual(on([100, 107, 121], [6, 7, 8, 14, 17.5, 21, 28, 29]), [null, 100, 101, 107, 114, 121, 121, null])
  assert.deepEqual(on([null, 107, 121], [8, 14]), [null, 107])
  assert.deepEqual(on([100, null, 121], [7, 8, 14, 21]), [100, 100, null, 121]) // a missing week is not drawn across
})
