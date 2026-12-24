import assert from "node:assert/strict"
import { test } from "node:test"

import { bookNow, crowded, moveOf, type Holding, type Placed } from "../lib/book.ts"
import { gapNow, leaning } from "../lib/gap.ts"
import { ageOf, dayWord, isOver, stampOf } from "../lib/moments.ts"
import { closeBefore, closing, isMoving, movesAt, opening, sessionAfter, shelfLife } from "../lib/prices/session.ts"
import { holdsText, isQuiet, sized } from "../lib/sizing.ts"

const seoul = (text: string) => new Date(`${text}:00+09:00`)
const iso = (ms: number) => new Date(ms).toISOString().slice(0, 16)
const seconds = (text: string) => seoul(text).getTime() / 1000
const near = (a: number, b: number, by = 1e-9) => assert.ok(Math.abs(a - b) <= by, `${a} is not ${b}`)

test("New York opens at 23:30 in Seoul in winter and at 22:30 in summer", () => {
  assert.equal(iso(opening("US", "2026-12-23")), "2026-12-23T14:30")
  assert.equal(iso(opening("US", "2027-07-01")), "2027-07-01T13:30")
  assert.equal(iso(opening("KR", "2026-12-24")), "2026-12-24T00:00")
})

test("holidays and unusual hours are the pipeline's own", () => {
  assert.equal(iso(closing("US", "2026-12-24")), "2026-12-24T18:00", "New York closes at 13:00 on Christmas Eve")
  assert.equal(iso(opening("KR", "2027-01-04")), "2027-01-04T01:00", "Seoul opens the year at 10:00")
  assert.deepEqual([sessionAfter("KR", "2026-12-24"), sessionAfter("KR", "2026-12-30"), sessionAfter("US", "2026-12-24")], ["2026-12-28", "2027-01-04", "2026-12-28"])
})

test("a price is measured against our own close of the session before it, and against Yahoo's only when we lack that one", () => {
  const kosdaq = [{ day: "2026-12-22", close: 744.27 }, { day: "2026-12-23", close: 740.53 }]
  const at = (text: string) => closeBefore("KR", { at: seconds(text), previous: 746.92 }, kosdaq) // Yahoo's: the close of the 18th
  assert.equal(at("2026-12-23T18:05"), 744.27)
  assert.equal(at("2026-12-24T09:20"), 740.53)
  assert.equal(at("2026-12-28T09:20"), 746.92, "a session on the 24th that this page has not seen lies between")
  assert.equal(closeBefore("KR", { at: seconds("2026-12-24T09:20"), previous: 178_900 }), 178_900, "a share: we keep no close of it here")
})

test("prices move from the first late one to the last, and the next time is known", () => {
  assert.deepEqual(["2026-12-24T09:14", "2026-12-24T09:15", "2026-12-24T15:54", "2026-12-24T15:55", "2026-12-25T11:00"].map((t) => isMoving("KR", seoul(t))), [false, true, true, false, false])
  assert.deepEqual(["2026-12-24T23:29", "2026-12-24T23:30", "2026-12-25T03:04", "2026-12-25T03:05"].map((t) => isMoving("US", seoul(t))), [false, true, true, false])
  assert.equal(iso(movesAt("KR", seoul("2026-12-24T08:00"))), "2026-12-24T00:15")
  assert.equal(iso(movesAt("KR", seoul("2026-12-24T16:00"))), "2026-12-28T00:15")
  assert.equal(iso(movesAt("KR", seoul("2026-12-30T16:00"))), "2027-01-04T01:15")
})

test("an answer kept while the markets rest is gone when one of them opens", () => {
  assert.deepEqual(shelfLife(["KR"], [30, 10], [900, 3600], seoul("2026-12-24T11:00")), [30, 10])
  assert.deepEqual(shelfLife(["KR"], [30, 10], [900, 3600], seoul("2026-12-24T17:00")), [900, 3600])
  assert.deepEqual(shelfLife(["KR", "US"], [30, 10], [900, 3600], seoul("2026-12-24T22:40")), [900, 2100])
  assert.deepEqual(shelfLife(["US", "KR"], [30, 10], [900, 3600], seoul("2026-12-24T09:10")), [300, 0])
})

