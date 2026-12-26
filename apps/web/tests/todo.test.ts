import assert from "node:assert/strict"
import { test } from "node:test"

import type { IdeaItem, Trade, Trend } from "../lib/schemas.ts"
import { countsText, decidesText, dueOf, marketText, phaseOf, slippedText, standingOf, standingText, todoOf, turnsOf, waitingText, warningOf } from "../lib/todo.ts"

const seoul = (text: string) => new Date(`${text}:00+09:00`)
const bought: Trade = { market: "US", day: "2026-12-28", lines: ["새로 살 종목: 모더나"], sell: [], buy: ["MRNA"] }
const sold: Trade = { market: "KR", day: "2026-12-29", lines: ["팔 종목: 삼성전자"], sell: ["005930"], buy: [] }
/** The three strongest as told on Monday the 28th, decided on Thursday's close, and dual momentum as told on the same evening. */
const top3 = { market: "US" as const, as_of: "2026-12-24", next: "2026-12-31", trades: [bought] }
const dual = { market: "KR" as const, as_of: "2026-12-28", next: "2026-12-30", trades: [bought, sold] }

test("what was decided is to be done until the session it was meant for has ended", () => {
  const say = (now: string | null, at = now!) => todoOf(dual.trades, seoul(at), now ? seoul(now) : null)
  assert.deepEqual(say("2026-12-28T19:10"), [{ when: "미국 오늘 23:30에 시가로 사고팝니다.", lines: bought.lines }, { when: "국내 내일 09:00에 시가로 사고팝니다.", lines: sold.lines }])
  assert.deepEqual(say(null, "2026-12-28T00:00").map((t) => t.when), ["미국 12.28(월) 23:30에 시가로 사고팝니다.", "국내 12.29(화) 09:00에 시가로 사고팝니다."], "a page built hours before")
  assert.deepEqual(say("2026-12-29T01:00")[0], { when: "미국 시장이 어제 23:30에 열렸습니다.", lines: bought.lines }, "the open is behind us, the session still runs")
  assert.deepEqual(say("2026-12-29T07:00").map((t) => t.when), ["국내 오늘 09:00에 시가로 사고팝니다."])
  assert.deepEqual(say("2026-12-29T15:30"), [])
})

test("an evening without the decision that was due is no evening without trades", () => {
  const phases = (s: typeof top3 | typeof dual, days: string[]) => days.map((t) => phaseOf(s, seoul(t)))
  // Tuesday brings Monday's close of New York, Friday evening the decision of Thursday's.
  assert.deepEqual(phases(top3, ["2026-12-28T19:10", "2026-12-29T21:29", "2026-12-29T21:30", "2027-01-01T21:29", "2027-01-01T21:30", "2027-01-05T21:30"]), ["ahead", "ahead", "late", "late", "overdue", "ended"])
  assert.deepEqual(phases({ ...dual, as_of: "2026-12-29" }, ["2026-12-29T23:59", "2026-12-30T08:00", "2026-12-30T21:29", "2026-12-30T21:30"]), ["ahead", "tonight", "tonight", "overdue"])
  // Friday's close is not late over the weekend, whatever the hour.
  assert.deepEqual(phases({ ...top3, as_of: "2027-01-07", next: "2027-01-15" }, ["2027-01-10T23:00", "2027-01-11T21:00", "2027-01-11T22:00"]), ["ahead", "ahead", "late"])
  assert.match(warningOf(top3, "overdue")!, /^12\.31\(목\) 리밸런싱 결과가 아직 올라오지 않았습니다\. 사고팔 종목이 있을 수 있습니다\. 지금 보이는 것은 12\.24 종가까지의 내용입니다\.$/)
  assert.match(warningOf(top3, "late")!, /^갱신이 늦어지고 있습니다\./)
  assert.deepEqual([warningOf(top3, "ahead"), warningOf(top3, "tonight")], [null, null])
})

test("a deciding day whose data has not come in keeps what is held, and is waited for", () => {
  const s = { ...dual, as_of: "2026-12-30" }
  assert.equal(phaseOf(s, seoul("2026-12-30T19:10")), "lacking")
  assert.match(warningOf(s, "lacking")!, /^12\.30\(수\) 리밸런싱에 필요한 자료가 아직 다 들어오지 않아 보유 종목을 그대로 둡니다\./)
  assert.equal(phaseOf(s, seoul("2027-01-04T21:30")), "overdue", "and the evening after that has not come at all")
})

test("the next decision is told with the evening on which it is heard of", () => {
  assert.equal(decidesText(top3, "ahead", null), "다음 리밸런싱일: 12.31(목), 결과는 01.01(금) 저녁")
  assert.equal(decidesText(top3, "ahead", seoul("2026-12-31T09:00")), "다음 리밸런싱일: 12.31(목), 결과는 내일 저녁")
  assert.equal(decidesText(dual, "ahead", null), "다음 리밸런싱일: 12.30(수), 결과는 그날 저녁")
  assert.equal(decidesText(dual, "tonight", seoul("2026-12-30T09:00")), "다음 리밸런싱일: 12.30(수), 결과는 오늘 저녁")
  assert.deepEqual([decidesText(dual, "overdue", null), decidesText(dual, "lacking", null)], [null, null])
})

