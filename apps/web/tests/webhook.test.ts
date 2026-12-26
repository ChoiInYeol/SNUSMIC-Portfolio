import assert from "node:assert/strict"
import { existsSync, readFileSync } from "node:fs"
import { registerHooks } from "node:module"
import { mock, test } from "node:test"
import { fileURLToPath } from "node:url"

/** The webhook as Telegram calls it, with a stand-in for Telegram itself, for the picture and for what only Next has. */
const WEB = new URL("../", import.meta.url)
const STUBS: Record<string, string> = {
  "server-only": "export {}",
  "next/server": "export const NextResponse = { json: (body, init) => Response.json(body, init) }",
  "@/lib/telegram/image": "export const renderSheet = async () => new Uint8Array([1, 2, 3])",
}
registerHooks({
  resolve(name, context, next) {
    if (STUBS[name]) return { url: `stub:${name}`, format: "module", shortCircuit: true }
    if (!name.startsWith("@/")) return next(name, context)
    const url = ["", ".ts"].map((end) => new URL(name.slice(2) + end, WEB)).find((file) => existsSync(file))!
    return { url: url.href, format: url.href.endsWith(".ts") ? "module-typescript" : "module", shortCircuit: true }
  },
  load(url, context, next) {
    if (url.startsWith("stub:")) return { format: "module", source: STUBS[url.slice(5)]!, shortCircuit: true }
    return url.startsWith(WEB.href) && url.endsWith(".json") ? { format: "module", source: `export default ${readFileSync(fileURLToPath(url), "utf8")}`, shortCircuit: true } : next(url, context)
  },
})
Object.assign(process.env, { TELEGRAM_WEBHOOK_SECRET: "s", TELEGRAM_CHAT_ID: "1", TELEGRAM_ALLOWED_USER_ID: "1", TELEGRAM_BOT_TOKEN: "x", TELEGRAM_ALLOWED_CHAT_IDS: "-5" })
const { POST } = await import("../app/api/telegram/webhook/route.ts")

type Sent = { method: string; text: string; buttons: string[] | null }
/** What the bot sends back; `refused`: the kinds of message that Telegram does not take. */
async function ask(text: string, { room = false, refused = [] as string[] } = {}): Promise<{ status: number; sent: Sent[] }> {
  const sent: Sent[] = []
  globalThis.fetch = (async (url: string, init: { body: string | FormData }) => {
    const method = url.split("/").at(-1)!, body = typeof init.body === "string" ? JSON.parse(init.body) : Object.fromEntries(init.body), markup = typeof body.reply_markup === "string" ? JSON.parse(body.reply_markup) : body.reply_markup
    if (refused.includes(method)) return Response.json({}, { status: 500 })
    sent.push({ method, text: body.caption ?? body.text, buttons: markup?.keyboard.flat().map((b: { text: string }) => b.text) ?? null })
    return Response.json({ ok: true })
  }) as unknown as typeof fetch
  const message = { message_id: 1, date: Math.floor(Date.now() / 1000), text, chat: room ? { id: -5, type: "supergroup" } : { id: 1, type: "private" }, from: { id: room ? 77 : 1, is_bot: false } }
  const response = await POST(new Request("http://bot", { method: "POST", headers: { "x-telegram-bot-api-secret-token": "s" }, body: JSON.stringify({ update_id: 1, message }) }))
  return { status: response.status, sent }
}

// The evening of the data itself, whenever the test runs: a week later there would be no counts any more.
const { as_of } = JSON.parse(readFileSync(new URL("data/ideas.json", WEB), "utf8")) as { as_of: string }
mock.timers.enable({ apis: ["Date"], now: Date.parse(`${as_of}T19:10:00+09:00`) })

test("an amount brings one picture for each strategy, and the buttons remember it", async () => {
  const { status, sent } = await ask("3000만")
  assert.deepEqual([status, sent.map((m) => m.method), sent[0]!.buttons, sent[1]!.buttons], [200, ["sendPhoto", "sendPhoto"], null, ["오늘 할 일", "상위 3종목 3,000만원", "듀얼 모멘텀 3,000만원"]])
  assert.ok(sent[0]!.text.startsWith("미국 상승률 상위 3종목, 투자금 3,000만원") && sent[1]!.text.startsWith("듀얼 모멘텀, 투자금 3,000만원"))
})

test("a command without an amount says how to name one, and leaves the buttons alone", async () => {
  const { sent } = await ask("/top3")
  assert.deepEqual([sent.length, sent[0]!.buttons], [1, null])
  assert.match(sent[0]!.text, /투자금 1억원 기준입니다\.[^]*\/top3 3000만처럼/)
  assert.equal((await ask("/today")).sent[0]!.buttons, null)
  assert.deepEqual((await ask("/start")).sent[0]!.buttons, ["오늘 할 일", "상위 3종목", "듀얼 모멘텀"])
})

test("a picture that is not taken comes as text, and only a text that is not taken asks Telegram to try again", async () => {
  const { status, sent } = await ask("/dual 3000만", { refused: ["sendPhoto"] })
  assert.ok(status === 200 && sent.every((m) => m.method === "sendMessage") && sent[0]!.text.includes("매수 금액"), JSON.stringify(sent))
  assert.equal((await ask("/dual 3000만", { refused: ["sendPhoto", "sendMessage"] })).status, 503)
  assert.deepEqual((await ask("/dual 3000만 text")).sent.map((m) => m.method), ["sendMessage"])
})

test("an amount that cannot be read is asked for again, not replaced by another", async () => {
  for (const text of ["/top3 5만", "/dual 2000억", "/buy 많이"]) {
    const { sent } = await ask(text)
    assert.deepEqual([sent.length, sent[0]!.method, sent[0]!.buttons], [1, "sendMessage", null], text)
    assert.match(sent[0]!.text, /^금액을 읽지 못했습니다\. 10만원에서 1,000억원 사이로 적어 주세요\. 예: \/(top3|dual|buy) 3000만$/)
  }
})

test("a room gets answers to commands only, without buttons, and cannot start an update", async () => {
  assert.deepEqual((await ask("3000만", { room: true })).sent, [])
  const { sent } = await ask("/buy 3000만", { room: true })
  assert.deepEqual([sent.length, sent[1]!.buttons], [2, null])
  assert.match((await ask("/refresh", { room: true })).sent[0]!.text, /관리자만/)
  assert.doesNotMatch((await ask("/help", { room: true })).sent[0]!.text, /명령 없이|refresh/)
})
