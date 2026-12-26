import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"

import { IdeasSchema, type Earned, type IdeaItem } from "../lib/schemas.ts"
import { dayBy, earlyText, earnedText, elsewhere, entryOf, entryText, upToNow, winsOf } from "../lib/signals.ts"

const ideas = IdeasSchema.parse(JSON.parse(readFileSync(new URL("../data/ideas.json", import.meta.url), "utf8")))
const quote = (price: number) => ({ price, previous: null, at: 0, day: [] })
const levels = { usdkrw: 1400, indices: { ...ideas.indices, KOSPI: [{ day: "2026-12-23", close: 4000 }, { day: "2026-12-24", close: 4000 }] as typeof ideas.indices.KOSPI } }
const signal = { day: "2026-08-21", entry_date: "2026-08-24", price: 142.7, return_pct: 50, index: "KOSPI", index_pct: -10 } satisfies IdeaItem["signal"]
const item = { market: "US" as const, ticker: "MRNA", name: "모더나", price: 200, signal }, came = entryOf(item)!, waiting = entryOf({ ...item, signal: { ...signal, entry_date: null, price: null, return_pct: null, index_pct: null } })!
const near = (a: number | null, b: number) => assert.ok(a !== null && Math.abs(a - b) < 1e-9, `${a} is not ${b}`)

test("what a held share has made is carried on with the price, and an American one with the won as well", () => {
  near(upToNow(came, {}, levels).return_pct, 50)
  near(upToNow(came, {}, levels).index_pct, -10)
  const now = upToNow(came, { MRNA: quote(220), USDKRW: quote(1540), KOSPI: quote(4400) }, levels)
  assert.equal(now.last, 220)
  near(now.return_pct, 100 * (1.5 * 1.1 * 1.1 - 1))
  near(now.index_pct, 100 * (0.9 * 1.1 - 1)) // the KOSPI is in won
  assert.equal(upToNow({ ...came, index_pct: null }, {}, levels).index_pct, null)
  // One that still waits for its first open has made nothing, and what a sold one has brought stays.
  const sold = { ...came, status: "sold" as const, exit_date: "2026-11-09" }
  assert.deepEqual([upToNow(waiting, { MRNA: quote(220) }, levels), upToNow(sold, { MRNA: quote(220) }, levels), entryOf({ ...item, signal: null })], [waiting, sold, null])
})

test("a purchase is told with its day, its price and the index's ETF, and as a backtest when nobody had been told of it", () => {
  const say = (p = came, since: string | null = "2026-12-24", as_of = "2026-12-24") => entryText(p, { as_of, record: { since } as Parameters<typeof entryText>[1]["record"] })
  assert.equal(say(), "편입일 08.24(백테스트), 편입가 $142.70, 현재 수익률 +50.0%, 벤치마크(코스피 ETF) -10.0%")
  assert.equal(say({ ...came, index_pct: null }, "2026-08-21", "2027-01-04"), "편입일 2026.08.24, 편입가 $142.70, 현재 수익률 +50.0%")
  assert.deepEqual([say(waiting), say(came, null)?.includes("(백테스트)")], [null, true])
  assert.deepEqual([dayBy("2026-08-21", "2026-12-24"), dayBy("2025-08-21", "2026-12-24")], ["08.21", "2025.08.21"])
})

test("the backtest is named as long as one of the days told is before the first published evening", () => {
  assert.deepEqual([earlyText(["2026-12-24", null, undefined], "2026-12-24"), earlyText([], "2026-12-24")], [null, null])
  assert.equal(earlyText([null, "2026-12-24", "2026-12-23"], "2026-12-24"), "2026.12.24 공개 전의 편입과 편출은 같은 규칙을 과거 시세에 적용한 백테스트입니다.")
})

test("the shares sold with a gain are told as a part of all that were sold", () => {
  const sold = { day: "2026-03-27", avg_return_pct: 0, avg_index_pct: 0, picks: [] }
  assert.deepEqual([winsOf({ ...sold, scored: 6, won: 4 }), winsOf({ ...sold, scored: 1222, won: 1 })], [{ rate: "67%", of: "6종목 중 4종목", count: "6" }, { rate: "0%", of: "1,222종목 중 1종목", count: "1,222" }])
})

const earned = (return_pct: number, kospi: number | null = 11.01): Earned => ({ day: "2026-11-20", entry_date: "2026-11-23", return_pct, indexes: [{ key: "KOSPI", return_pct: kospi }, { key: "SP500", return_pct: 2.64 }] })

test("a strategy's return is told with the day it is counted from and beside the ETFs that have a price", () => {
  const say = (signal: Earned | null, since: string | null = "2026-11-20") => earnedText({ as_of: "2026-12-24", signal, record: { since } })
  assert.equal(say(earned(9.57)), "누적 수익률 +9.6%(11.23 편입 이후). 벤치마크 코스피 ETF +11.0%, S&P 500 ETF +2.6%")
  assert.equal(say(earned(-0.03, null)), "누적 수익률 0.0%(11.23 편입 이후). 벤치마크 S&P 500 ETF +2.6%")
  assert.equal(say(null), null)
  // Counted from a purchase that nobody was told of, it is the backtest's in part.
  for (const since of ["2026-11-21", null]) assert.ok(say(earned(9.57), since)!.startsWith("누적 수익률 +9.6%(11.23 편입 이후, 백테스트 포함). "))
})

test("the cost of an opportunity is counted in won: the same money as cash, and in the index's ETFs", () => {
  const rows = elsewhere(earned(9.57, -7.57), 1e8)
  assert.deepEqual(rows.map((r) => [r.name, r.made, Math.round(r.worth), Math.round(r.against)]), [["현금", 0, 100_000_000, -9_570_000], ["코스피 ETF", -7.57, 92_430_000, -17_140_000], ["S&P 500 ETF", 2.64, 102_640_000, -6_930_000]])
  assert.deepEqual(elsewhere(earned(-5, null), 3e7).map((r) => [r.name, Math.round(r.against)]), [["현금", 1_500_000], ["S&P 500 ETF", 2_292_000]])
})