test("a trade is due until the session it was meant for has ended", () => {
  assert.equal(isOver("US", "2026-12-23", seoul("2026-12-24T05:59")), false)
  assert.equal(isOver("US", "2026-12-23", seoul("2026-12-24T06:00")), true)
  assert.equal(isOver("KR", "2026-12-24", seoul("2026-12-24T09:10")), false)
  assert.equal(isOver("KR", "2026-12-24", seoul("2026-12-24T15:30")), true)
})

test("a day is told as today or tomorrow in Korea, and by its date when the time is not known", () => {
  assert.deepEqual([dayWord("2026-12-30", seoul("2026-12-29T19:30")), dayWord("2026-12-30", seoul("2026-12-30T00:05")), dayWord("2026-12-30", null)], ["내일", "오늘", "12.30"])
})

test("the page is late after the evening of the session it should show, and a record a week later", () => {
  const at = ["2026-12-24T19:30", "2026-12-24T21:31", "2026-12-31T21:29", "2026-12-31T21:30", "2028-01-01T00:00"].map((t) => ageOf("2026-12-24", seoul(t)))
  assert.deepEqual(at, ["fresh", "late", "late", "ended", "ended"])
})

test("a price is named by what it is: running, a close, or neither", () => {
  const close = seconds("2026-12-23T15:30")
  assert.deepEqual(stampOf("KR", seconds("2026-12-24T14:12"), seoul("2026-12-24T14:32")), { live: true, text: "국내 14:12, 20분 지연", short: "국내 20분 지연" })
  assert.equal(stampOf("KR", close, seoul("2026-12-23T20:00")).text, "국내 12.23 종가")
  assert.equal(stampOf("KR", close, seoul("2026-12-24T09:10")).text, "국내 12.23 종가, 첫 시세 09:20쯤")
  assert.equal(stampOf("KR", close, seoul("2027-01-04T10:10")).text, "국내 12.23 종가, 첫 시세 10:20쯤")
  assert.equal(stampOf("KR", close, seoul("2026-12-24T11:00")).text, "국내 12.23 종가", "a late price does not make a trading day a holiday")
  assert.deepEqual(stampOf("KR", seconds("2026-12-24T15:30"), seoul("2026-12-25T11:00")), { live: false, text: "국내 12.24 종가, 휴장", short: "국내 휴장" })
  // Seen during the session and again after it: not the close until a later answer says so.
  assert.equal(stampOf("KR", seconds("2026-12-24T13:40"), seoul("2026-12-24T17:00")).text, "국내 12.24 13:40")
  assert.equal(stampOf("US", seconds("2026-12-24T01:00"), seoul("2026-12-24T08:00")).text, "미국 12.24 01:00")
  assert.equal(stampOf("US", seconds("2026-12-25T03:00"), seoul("2026-12-25T03:10")).text, "미국 12.24 종가", "an early close")
  // The New York session of the 23rd ends on the 24th in Seoul and is still the close of the 23rd.
  assert.equal(stampOf("US", seconds("2026-12-24T06:00"), seoul("2026-12-24T09:10")).text, "미국 12.23 종가")
  assert.deepEqual(stampOf("US", seconds("2026-12-24T23:50"), seoul("2026-12-24T23:50")), { live: true, text: "미국 23:50", short: "미국 실시간" })
})

