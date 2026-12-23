import assert from "node:assert/strict"
import { test } from "node:test"

import { QuotesSchema, type Quote } from "../lib/prices/contract.ts"
import { createQuotes, type Deps } from "../lib/prices/store.ts"
import { daily, joined, quotes } from "../lib/prices/yahoo.ts"

QuotesSchema.parse({ quotes: {} }) // the store loads this module with its first answer; here it is loaded already, so that the clock below can count the steps
const DAY = 86_400, SEOUL = 9 * 3600
/** 09:00 in Seoul on the given day of 2026-12, as Yahoo stamps it. */
const at = (day: number, minute = 0) => Date.UTC(2026, 11, day) / 1000 + minute * 60
const series = (symbol: string, rows: [number, number | null, number][], meta = {}) => ({
  meta: { symbol, currency: "KRW", gmtoffset: SEOUL, ...meta },
  timestamp: rows.map(([time]) => time),
  indicators: { quote: [{ open: rows.map((r) => r[1]), high: rows.map((r) => r[1]), low: rows.map((r) => r[1]), close: rows.map((r) => r[1]), volume: rows.map((r) => r[2]) }] },
})

test("the session Yahoo has not filled in is built from its 15-minute bars, ending at the last price", () => {
  const long = series("005930.KS", [[at(21), 100, 5], [at(22), 101, 5], [at(23), null, 0]])
  const short = series("005930.KS", [[at(22), 101, 1], [at(23), 102, 2], [at(23, 15), 106, 3], [at(23, 30), 103, 4]], { regularMarketPrice: 104, regularMarketTime: at(23, 390) })
  const bars = joined(long, short)
  assert.deepEqual(bars.map((b) => b.close), [100, 101, 104])
  assert.deepEqual([bars[2]!.open, bars[2]!.high, bars[2]!.low, bars[2]!.volume], [102, 106, 102, 9])
  assert.equal(bars[2]!.day - bars[1]!.day, 1)
})

test("two sessions not filled in end at the closes Yahoo states, not at the last minute bar", () => {
  const long = series("^KS11", [[at(21), 100, 0], [at(22), null, 0], [at(23), null, 0]])
  const short = series("^KS11", [[at(22), 90, 1], [at(23), 95, 2]], { regularMarketPrice: 97, regularMarketTime: at(23, 390), previousClose: 92 })
  assert.deepEqual(joined(long, short).map((b) => [b.close, b.high]), [[100, 100], [92, 92], [97, 97]])
})

test("a halted share keeps no bars for the days without volume, an index keeps all of its days", () => {
  const rows: [number, number, number][] = [[at(21), 100, 5], [at(22), 100, 0]]
  assert.equal(joined(series("005930.KS", rows), series("005930.KS", [])).length, 1)
  assert.equal(joined(series("^KS11", rows), series("^KS11", [])).length, 2)
})

test("bars belong to the exchange's day, not to the day in UTC", () => {
  const [bar] = daily([{ day: Math.floor((at(23) - 3600 + SEOUL) / DAY), open: 1, high: 1, low: 1, close: 1, volume: 1 }])
  assert.equal(new Date(bar!.day * DAY * 1000).toISOString().slice(0, 10), "2026-12-23")
})

/** A store on a clock the test moves by hand. */
function setup(answer: (keys: string[]) => Record<string, Quote> | null) {
  let now = 0, visible = true, hours: (at: number) => boolean = () => true, opens = Infinity
  const timers = new Map<number, { at: number; run: () => void }>(), calls: string[][] = []
  const deps: Deps = {
    fetch: (async (url: string, { signal }: RequestInit) => {
      const keys = new URL(url, "http://x").searchParams.get("of")!.split(",")
      calls.push(keys)
      assert.ok(signal, "a request that never ends would stop all others")
      const quotes = answer(keys)
      return quotes ? Response.json({ quotes }) : new Response("", { status: 503 })
    }) as unknown as typeof fetch,
    now: () => now, visible: () => visible, moving: (_, at) => hours(at), movesAt: () => opens,
    after: (run, ms) => { const id = Math.random(); timers.set(id, { at: now + ms, run }); return id },
    cancel: (id) => timers.delete(id as number),
  }
  async function pass(ms: number) {
    const end = now + ms
    for (;;) {
      const next = [...timers].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at)[0]
      if (!next) break
      timers.delete(next[0]); now = next[1].at; next[1].run()
      for (let i = 0; i < 3; i++) await new Promise((done) => setImmediate(done))
    }
    now = end
  }
  return {
    store: createQuotes(deps), calls, pass, hide: () => { visible = false }, show: () => { visible = true },
    /** The market is open until `end` and from `next` on. */
    trade: (end: number, next = Infinity) => { hours = (at) => at < end || at >= next; opens = next },
  }
}
const quote = (price: number, time = 1): Quote => ({ price, previous: 1, at: time, day: [] })

