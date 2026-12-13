import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import test from "node:test"

import { help, renderCommand, requestRefresh, requestScheduledRefresh, roleFor, secretMatches, splitTelegram, type TelegramUpdate } from "../lib/telegram/bot.ts"
import { LEDGER_COMMANDS, ledgerText, type Book } from "../lib/telegram/ledger.ts"
import { StrategyPageSchema } from "../lib/schemas.ts"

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
  assert.equal(await requestScheduledRefresh(config, busy as typeof fetch), "active")
  assert.equal(await requestScheduledRefresh({ repository: "owner/repo" }), "unconfigured")
})
