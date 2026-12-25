import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import test from "node:test"

import { help, dispatchScheduled, requestRefresh, roleFor, secretMatches, splitTelegram, type TelegramUpdate } from "../lib/telegram/bot.ts"
import { endedText, keyboard, orderCaption, orderSheet, readMessage, sheetText, stockCard } from "../lib/telegram/orders.ts"
import { IdeasSchema, ReportsSchema, StocksSchema } from "../lib/schemas.ts"
import { amountText, order, parseAmount } from "../lib/sizing.ts"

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
  assert.ok(!help("member").includes("/refresh") && help("admin").includes("/refresh"))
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
const reports = ReportsSchema.parse(JSON.parse(readFileSync(new URL("../data/reports.json", import.meta.url), "utf8"))).reports
const stocks = StocksSchema.parse(JSON.parse(readFileSync(new URL("../data/stocks.json", import.meta.url), "utf8"))).stocks
const shelf = { reports, stocks, ideas, age: "fresh" as const, clubLabel: (key: string) => key }

test("amounts are read the way people write them, and read back", () => {
  const cases: [string, number | null][] = [["3000만", 3e7], ["3천만원", 3e7], ["1억 5천", 1.5e8], ["1.5억", 1.5e8], ["30,000,000원", 3e7], ["3000", 3e7],
    ["1억2천3백만", 1.23e8], ["500만", 5e6], ["삼성전자", null], ["0", null], ["", null], ["-5만", null], ["9999999억", null]]
  for (const [text, won] of cases) assert.equal(parseAmount(text), won, text)
  for (const won of [1e7, 3e7, 1e8, 1.5e8, 123_450_000]) assert.equal(parseAmount(amountText(won)), won)
})

test("a message is a command, a button, an amount or a share", () => {
  const read = (text: string, plain = true) => { const i = readMessage(text, plain); return i && [i.command, i.capital, i.query, i.textOnly] }
  assert.deepEqual(read("/buy@bot 3천만원"), ["/buy", 3e7, "", false])
  assert.deepEqual(read("3000만"), ["/buy", 3e7, "", false])
  assert.deepEqual(read("보유 종목과 수량 3,000만원"), ["/buy", 3e7, "", false])
  // Buttons and commands of earlier versions still answer.
  for (const old of ["보유와 수량 3,000만원", "매수 후보 3,000만원", "모델 비중 3,000만원", "모델 보유", "살 종목 3,000만원", "매매 대기", "/follow 3000만", "/holdings", "/trades", "/picks", "/signals", "/status"]) assert.equal(read(old)?.[0], "/buy", old)
  assert.deepEqual(read("/buy text"), ["/buy", null, "", true])
  assert.deepEqual(read("SK 하이닉스 1억 5천"), ["/stock", 1.5e8, "SK 하이닉스", false])
  assert.deepEqual(read("/stock 005930"), ["/stock", null, "005930", false])
  assert.equal(read("점심 뭐 먹지", false), null)
  for (const button of keyboard(3e7).keyboard.flat()) assert.notEqual(read(button.text)?.[0], "/stock", button.text)
})

test("share counts fit the money, and every line of the sheet can be read", () => {
  const kr = order({ market: "KR", price: 10_000 }, 10, 10_000_000, 1400)
  assert.deepEqual([kr.shares, kr.cost_krw], [99, 992_970])
  assert.equal(order({ market: "US", price: 5000 }, 5, 10_000_000, 1400).shares, 0)
  for (const capital of [1e6, 3e7, 1e9]) {
    const sheet = orderSheet(capital, ideas)
    assert.equal(sheet.rows.length, ideas.items.length)
    assert.ok(sheet.rows.reduce((sum, r) => sum + r.cost_krw, 0) <= capital)
    assert.doesNotMatch(sheetText(sheet), /[—·]|NaN|undefined|null/)
  }
})

test("the sheet tells what to trade, what each index means and which shares come next in each country", () => {
  const [kr, us] = ideas.trend.markets, share = { ...ideas.items[0]!, market: "US" as const, ticker: "NVDA", name: "엔비디아", reason: "S&P 500, 나스닥 100", rs: 99 }
  const next = (market: "KR" | "US", name: string) => ({ ...share, market, ticker: name, name })
  const sheet = orderSheet(3e7, {
    ...ideas, items: [{ ...share, weight_pct: 25 }], decision: ["자금의 4분의 1을 새로 판단했습니다.", "새로 살 종목: 엔비디아"], waiting: [next("US", "모더나"), next("KR", "삼성전자")],
    trend: { ...ideas.trend, next: "2026-12-30", markets: [{ ...kr!, up: false, gap: -12.9 }, { ...us!, up: true, gap: 2.4 }] },
  })
  assert.deepEqual(sheet.how, [
    "보유: 미국 종목 25%", "새로 살 종목: 엔비디아", "코스피가 100일선보다 12.9% 낮아 국내 종목은 사지 않습니다.", "S&P 500이 100일선보다 2.4% 높아 미국 종목을 보유합니다.", "다음 판단일: 12.30(수)",
  ])
  assert.deepEqual(sheet.notes.slice(1, 3), ["코스피가 100일선보다 높아지면 살 국내 종목: 삼성전자", "다음에 살 미국 종목: 모더나"])
  assert.equal(sheet.rows[0]!.note, "비중 25%, RS 99, S&P 500, 나스닥 100")
})

test("a list that is late says so, and one whose updates have ended gives no share counts", () => {
  assert.ok(orderCaption(3e7, true, "late", "2026-12-24").includes("2026.12.24 종가까지의 내용입니다."))
  assert.ok(!orderCaption(3e7, true, "fresh", "2026-12-24").includes("종가까지"))
  assert.match(endedText(ideas), /갱신이 끝났습니다/)
  assert.doesNotMatch(endedText(ideas), /\d주/)
  assert.doesNotMatch(stockCard(ideas.items[0]!.ticker, 3e7, { ...shelf, age: "ended" }), /이면 [\d,]+주/)
})

test("a share is found by code or name, and an unclear name asks back", () => {
  const first = reports[0]!
  assert.ok(stockCard(first.ticker, null, shelf).includes(`/stocks/${first.ticker}`))
  assert.match(stockCard("삼성", null, shelf), /^종목을 골라[^]*삼성전자 005930/)
  assert.ok(stockCard("없는회사", null, shelf).includes("없습니다"))
  const [waiting] = ideas.waiting
  if (waiting) {
    assert.match(stockCard(waiting.ticker, null, shelf), /다음에 살 종목입니다\. .*순서대로 삽니다\./)
    assert.doesNotMatch(stockCard(waiting.ticker, null, { ...shelf, age: "ended" }), /다음에 살/)
  }
  assert.match(stockCard(ideas.items[0]!.ticker, 3e7, shelf), /3,000만원이면 [\d,]+주/)
})