test("the keys on a page go out in one sorted request and are asked for again every minute", async () => {
  let price = 10
  const { store, calls, pass } = setup((keys) => Object.fromEntries(keys.map((k) => [k, quote(price, price)])))
  let told = 0
  store.watch("NVDA", () => told++); store.watch("005930", () => told++); store.watch("NVDA", () => told++)
  await pass(100)
  assert.deepEqual(calls, [["005930", "NVDA"]])
  assert.equal(store.get("NVDA")?.price, 10)
  assert.equal(told, 3)
  price = 11
  await pass(60_100)
  assert.equal(calls.length, 2)
  assert.equal(store.get("NVDA")?.price, 11)
})

const HOUR = 3_600_000
const same = (keys: string[]) => Object.fromEntries(keys.map((k) => [k, quote(1)]))

test("a hidden tab asks for nothing; coming back does", async () => {
  const page = setup(same)
  page.store.watch("NVDA", () => {})
  await page.pass(100)
  page.hide(); await page.pass(HOUR)
  assert.equal(page.calls.length, 1)
  page.show(); page.store.wake(); await page.pass(100)
  assert.equal(page.calls.length, 2)
})

test("a price from before the close is asked for once more after it, then not until the market opens again", async () => {
  const page = setup(same)
  page.trade(HOUR, 10 * HOUR)
  page.store.watch("NVDA", () => {})
  await page.pass(100)
  page.hide(); await page.pass(2 * HOUR)
  page.show(); page.store.wake(); await page.pass(100)
  assert.equal(page.calls.length, 2, "seen at noon, looked at again in the evening: this answer is the close")
  await page.pass(7 * HOUR)
  assert.equal(page.calls.length, 2)
  await page.pass(1.1 * HOUR)
  assert.ok(page.calls.length > 3, "the page was left open across the opening")
})

test("a page with prices opened after one without asks again", async () => {
  const page = setup(same)
  page.store.watch("NVDA", () => {})()
  await page.pass(HOUR)
  page.store.watch("NVDA", () => {}); await page.pass(100)
  const before = page.calls.length
  await page.pass(60_100)
  assert.equal(page.calls.length, before + 1)
})

test("however requests are worded, Yahoo is asked for a symbol once in a while", async (t) => {
  const asked: string[] = []
  t.mock.method(globalThis, "fetch", async (url: string) => {
    const symbols = new URL(url).searchParams.get("symbols")!.split(",")
    asked.push(...symbols)
    return Response.json({ spark: { result: symbols.filter((s) => s !== "GONE").map((symbol) => ({ symbol, response: [{ meta: { symbol, gmtoffset: 0, regularMarketPrice: 5, regularMarketTime: 9 } }] })) } })
  })
  assert.deepEqual([...(await quotes(["A", "GONE", "B"], 0)).keys()], ["A", "B"])
  assert.deepEqual([...(await quotes(["B", "GONE", "C"], 19_000)).keys()], ["B", "C"])
  assert.deepEqual(asked, ["A", "GONE", "B", "C"])
  await quotes(["A"], 20_000)
  assert.deepEqual(asked.slice(4), ["A"])
})

test("a service that is down is asked ever less often, and the last price stays", async () => {
  let up = true
  const { store, calls, pass } = setup((keys) => (up ? Object.fromEntries(keys.map((k) => [k, quote(5)])) : null))
  store.watch("NVDA", () => {})
  await pass(100)
  up = false
  await pass(3_600_000)
  assert.equal(store.get("NVDA")?.price, 5)
  assert.ok(calls.length < 12, `${calls.length} requests in an hour`)
})
