import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import test from "node:test"

import { help, dispatchScheduled, requestRefresh, roleFor, secretMatches, splitTelegram, type TelegramUpdate } from "../lib/telegram/bot.ts"
import { oddsText, readPlan } from "../lib/telegram/odds.ts"
import { endedText, keyboard, orderCaption, orderSheet, readMessage, sheetText, stockCard, todayText } from "../lib/telegram/orders.ts"
import { monthsOf, USUAL } from "../lib/odds.ts"
import { IdeasSchema, ReportsSchema, StocksSchema } from "../lib/schemas.ts"
import { amountText, order, parseAmount } from "../lib/sizing.ts"
import { KEYS, STRATEGIES } from "../lib/strategies.ts"
import { UNRANKED } from "../lib/todo.ts"

const config = { secret: "s", chatId: "123", userId: "123", allowedChatIds: ["-1001"], githubToken: "t", repository: "owner/repo" }
const update = (text = "/status", user = 123, chat = 123, type = "private"): TelegramUpdate => ({
  update_id: 456,
  message: { message_id: 7, date: Math.floor(Date.now() / 1000), text, from: { id: user, is_bot: false }, chat: { id: chat, type } },
})
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status })

test("only the owner administers; allowed groups read; strangers and forwards are ignored", () => {
  assert.ok(secretMatches("secret", "secret"))
  assert.ok(!secretMatches("secret", null) && !secretMatches("secret", "wrong"))
  assert.equal(roleFor(update(), config), "admin")
  assert.equal(roleFor(update("/status", 999, -1001, "supergroup"), config), "member")
  assert.equal(roleFor(update("/status", 999, 999), config), null)
  const forwarded = update()
  forwarded.message!.forward_origin = { type: "user" }
  assert.equal(roleFor(forwarded, config), null)
  assert.ok(!help("member", true).includes("/refresh") && help("admin", true).includes("/refresh"))
  assert.ok(["/today", "/buy", "/top3", "/dual", "/odds", "/stock"].every((command) => help("member", false).includes(command)))
  assert.ok(help("member", true).includes("명령 없이") && !help("member", false).includes("명령 없이"), "in a room only commands are read")
})

test("a long reply is cut into messages Telegram takes, and none is lost", () => {
  const long = "한글😀".repeat(2500)
  const chunks = splitTelegram(long)
  assert.equal(chunks.join(""), long)
  assert.ok(chunks.every((c) => c.length <= 3500))
})

test("refresh dispatches main once and never queues behind an active run", async () => {
  const calls: RequestInit[] = []
  const idle = async (url: string | URL | Request, init?: RequestInit) => {
    calls.push(init ?? {})
    return String(url).includes("/runs?") ? json({ workflow_runs: [] }) : new Response(null, { status: 204 })
  }
  assert.ok((await requestRefresh(update("/refresh"), config, idle as typeof fetch)).includes("시작"))
  assert.deepEqual(JSON.parse(String(calls[1]?.body)), { ref: "main", inputs: { telegram_request_id: "456" } })
  const busy = async () => json({ workflow_runs: [{ id: 1, display_title: "refresh-daily", status: "in_progress", html_url: "https://github.com/o/r/actions/runs/1" }] })
  assert.ok((await requestRefresh(update("/refresh"), config, busy as typeof fetch)).includes("이미"))
  assert.equal(await dispatchScheduled("refresh-daily.yml", config, busy as typeof fetch), "active")
  assert.equal(await dispatchScheduled("refresh-daily.yml", { repository: "owner/repo" }), "unconfigured")
})

test("each scheduled job starts its own workflow", async () => {
  const urls: string[] = []
  const idle = async (url: string | URL | Request) => {
    urls.push(String(url))
    return String(url).includes("/runs?") ? json({ workflow_runs: [] }) : new Response(null, { status: 204 })
  }
  assert.equal(await dispatchScheduled("refresh-market.yml", config, idle as typeof fetch), "dispatched")
  assert.ok(urls.length === 2 && urls.every((url) => url.includes("/workflows/refresh-market.yml/")))
})

