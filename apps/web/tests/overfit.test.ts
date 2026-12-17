import assert from "node:assert/strict"
import { test } from "node:test"

import { along, surface } from "../lib/overfit.ts"
import type { OverfitRule } from "../lib/schemas.ts"

const grid = [[1, 2, 3], [4, 5, 6]]
const rule = {
  axes: [{ key: "slots", name: "", values: ["3", "5"], used: 1 }, { key: "hold", name: "", values: ["a", "b", "c"], used: 2 }],
  maps: [{ axes: [0, 1], base: grid, median: grid, beat: grid, mdd: grid }],
} as unknown as OverfitRule

test("a map reads the same from either side", () => {
  assert.deepEqual(surface(rule, 1, 0, "base"), grid)
  assert.deepEqual(surface(rule, 0, 1, "base"), [[1, 4], [2, 5], [3, 6]])
  assert.deepEqual(surface(rule, 0, 0, "base"), [])
})

test("one setting alone keeps the others as in use", () => {
  assert.deepEqual(along(rule, "slots", "base").map((x) => x.value), [3, 6])
  assert.deepEqual(along(rule, "hold", "base").map((x) => [x.value, x.used]), [[4, false], [5, false], [6, true]])
  assert.deepEqual(along(rule, "none", "base"), [])
})
