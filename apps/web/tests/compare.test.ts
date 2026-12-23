import assert from "node:assert/strict"
import { test } from "node:test"

import { costOf, tradesOf } from "../components/stock/trade.ts"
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

test("fills join into purchases, and the open one has no sale", () => {
  type Fill = Parameters<typeof tradesOf>[0][number]
  const fill = (over: Pick<Fill, "date" | "side" | "price" | "entry_date"> & Partial<Fill>): Fill => ({ ticker: "A", name: "A", market: "KR", entry_price: over.price, pnl_krw: null, return_pct: null, reason: "매수 리포트", ...over })
  const trades = tradesOf([
    fill({ date: "2026-11-10", side: "buy", price: 211, entry_date: "2026-11-10" }),
    fill({ date: "2024-11-12", side: "sell", price: 151, entry_date: "2024-06-28", return_pct: -1.5, reason: "손절가 이탈" }),
    fill({ date: "2024-06-28", side: "buy", price: 153, entry_date: "2024-06-28" }),
  ])
  assert.deepEqual(trades.map((t) => [t.entry_date, t.exit_date, t.return_pct]), [["2026-11-10", null, null], ["2024-06-28", "2024-11-12", -1.5]])
})

test("the live return of a position starts at the published one, costs and exchange rate included", () => {
  const held = { price: 4.93, return_pct: -6.35 } // paid 5.20: the price alone says -5.2%
  assert.ok(Math.abs((held.price / costOf(held) - 1) * 100 - held.return_pct) < 1e-9)
  assert.ok(Math.abs((held.price * 1.1 / costOf(held) - 1) * 100 - (0.9365 * 1.1 - 1) * 100) < 1e-9)
})