const ideas = IdeasSchema.parse(JSON.parse(readFileSync(new URL("../data/ideas.json", import.meta.url), "utf8")))
const strategies = KEYS.map((key) => ({ key, ...STRATEGIES[key], ...ideas.strategies[key] })), [top3, dual] = [strategies[0]!, strategies[1]!]
const reports = ReportsSchema.parse(JSON.parse(readFileSync(new URL("../data/reports.json", import.meta.url), "utf8"))).reports
const stocks = StocksSchema.parse(JSON.parse(readFileSync(new URL("../data/stocks.json", import.meta.url), "utf8"))).stocks
const now = new Date(Date.parse(`${ideas.as_of}T10:00:00Z`)), long = new Date(now.getTime() + 60 * 86_400_000) // the evening of the data, and long after the updates have ended
const shelf = { reports, stocks, strategies, usdkrw: ideas.usdkrw, now, clubLabel: (key: string) => key }

test("amounts are read the way people write them, and read back", () => {
  const cases: [string, number | null][] = [["3000만", 3e7], ["3천만원", 3e7], ["1억 5천", 1.5e8], ["1.5억", 1.5e8], ["30,000,000원", 3e7], ["3000", 3e7],
    ["1억2천3백만", 1.23e8], ["500만", 5e6], ["천만원", 1e7], ["백만원", 1e6], ["1억 천만", 1.1e8], ["10만원", 1e5], ["1000억", 1e11],
    ["삼성전자", null], ["0", null], ["", null], ["-5만", null], ["9만", null], ["2000억", null], ["만원", null], ["1억 5천 10년", null]]
  for (const [text, won] of cases) assert.equal(parseAmount(text), won, text)
  for (const won of [1e5, 1e7, 3e7, 1e8, 1.5e8, 123_450_000, 1e11]) assert.equal(parseAmount(amountText(won)), won)
  assert.deepEqual([parseAmount("0", 0), parseAmount("0원", 0), parseAmount("5만", 0), amountText(0)], [0, 0, 5e4, "0원"], "a monthly sum may be nothing")
})

test("a message is a command, a button, an amount or a share", () => {
  const read = (text: string, plain = true) => { const i = readMessage(text, plain); return i && [i.command, i.capital, i.query, i.textOnly] }
  assert.deepEqual(read("/top3@bot 3천만원"), ["/top3", 3e7, "", false])
  assert.deepEqual(read("듀얼 모멘텀 3,000만원"), ["/dual", 3e7, "", false])
  assert.deepEqual(read("3000만"), ["/buy", 3e7, "", false]) // every strategy
  // Buttons and commands of earlier versions still answer.
  for (const old of ["보유 종목과 수량 3,000만원", "보유와 수량 3,000만원", "매수 후보 3,000만원", "모델 비중 3,000만원", "모델 보유", "살 종목 3,000만원", "/follow 3000만", "/holdings", "/picks", "/buy"]) assert.equal(read(old)?.[0], "/buy", old)
  for (const old of ["매매 대기", "현황", "/trades", "/signals", "/status"]) assert.equal(read(old)?.[0], "/today", old)
  assert.deepEqual(read("/dual text"), ["/dual", null, "", true])
  assert.deepEqual(read("/odds 3000만 월 200만 10억 6년"), ["/odds", null, "3000만 월 200만 10억 6년", false])
  assert.deepEqual(read("SK 하이닉스 1억 5천"), ["/stock", 1.5e8, "SK 하이닉스", false])
  assert.deepEqual([read("/stock 005930"), read("005930"), read("삼성전자 텍스트")], [["/stock", null, "005930", false], ["/stock", null, "005930", false], ["/stock", null, "삼성전자", true]])
  assert.deepEqual(read("/top3 많이"), ["/top3", null, "많이", false]) // no amount: the words are left, and the bot says so
  assert.equal(read("점심 뭐 먹지", false), null)
  assert.deepEqual(keyboard(3e7).keyboard.flat().map((button) => read(button.text)), [["/today", null, "", false], ["/top3", 3e7, "", false], ["/dual", 3e7, "", false]])
})