test("a page that was built once knows every hour at which it would be wrong", () => {
  for (const s of [top3, dual, { ...dual, next: dual.as_of }]) {
    const turns = turnsOf(s), say = (ms: number) => JSON.stringify([dueOf(s.trades, new Date(ms)).length, warningOf(s, phaseOf(s, new Date(ms))), phaseOf(s, new Date(ms)) === "ended"])
    for (let ms = seoul("2026-12-28T19:00").getTime(); ms < seoul("2027-01-20T00:00").getTime(); ms += 1_800_000) {
      if (say(ms) !== say(ms - 60_000)) assert.ok(turns.includes(ms), new Date(ms).toISOString())
    }
  }
})

test("counts are for the whole holding while there is a trade, and for a first purchase otherwise", () => {
  assert.match(countsText(true, "ahead"), /이미 가진 수량과 다른 만큼만 사고파세요\.$/)
  assert.match(countsText(false, "ahead"), /지금 시작할 때 살 수량입니다\./)
  assert.match(countsText(false, "overdue"), /바뀔 수 있습니다\.$/)
})

const row = (ticker: string, rank: number | null, over: Partial<IdeaItem> = {}): IdeaItem => ({ market: "US", ticker, name: ticker, price: 1, quote_date: "2026-12-24", reason: "S&P 500", weight_pct: 33.33, rs: 90, rank, gain_pct: 50, traded_krw: null, signal: null, ...over })
const trend: Trend = { average: 100, parts: [], markets: [{ market: "KR", index: "KOSPI", up: false, gap: -12.5, as_of: "2026-12-28" }, { market: "US", index: "SP500", up: true, gap: 3.2, as_of: "2026-12-24" }] }

test("a strategy that goes by rank warns of a share that would be sold, but not while there are no ranks", () => {
  const items = [row("A", 1), row("B", 6), row("C", 7), row("D", null)]
  assert.equal(slippedText({ items, waiting: [row("E", 2)], trend: null }), "지금 6위 밖에 있는 종목: C(7위), D(순위 없음). 리밸런싱일에도 그러면 팝니다.")
  assert.equal(slippedText({ items: items.slice(0, 2), waiting: [row("E", 2)], trend: null }), null)
  assert.equal(slippedText({ items: [row("A", null), row("B", null)], waiting: [], trend: null }), null, "the data for the ranks has not come in")
  assert.equal(slippedText({ items, waiting: [row("E", 2)], trend }), null)
})

test("a share is about to be bought or sold, held, next in line, or only on the list", () => {
  const list = { items: [row("MRNA", 1), row("B", 2)], waiting: [row("C", 4), row("D", 9)], trend: null, trades: [{ ...bought, sell: ["GONE", "D"] }] }
  assert.deepEqual(["MRNA", "GONE", "D", "B", "C", "X"].map((t) => standingOf(list, t)?.state), ["buy", "sell", "sell", "held", "next", undefined])
  assert.equal(standingOf({ ...list, trades: [] }, "D")?.state, "listed")
  const say = (ticker: string, now: Date | null = null) => standingText({ name: "상위 3종목", trend: null }, standingOf(list, ticker)!, now)
  assert.equal(say("MRNA", seoul("2026-12-28T19:10")), "상위 3종목 전략이 미국 오늘 23:30 시가에 사기로 한 종목입니다. 지금 1위입니다.")
  assert.equal(say("GONE"), "상위 3종목 전략이 미국 12.28(월) 23:30 시가에 팔기로 한 종목입니다.")
  assert.equal(say("B"), "상위 3종목 전략이 보유한 종목입니다. 지금 2위입니다.")
  assert.equal(say("C"), "상위 3종목 전략이 보유하지 않은 종목입니다. 지금 4위입니다. 보유 종목이 6위 밖으로 밀리면 리밸런싱일에 순위가 높은 것부터 삽니다.")
  const waits = { items: [], waiting: [row("SK", 1, { market: "KR" })], trend, trades: [] }
  assert.equal(standingText({ name: "듀얼 모멘텀", trend }, standingOf(waits, "SK")!, null), "듀얼 모멘텀 전략의 매수 대기 종목입니다. 리밸런싱일 종가에 코스피가 100일선보다 높으면 순서대로 삽니다.")
})

test("an index's place is told with what it means for the shares of its country", () => {
  const kospi = { market: "KR", index: "KOSPI" } as const, sp500 = { market: "US", index: "SP500" } as const
  const say = (...of: Parameters<typeof marketText>) => marketText(...of).join("")
  assert.equal(say(kospi, -12.5, 100, false), "코스피가 100일선보다 12.5% 낮아 국내 종목은 사지 않습니다.")
  assert.equal(say(sp500, 3.21, 100, true), "S&P 500이 100일선보다 3.2% 높아 미국 종목을 보유합니다.")
  assert.equal(say(sp500, 3.21, 100, false), "S&P 500이 100일선보다 3.2% 높아 미국 종목을 살 수 있습니다.")
  assert.equal(say(kospi, -1.2, 100, true), "코스피가 100일선보다 1.2% 낮습니다. 리밸런싱일 종가에도 낮으면 국내 종목을 팝니다.")
  assert.equal(say(sp500, -0.1, 100, false), "S&P 500이 100일선과 거의 같습니다. 리밸런싱일 종가가 100일선보다 높아야 미국 종목을 보유합니다.")
  assert.equal(waitingText({ ...sp500, up: true }, 100), "리밸런싱일에 새로 살 종목이 필요하면 순서대로 삽니다.")
})