test("the gap now moves with the index from the published close, on the day itself and on the next", () => {
  const published = { gap: -10, as_of: "2026-12-23" } // a close of 90 against an average of 100
  const at = (text: string, previous: number | null = 90) => gapNow(published, { price: 103, previous, at: seconds(text), day: [] }, "KR")
  const same = gapNow(published, { price: 90, previous: 80, at: seconds("2026-12-23T15:30"), day: [] }, "KR")!
  near(same.gap, -10); near(same.line, 100)
  near(at("2026-12-24T14:00")!.gap, 3)
  assert.equal(at("2026-12-28T14:00"), null, "a session was missed: `previous` is another day's close")
  assert.equal(at("2026-12-24T14:00", null), null)
  assert.equal(gapNow(published, undefined, "KR"), null)
  near(gapNow({ gap: -10, as_of: "2026-12-24" }, { price: 103, previous: 90, at: seconds("2026-12-28T09:20"), day: [] }, "KR")!.gap, 3) // over Christmas and a weekend
})

test("on the line there is no decision to name yet", () => {
  assert.deepEqual([leaning(-0.2), leaning(0.29), leaning(0.3), leaning(-4)], [null, null, "up", "down"])
})

const holding = (over: Partial<Holding>): Holding => ({ market: "KR", ticker: "A", price: 100, weight_pct: 50, ...over })
const quote = (price: number, previous: number | null) => ({ price, previous, at: 0, day: [] })

test("a US holding moves with the won as well", () => {
  const h = holding({ market: "US", ticker: "X" })
  const move = moveOf(h, { X: quote(110, 105), USDKRW: quote(1320, 1310) }, 1300)
  near(move.since, 1.1 * (1320 / 1300)); near(move.today!, (110 / 105) * (1320 / 1310) - 1)
  assert.deepEqual(moveOf(h, {}, 1300), { since: 1, today: null })
})

test("the holdings add up by weight, and leave cash and shares without a price where they were", () => {
  const book = [holding({ ticker: "A", weight_pct: 40 }), holding({ ticker: "B", weight_pct: 40 })] // and 20 in cash
  const now = bookNow(book, { A: quote(110, 100) }, 1300)!
  near(now.since, 4); near(now.today, 4)
  // Published two sessions ago: worth 21% more than then, of which 10% today.
  const later = bookNow([holding({ weight_pct: 100 })], { A: quote(121, 110) }, 1300)!
  near(later.since, 21, 1e-6); near(later.today, 10, 1e-6)
  assert.equal(bookNow(book, {}, 1300), null)
})

test("only an industry with more than a third of the money counts as crowded, and markets stay apart", () => {
  const row = (industry: string | null, weight_pct: number, market: "KR" | "US" = "KR"): Placed => ({ market, industry, weight_pct, stage: null })
  const one = crowded([row("건설", 20), row(null, 30), row("건설", 14), row("소프트웨어", 18), row("소프트웨어", 18, "US")])
  assert.deepEqual([one?.industry, one?.weight], ["건설", 34])
  assert.equal(crowded([row("건설", 33), row(null, 60)]), null)
})

test("an order is counted at the price now or at the close, and says how the share stands either way", () => {
  const item = { market: "US" as const, ticker: "X", price: 40, weight_pct: 10 }
  const quotes = { X: quote(50, 41), USDKRW: quote(1400, 1390) }
  const [now] = sized([item], 10_000_000, 1300, quotes, "now"), [close] = sized([item], 10_000_000, 1300, quotes, "close")
  assert.deepEqual([now!.shares, now!.price], [14, 50]) // 1,000,000 over 50 × 1,400 × 1.003
  assert.deepEqual([close!.shares, close!.price], [19, 40]) // over 40 × 1,300 × 1.003
  near(now!.moved!, 25); near(close!.moved!, 25)
  const [without] = sized([item], 10_000_000, 1300, {}, "now")
  assert.deepEqual([without!.price, without!.moved], [40, null])
})

test("what the four parts hold is said in a few words, and an evening without a trade says so", () => {
  const parts = (...up: boolean[]) => up.map((u) => ({ up: u }))
  assert.deepEqual([parts(false, false), parts(true, true), parts(true, false, false, false)].map(holdsText), ["올웨더", "RS 상위 종목", "주식 4분의 1, 올웨더 4분의 3"])
  assert.ok(!isQuiet("삼성전자 매도, SK하이닉스 매수"))
})