test("share counts fit the money, and every line of a sheet can be read", () => {
  const kr = order({ market: "KR", price: 10_000 }, 10, 10_000_000, 1400)
  assert.deepEqual([kr.shares, kr.cost_krw], [99, 992_970])
  assert.equal(order({ market: "US", price: 5000 }, 5, 10_000_000, 1400).shares, 0)
  for (const s of strategies) for (const capital of [1e6, 3e7, 1e9]) {
    const sheet = orderSheet(capital, s, ideas.usdkrw, now)
    assert.equal(sheet.rows.length, s.items.length)
    assert.ok(sheet.rows.reduce((sum, r) => sum + r.cost_krw, 0) <= capital)
    assert.doesNotMatch(sheetText(sheet), /[—·]|NaN|undefined|null|false/)
  }
})

const share = { market: "US" as const, ticker: "NVDA", name: "엔비디아", price: 100, quote_date: "2026-12-24", reason: "S&P 500, 나스닥 100", weight_pct: 25, rs: 99, rank: 1, gain_pct: 90, traded_krw: null }
const named = (name: string, over: Partial<typeof share> | { market: "KR" } = {}) => ({ ...share, ticker: name, name, ...over })
const evening = new Date("2026-12-28T19:10:00+09:00")

test("the sheet of dual momentum tells what to trade, what each index means and which shares come next in each country", () => {
  const [kr, us] = dual.trend!.markets
  const sheet = orderSheet(3e7, {
    ...dual, as_of: "2026-12-28", next: "2026-12-30", items: [share], waiting: [named("모더나"), named("삼성전자", { market: "KR" })], news: "자금의 4분의 1을 새로 판단했습니다.",
    trades: [{ market: "US", day: "2026-12-28", lines: ["새로 살 종목: 엔비디아"], sell: [], buy: ["NVDA"] }, { market: "KR", day: "2026-12-29", lines: ["팔 종목: 한화"], sell: ["000880"], buy: [] }],
    trend: { ...dual.trend!, markets: [{ ...kr!, up: false, gap: -12.9, as_of: "2026-12-28" }, { ...us!, up: true, gap: 2.4, as_of: "2026-12-24" }] },
  }, 1400, evening)
  assert.deepEqual(sheet.todo, ["미국 오늘 23:30에 시가로 사고팝니다.", "새로 살 종목: 엔비디아", "국내 내일 09:00에 시가로 사고팝니다.", "팔 종목: 한화"])
  assert.deepEqual(sheet.how, [
    "매매 뒤 보유: 미국 종목 25%", "코스피가 100일선보다 12.9% 낮아 국내 종목은 사지 않습니다.", "S&P 500이 100일선보다 2.4% 높아 미국 종목을 보유합니다.", "자금의 4분의 1을 새로 판단했습니다.", "다음 판단일: 12.30(수), 결과는 그날 저녁",
  ])
  assert.deepEqual(sheet.notes.slice(1, 3), ["코스피가 100일선보다 높아지면 살 국내 종목: 삼성전자", "다음에 살 미국 종목: 모더나"])
  assert.equal(sheet.rows[0]!.note, "비중 25%, RS 99, S&P 500, 나스닥 100")
})

