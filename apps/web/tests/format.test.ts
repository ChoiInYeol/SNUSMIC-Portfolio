import assert from "node:assert/strict"
import { test } from "node:test"

import { krw, pct } from "../lib/format.ts"

test("a change too small to show has no sign", () => {
  assert.deepEqual([-0.04, 0.04, -0.05001, 0, -12.34].map((v) => pct(v)), ["0.0%", "0.0%", "-0.1%", "0.0%", "-12.3%"])
  assert.deepEqual([pct(-0.4, 0), pct(4.26, 1, false), pct(-4.26, 1, false), pct(null)], ["0%", "4.3%", "-4.3%", "–"])
})

test("won are written in the unit people say", () => {
  assert.deepEqual([-1_234_567, 123_456_789, 950, 12_345_678_901, 1_234_567_890_123].map(krw), ["-123만원", "1.23억원", "950원", "123억원", "1.2조원"])
})
