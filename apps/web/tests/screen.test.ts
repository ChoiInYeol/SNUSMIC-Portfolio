import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import test from "node:test"

import { StocksSchema } from "../lib/schemas.ts"
import {
  CLEAR, columnsOf, compareStocks, inRange, known, measure, MEASURE_KEYS, parseRange, parseSort, presetOf, presetPatch, PRESETS, rangeKey, rangeText, readScreen, screened, sortText, toMarket,
  type Marks, type Patch,
} from "../lib/screen.ts"

const { stocks } = StocksSchema.parse(JSON.parse(readFileSync(new URL("../data/stocks.json", import.meta.url), "utf8")))
const nothing: Marks = { reports: new Set(), held: new Set(), ideas: new Map() }

/** The address after a change, as lib/query.ts makes it. */
function after(query: string, patch: Patch): string {
  const q = new URLSearchParams(query)
  for (const [key, value] of Object.entries(patch)) if (value === null) q.delete(key); else q.set(key, value)
  return q.toString()
}

test("a range survives the address, and anything else is not a range", () => {
  for (const text of ["80..", "..30", "40..70", "-10..", "..-5.5", "0..0"]) assert.equal(rangeKey(parseRange(text)!), text)
  for (const text of ["", "..", "80", "90..10", "a..b", "1...2", null, undefined]) assert.equal(parseRange(text), null)
  assert.ok(inRange(80, { min: 80, max: null }) && inRange(30, { min: null, max: 30 }) && !inRange(null, { min: null, max: 30 }))
})

test("ranges read like an investor would say them", () => {
  const say = (key: Parameters<typeof rangeText>[0], text: string) => rangeText(key, parseRange(text)!)
  assert.equal(say("rs", "80.."), "80 이상")
  assert.equal(say("rs", "40..70"), "40~70")
  assert.equal(say("high", "-10.."), "-10% 이내")
  assert.equal(say("high", "..-30"), "-30% 이하")
  assert.equal(say("per", "..30"), "상위 30%")
  assert.equal(say("per", "10..30"), "상위 10~30%")
  assert.equal(say("size", "..200"), "200위 이내")
  assert.equal(say("size", "501.."), "501위부터")
})

test("every preset and every step on offer comes back from the address as it was set", () => {
  for (const preset of PRESETS) {
    const screen = readScreen(after("market=KR&industry=반도체와반도체장비&page=4&growth=..10&held=1", presetPatch(preset)))
    assert.equal(presetOf(screen)?.key, preset.key)
    assert.equal(screen.industry, "반도체와반도체장비") // a preset asks about shares, inside the industry chosen
    assert.equal(screen.page, 1)
    assert.equal(screen.view, preset.view ?? "trend")
    assert.equal(sortText(screen.sort), preset.sort ?? "rs")
    if (!preset.korea) assert.equal(presetOf(readScreen(after("market=US", presetPatch(preset))))?.key, preset.key)
  }
  for (const key of MEASURE_KEYS) for (const step of measure(key).steps) assert.equal(rangeKey(readScreen(`${key}=${step}`).ranges[key]!), step)
  assert.equal(presetOf(readScreen("rs=80..&high=-10..&roe=..30")), null)
  assert.equal(presetOf(readScreen("")), null)
  assert.deepEqual(readScreen(after("q=삼성&industry=은행&per=..10&reports=1&sort=-per&cols=value&page=3", CLEAR)), readScreen(""))
})

test("a sort is best first unless a minus turns it round", () => {
  assert.deepEqual(parseSort("size", "KR"), { key: "size", desc: false })
  assert.deepEqual(parseSort("-size", "KR"), { key: "size", desc: true })
  assert.deepEqual(parseSort("rise", "KR"), { key: "rise", desc: true })
  for (const wrong of [null, "", "-", "name", "toString"]) assert.deepEqual(parseSort(wrong, "KR"), { key: "rs", desc: true })
  assert.deepEqual(parseSort("per", "US"), { key: "rs", desc: true })
  for (const key of MEASURE_KEYS) for (const text of [key, `-${key}`]) assert.equal(sortText(parseSort(text, "KR")), text)
})

test("shares without a figure never match a filter on it and come last either way", () => {
  const korea = stocks.filter((s) => s.market === "KR"), loss = korea.filter((s) => s.earnings == null).length
  assert.ok(loss > 0)
  const all = screened(stocks, readScreen("per=..99"), nothing)
  assert.equal(all.length, korea.length - loss)
  for (const desc of [true, false]) {
    const sorted = [...korea].sort((a, b) => compareStocks(a, b, { key: "per", desc }))
    assert.ok(sorted.slice(-loss).every((s) => s.earnings == null) && sorted.slice(0, -loss).every((s) => s.earnings != null))
  }
})

test("filters agree with a plain count", () => {
  const near = stocks.filter((s) => s.market === "KR" && s.rs >= 80 && s.from_high != null && s.from_high >= -10)
  assert.deepEqual(new Set(screened(stocks, readScreen("rs=80..&high=-10.."), nothing)), new Set(near))
  const cheap = stocks.filter((s) => s.market === "KR" && (s.earnings ?? 0) >= 70 && (s.roe ?? 0) >= 70) // 70 of 99 is the top 30%
  assert.equal(screened(stocks, readScreen("per=..30&roe=..30"), nothing).length, cheap.length)
  const [first] = near
  const marks: Marks = { reports: new Set([first!.ticker]), held: new Set(), ideas: new Map([[first!.ticker, "매수 대기"]]) }
  assert.deepEqual(screened(stocks, readScreen("reports=1&idea=1"), marks), [first])
  assert.deepEqual(screened(stocks, readScreen("held=1"), marks), [])
  assert.ok(screened(stocks, readScreen(`q=${first!.name.slice(0, 2)}`), marks).includes(first!))
})

test("the US list never asks for what is known of Korean shares only", () => {
  const america = readScreen("market=US&per=..30&roe=..30&dividend=..10&sort=per")
  assert.deepEqual(Object.keys(america.ranges), ["dividend"])
  assert.equal(america.sort.key, "rs")
  for (const view of ["trend", "value"] as const) assert.ok(columnsOf({ ...america, view }).every((key) => known(key, "US")))
  const moved = after("industry=은행&at=은행&per=..30&rs=80..&sort=per&page=2", toMarket("US"))
  assert.equal(moved, "rs=80..&market=US")
  assert.equal(after(moved, toMarket("KR")), "rs=80..")
})

test("a column is shown for whatever the list is filtered or sorted by", () => {
  const columns = columnsOf(readScreen("per=..30&sort=size"))
  assert.ok(columns.includes("per") && columns.includes("size") && !columns.includes("roe"))
  assert.equal(new Set(columns).size, columns.length)
})