test("the sheet of the three strongest goes by rank and names what has slipped", () => {
  const quiet = { ...top3, as_of: "2026-12-24", next: "2026-12-31", trades: [], news: null, items: [share, named("옥타", { rank: 8 })], waiting: [named("모더나", { rank: 2 })] }, sheet = orderSheet(3e7, quiet, 1400, evening)
  assert.deepEqual(sheet.todo, ["지금은 사고팔 것이 없습니다."])
  assert.deepEqual(sheet.how, ["지금 6위 밖에 있는 종목: 옥타(8위). 판단일에도 그러면 팝니다.", "다음 판단일: 12.31(목), 결과는 01.01(금) 저녁"])
  assert.equal(sheet.rows[1]!.note, "비중 25%, 지금 8위, S&P 500, 나스닥 100")
  assert.ok(sheet.notes[0]!.startsWith("수량은 지금 시작할 때 살 수량입니다.") && sheet.notes.includes("다음 순위: 2위 모더나") && !sheet.notes.some((note) => note.startsWith("RS")))
  // The evening the ranks could not be counted, and the one on which the next decision should have come.
  const blind = orderSheet(3e7, { ...quiet, items: [named("옥타", { rank: undefined })], waiting: [] }, 1400, evening)
  assert.ok(blind.notes.includes(UNRANKED) && !sheetText(blind).includes("팝니다"), sheetText(blind))
  const overdue = orderSheet(3e7, quiet, 1400, new Date("2027-01-01T22:00:00+09:00"))
  assert.match(overdue.todo.join(), /^12\.31\(목\) 종가로 한 판단이 아직 올라오지 않았습니다\. 사고팔 종목이 있을 수 있습니다\./)
  assert.doesNotMatch(sheetText(overdue), /사고팔 것이 없습니다|다음 판단일/)
})

test("today's answer names both strategies and what each asks for", () => {
  const buys = { market: "US" as const, day: "2026-12-28", lines: ["새로 살 종목: 모더나"], sell: [], buy: ["MRNA"] }
  const text = todayText([{ ...top3, as_of: "2026-12-24", next: "2026-12-31", trades: [buys] }, { ...dual, as_of: "2026-12-28", next: "2026-12-30", trades: [] }], evening)
  assert.ok(text.includes(`[${STRATEGIES.top3.name}]\n미국 오늘 23:30에 시가로 사고팝니다.\n새로 살 종목: 모더나\n매매 뒤 보유: `) && text.includes(`[${STRATEGIES.dual.name}]\n지금은 사고팔 것이 없습니다.\n보유: `), text)
  assert.doesNotMatch(text, /[—·]|NaN|undefined|null|false/)
  assert.match(todayText(strategies, long), /갱신이 끝났습니다[^]*갱신이 끝났습니다/)
})

test("a list that is late says so, and one whose updates have ended gives no share counts", () => {
  const s = { ...dual, as_of: "2026-12-24", next: "2026-12-30", trades: [] }, on = (text: string) => orderCaption(3e7, true, s, new Date(`${text}:00+09:00`))
  assert.ok(on("2026-12-28T22:00").includes("갱신이 늦어지고 있습니다.") && on("2026-12-30T22:00").includes("사고팔 종목이 있을 수 있습니다."))
  assert.ok(!on("2026-12-28T19:00").includes("종가까지"))
  assert.ok(orderCaption(1e8, false, s, now).includes("/dual 3000만처럼") && !on("2026-12-28T19:00").includes("/dual 3000만"), "another amount is offered when none was named")
  for (const s of strategies) {
    assert.match(endedText(s), /갱신이 끝났습니다/)
    assert.doesNotMatch(endedText(s), /\d주/)
    assert.doesNotMatch(stockCard(s.items[0]!.ticker, 3e7, { ...shelf, now: long }), /이면 [\d,]+주/)
  }
})

