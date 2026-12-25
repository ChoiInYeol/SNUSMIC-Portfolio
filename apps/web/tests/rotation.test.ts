import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import test from "node:test"

import { changesOf, decode, frameBefore, framesOf, rotationOf, stageOf, weeksOnSide, type RotationRow } from "../lib/rotation.ts"
import { MarketSchema, SectorsSchema } from "../lib/schemas.ts"

const read = (file: string) => JSON.parse(readFileSync(new URL(`../data/${file}.json`, import.meta.url), "utf8"))
const market = MarketSchema.parse(read("market")), sectors = SectorsSchema.parse(read("sectors"))
const row = (name: string, path: string, rs: number, before: number): RotationRow =>
  ({ name, path, rs, before, stage: stageOf(rs, rs - before), stocks: 9, return_1m: null, return_3m: null, breadth: null, calls: { targets: 0, hits: 0 } })

test("the stage counted here is the one Python published", () => {
  for (const i of market.industries) assert.equal(stageOf(i.rs, i.rs - i.rs_month_ago), i.stage, i.name)
  assert.deepEqual([stageOf(50, 0), stageOf(49, 0)], ["주도", "부진"]) // on most days no industry stands still
})

for (const key of ["KR", "US"] as const) {
  test(`${key}: a year of weeks, then today`, () => {
    const now = market.industries.filter((i) => i.market === key), lines = sectors.industries.filter((i) => i.market === key)
    const year = rotationOf(key, market.as_of_by_market[key], now, { weeks: sectors.weeks[key], all: sectors.all[key], industries: lines })
    const { dates, index, rows } = year
    assert.equal(dates.length, 53)
    assert.equal(index.length, dates.length)
    assert.equal(dates.at(-1), market.as_of_by_market[key])
    assert.ok(dates.every((day, i) => !i || dates[i - 1]! < day))
    assert.equal(rows.length, now.length)
    for (const r of rows) {
      const frames = framesOf(r, dates.length), line = lines.find((l) => l.name === r.name)!
      assert.equal(frames.length, dates.length)
      assert.deepEqual(frames.at(-1), { rs: r.rs, change: r.rs - r.before, stage: r.stage })
      const week = sectors.weeks[key].indexOf(dates[10]!), frame = frames[10]
      if (frame) assert.ok(Math.abs(frame.rs - line.rs[week]!) <= 0.5 && Math.abs(frame.change - (line.rs[week]! - line.rs[week - 4]!)) <= 1)
    }
  })
}

test("a week that ended today is not counted twice", () => {
  const now = market.industries.filter((i) => i.market === "KR"), weeks = sectors.weeks.KR
  const year = rotationOf("KR", weeks.at(-1)!, now, { weeks, all: sectors.all.KR, industries: sectors.industries.filter((i) => i.market === "KR") })
  assert.equal(new Set(year.dates).size, 53)
})

test("weeks without a rank stay empty", () => {
  assert.deepEqual(decode("0099"), [null, 99])
  const frames = framesOf(row("a", "0000000040506070", 80, 40), 5)
  assert.deepEqual(frames.map((f) => f && [f.rs, f.change]), [null, null, null, null, [80, 40]])
})

test("since when an industry is strong or weak", () => {
  assert.equal(weeksOnSide([60, 40, 55, 61], 70), 2)
  assert.equal(weeksOnSide([60, 40, 55, 61], 30), 0)
  assert.equal(weeksOnSide([60, 70], 80), null)
  assert.equal(weeksOnSide([null, 70], 80), 1)
})

test("changes are counted from a finished week, not from the days since", () => {
  const dates = ["2026-11-20", "2026-11-27", "2026-12-04", "2026-12-11", "2026-12-18", "2026-12-23"]
  assert.equal(dates[frameBefore(dates, 1)], "2026-12-18")
  assert.equal(dates[frameBefore(dates, 4)], "2026-11-27")
  assert.equal(dates[frameBefore([...dates.slice(0, 5), "2026-12-21"], 1)], "2026-12-11") // a Monday looks back to the Friday before last
})

test("only a stage that RS itself carried is a change", () => {
  const dates = ["2026-12-11", "2026-12-18", "2026-12-23"], lead = "40404040"
  const rows = [
    row("새 주도", `${lead}4544`, 58, 50), // weak and rising → strong and rising
    row("돌아선 업종", `40404040${"4030"}`, 41, 35), // falling → rising
    row("꺾인 업종", `50505050${"7072"}`, 60, 70), // leading → fading
    row("제자리", `50505050${"5555"}`, 56, 57), // the stage flips, RS does not move
  ]
  const { since, entered, turning, left } = changesOf({ dates, rows }, 1)
  assert.equal(dates[since], "2026-12-18")
  assert.deepEqual([entered, turning, left].map((l) => l.map((m) => m.name)), [["새 주도"], ["돌아선 업종"], ["꺾인 업종"]])
  assert.deepEqual(entered[0], { name: "새 주도", from: "개선", to: "주도", before: 44, rs: 58 })
})
