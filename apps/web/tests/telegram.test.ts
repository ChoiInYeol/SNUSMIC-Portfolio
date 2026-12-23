import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import test from "node:test"

import { help, renderCommand, dispatchScheduled, requestRefresh, roleFor, secretMatches, splitTelegram, type TelegramUpdate } from "../lib/telegram/bot.ts"
import { LEDGER_COMMANDS, ledgerText, type Book } from "../lib/telegram/ledger.ts"
import { keyboard, ORDER_COMMANDS, orderSheets, readMessage, sheetsText, stockCard } from "../lib/telegram/orders.ts"
import { IdeasSchema, ReportsSchema, StocksSchema, StrategyPageSchema } from "../lib/schemas.ts"
import { amountText, order, parseAmount } from "../lib/sizing.ts"

const page = StrategyPageSchema.parse(JSON.parse(readFileSync(new URL("../data/strategy.json", import.meta.url), "utf8")))
const book: Book = { ...page.portfolio, strategy: page.headline }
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

test("ledger replies come from the published book and never use banned separators", () => {
  for (const p of book.positions) assert.ok(renderCommand("/holdings", book).includes(p.ticker))
  for (const command of LEDGER_COMMANDS) {
    const text = renderCommand(command, book)
    assert.equal(text, ledgerText(command, book))
    assert.doesNotMatch(text, /[—·]/)
  }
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
  assert.ok((await requestRefresh(update("/refresh"), config, idle as typeof fetch)).includes("접수"))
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
  assert.equal(await dispatchScheduled("stop-watch.yml", config, idle as typeof fetch), "dispatched")
  assert.ok(urls.length === 2 && urls.every((url) => url.includes("/workflows/stop-watch.yml/")))
})

const ideas = IdeasSchema.parse(JSON.parse(readFileSync(new URL("../data/ideas.json", import.meta.url), "utf8")))
const reports = ReportsSchema.parse(JSON.parse(readFileSync(new URL("../data/reports.json", import.meta.url), "utf8"))).reports
const stocks = StocksSchema.parse(JSON.parse(readFileSync(new URL("../data/stocks.json", import.meta.url), "utf8"))).stocks
const shelf = { reports, stocks, ideas, book, clubLabel: (key: string) => key }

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
  assert.deepEqual(read("매수 후보 3,000만원"), ["/buy", 3e7, "", false])
  // Buttons and commands from before the menu was cut still answer.
  for (const [old, now] of [["살 종목 3,000만원", "/buy"], ["추천 종목", "/buy"], ["매매 대기", "/holdings"], ["현황", "/holdings"], ["/picks", "/buy"], ["/signals", "/holdings"], ["/status", "/holdings"]] as const) assert.equal(read(old)?.[0], now, old)
  assert.deepEqual(read("/holdings text"), ["/holdings", null, "", true])
  assert.deepEqual(read("SK 하이닉스 1억 5천"), ["/stock", 1.5e8, "SK 하이닉스", false])
  assert.deepEqual(read("/stock 005930"), ["/stock", null, "005930", false])
  assert.equal(read("점심 뭐 먹지", false), null)
  for (const button of keyboard(3e7).keyboard.flat()) assert.notEqual(read(button.text)?.[0], "/stock", button.text)
})

test("share counts fit the money, and the stop loss is what the shares would lose", () => {
  const kr = order({ market: "KR", price: 10_000, stop: 9_200 }, 10, 10_000_000, 1400)
  assert.deepEqual([kr.shares, kr.cost_krw, kr.loss_krw], [99, 992_970, 79_200])
  assert.equal(order({ market: "US", price: 5000, stop: null }, 5, 10_000_000, 1400).shares, 0)
  for (const command of ORDER_COMMANDS) for (const capital of [1e6, 3e7, 1e9]) for (const sheet of orderSheets(command, capital, ideas, book)) {
    assert.ok(sheet.rows.reduce((sum, r) => sum + r.cost_krw, 0) <= capital, `${command} ${sheet.title}`)
    assert.doesNotMatch(sheetsText([sheet]), /[—·]|NaN|undefined/)
  }
})

test("a share is found by code or name, and an unclear name asks back", () => {
  const first = reports[0]!
  assert.ok(stockCard(first.ticker, null, shelf).includes(`/stocks/${first.ticker}`))
  assert.match(stockCard("삼성", null, shelf), /^종목을 골라[^]*삼성전자 005930/)
  assert.ok(stockCard("없는회사", null, shelf).includes("없습니다"))
  const waiting = ideas.lists.flatMap((l) => l.waiting)[0]
  if (waiting) assert.match(stockCard(waiting.ticker, null, shelf), /일선 위면 .*매수합니다/)
  const idea = ideas.lists.flatMap((l) => l.items)[0]!
  assert.match(stockCard(idea.ticker, 3e7, shelf), /3,000만원이면 [\d,]+주/)
})