test("a share is found by code or name, says what either strategy does with it, and an unclear name asks back", () => {
  const first = reports[0]!
  assert.ok(stockCard(first.ticker, null, shelf).includes(`/stocks/${first.ticker}`))
  assert.match(stockCard("삼성", null, shelf), /^종목을 골라[^]*삼성전자 005930/)
  assert.ok(stockCard("없는회사", null, shelf).includes("없습니다"))
  const both = { ...shelf, strategies: [{ ...top3, items: [share], trades: [] }, { ...dual, waiting: [share], trades: [] }] }
  assert.match(stockCard("NVDA", 3e7, both), /상위 3종목 전략이 보유한 종목입니다\. 지금 1위입니다\. 비중 25%, 3,000만원이면 [\d,]+주[^]*듀얼 모멘텀 전략의 매수 대기 종목입니다\. .*순서대로 삽니다\./)
  assert.doesNotMatch(stockCard("NVDA", 3e7, { ...both, now: long }), /매수 대기/)
  // A share that is sold tonight stays on the list of the strongest: it is no share to buy.
  const sells = { ...both, now: evening, strategies: [{ ...top3, items: [named("모더나")], waiting: [{ ...share, rank: 7 }], trades: [{ market: "US" as const, day: "2026-12-28", lines: ["팔 종목: 엔비디아"], sell: ["NVDA"], buy: ["모더나"] }] }] }
  assert.match(stockCard("NVDA", 3e7, sells), /상위 3종목 전략이 미국 오늘 23:30 시가에 팔기로 한 종목입니다\. 지금 7위입니다\.\n/)
})

test("a plan is read in the order people say it, and what is left out is as usual", () => {
  const read = (text: string) => { const p = readPlan(text); return p && [p.start, p.monthly, p.goal, p.years] }
  assert.deepEqual(read("3000만 월 200만 10억 6년"), [3e7, 2e6, 1e9, 6])
  assert.deepEqual(read("1억 5천 매월200만원 목표 20억"), [1.5e8, 2e6, 2e9, USUAL.years])
  assert.deepEqual(read("5년"), [USUAL.start, USUAL.monthly, USUAL.goal, 5])
  assert.deepEqual([read(""), read("부자"), read("99년"), read("0년"), read("1억 1억 1억 1억"), read("3000만 월 2000억 10억")], [Object.values(USUAL), null, null, null, null, null])
  // The words people put around the amounts, two of the three amounts, and a sum of two words beside another amount.
  const cases: [string, (number | undefined)[]][] = [["처음 3000만원, 매월 200만원씩, 목표 10억원, 10년", [3e7, 2e6, 1e9, 10]], ["목표 5억 월 100만 3000만 7년", [3e7, 1e6, 5e8, 7]], ["10억 10", [undefined, undefined, 1e9, 10]], ["월 50만 5억", [undefined, 5e5, 5e8]],
    ["5000만 10억", [5e7, undefined, 1e9]], ["1억 200만", [1.02e8]], ["1억 100만 10억", [1e8, 1e6, 1e9]], ["1억 5천 300만 20억", [1.5e8, 3e6, 2e9]], ["3000만 월 0 10억", [3e7, 0, 1e9]], ["0원 월 200만 5억 안에 8년", [0, 2e6, 5e8, 8]]]
  const usual = Object.values(USUAL)
  for (const [text, of] of cases) assert.deepEqual(read(text), usual.map((v, i) => of[i] ?? v), text)
  const nav = JSON.parse(readFileSync(new URL("../data/nav.json", import.meta.url), "utf8")) as { dates: string[]; lines: { key: string; name: string; values: number[] }[] }
  const lines = nav.lines.slice(0, 4).map(({ key, name, values }) => ({ key, name, index: { top3: "NASDAQ100", dual: "KOSPI" }[key] ?? key, months: monthsOf(nav.dates, values) }))
  const text = oddsText("3000만 월 200만 10억 6년", lines)
  assert.match(text, /^6년 안에 10억원에 닿을 확률\n처음 3,000만원, 매월 200만원\. 넣는 돈은 모두 1억 7,400만원/)
  assert.match(oddsText("20억 월 200만 목표 10억", lines), /처음에 넣는 돈이 이미 목표 금액만큼 됩니다/)
  assert.doesNotMatch(text, /[—·]|NaN|undefined|null|false/)
  assert.match(oddsText("부자", lines), /읽지 못했습니다/)
})
