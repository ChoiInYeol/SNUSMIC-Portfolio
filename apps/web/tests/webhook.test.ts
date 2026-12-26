import assert from "node:assert/strict"
import { existsSync, readFileSync } from "node:fs"
import { createRequire, registerHooks } from "node:module"
import { mock, test } from "node:test"
import { fileURLToPath, pathToFileURL } from "node:url"
import ts from "typescript"

/** The webhook as Telegram calls it, down to the pictures it draws, with stand-ins for Telegram, for the source of prices and for what only Next has. */
const WEB = new URL("../", import.meta.url), OG = pathToFileURL(createRequire(import.meta.url).resolve("next/og")).href
const STUBS: Record<string, string> = {
  "server-only": "export {}",
  "next/server": "export const NextResponse = { json: (body, init) => Response.json(body, init) }",
}
registerHooks({
  resolve(name, context, next) {
    if (STUBS[name]) return { url: `stub:${name}`, format: "module", shortCircuit: true }
    if (name === "next/og") return { url: OG, format: "commonjs", shortCircuit: true }
    if (!name.startsWith("@/")) return next(name, context)
    const url = ["", ".ts", ".tsx"].map((end) => new URL(name.slice(2) + end, WEB)).find((file) => existsSync(file))!
    return { url: url.href, format: url.href.endsWith(".ts") ? "module-typescript" : "module", shortCircuit: true }
  },
  load(url, context, next) {
    if (url.startsWith("stub:")) return { format: "module", source: STUBS[url.slice(5)]!, shortCircuit: true }
    if (!url.startsWith(WEB.href) || !/\.(json|tsx)$/.test(url)) return next(url, context)
    const text = readFileSync(fileURLToPath(url), "utf8")
    return { format: "module", shortCircuit: true, source: url.endsWith(".json") ? `export default ${text}` : ts.transpileModule(text, { compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ESNext } }).outputText }
  },
})
Object.assign(process.env, { TELEGRAM_WEBHOOK_SECRET: "s", TELEGRAM_CHAT_ID: "1", TELEGRAM_ALLOWED_USER_ID: "1", TELEGRAM_BOT_TOKEN: "x", TELEGRAM_ALLOWED_CHAT_IDS: "-5" })
const { POST } = await import("../app/api/telegram/webhook/route.ts")

// The evening of the data itself, whenever the test runs: a week later there would be no counts any more.
const { as_of, strategies } = JSON.parse(readFileSync(new URL("data/ideas.json", WEB), "utf8")) as { as_of: string; strategies: Record<string, { items: { ticker: string }[] }> }
const now = Date.parse(`${as_of}T19:10:00+09:00`), DAY = 86_400
mock.timers.enable({ apis: ["Date"], now })
const errors = mock.method(console, "error", () => {}) // a refusal that a test asks for is no news
const load = globalThis.fetch // the drawing engine reads a part of itself this way

/** Prices as Yahoo sends them, rising by one a day up to the evening of the data. It knows no shares of the KOSPI by the code 999999. */
function yahoo(url: URL): Response {
  const at = Math.floor(now / 1000) - 4 * 3600, series = (symbol: string, days: number) => {
    const timestamp = Array.from({ length: days }, (_, i) => at - (days - 1 - i) * DAY), close = timestamp.map((_, i) => 1000 - days + i)
    return { meta: { symbol, longName: `${symbol} Inc.`, currency: "USD", gmtoffset: 0, regularMarketPrice: 999, regularMarketTime: at, previousClose: 900 }, timestamp, indicators: { quote: [{ open: close, high: close, low: close, close, volume: close }] } }
  }
  if (url.pathname.endsWith("/spark")) return Response.json({ spark: { result: url.searchParams.get("symbols")!.split(",").map((symbol) => ({ symbol, response: [series(symbol, 1)] })) } })
  const symbol = decodeURIComponent(url.pathname.split("/").at(-1)!)
  return symbol.startsWith("999999") ? Response.json({}, { status: 404 }) : Response.json({ chart: { result: [series(symbol, url.searchParams.has("range") ? 5 : 600)] } })
}

type Button = { text: string; callback_data?: string; url?: string }
type Sent = { method: string; text: string; keys: string[] | null; buttons: Button[]; size: number[] | null }
type Asked = { room?: boolean; /** What Telegram does not take. */ refused?: string[]; /** Whether the source of prices answers. */ priced?: boolean; /** The words are behind a button that was pressed. */ pressed?: boolean }
/** What the bot sends back, and the small courtesies apart. */
async function ask(text: string, { room = false, refused = [], priced = true, pressed = false }: Asked = {}): Promise<{ status: number; sent: Sent[]; also: string[] }> {
  const sent: Sent[] = [], also: string[] = []
  mock.timers.tick(30_000) // a price is held for some seconds: the next question asks for it again
  globalThis.fetch = (async (address: string, init: { body: string | FormData }) => {
    const url = new URL(address)
    if (url.protocol === "data:") return load(address)
    if (url.host !== "api.telegram.org") return priced ? yahoo(url) : Response.json({}, { status: 500 })
    const method = url.pathname.split("/").at(-1)!, body = typeof init.body === "string" ? JSON.parse(init.body) : Object.fromEntries(init.body), markup = typeof body.reply_markup === "string" ? JSON.parse(body.reply_markup) : body.reply_markup
    if (refused.includes(method)) return Response.json({ ok: false, description: "no" }, { status: 400 })
    if (!method.startsWith("send") || method === "sendChatAction") { also.push(method); return Response.json({ ok: true }) }
    const png = body.photo && new DataView(await (body.photo as Blob).arrayBuffer())
    sent.push({ method, text: body.caption ?? body.text, keys: markup?.keyboard?.flat().map((b: Button) => b.text) ?? null, buttons: markup?.inline_keyboard?.flat() ?? [], size: png ? [png.getUint32(16), png.getUint32(20)] : null })
    return Response.json({ ok: true })
  }) as unknown as typeof fetch
  const chat = room ? { id: -5, type: "supergroup" } : { id: 1, type: "private" }, from = { id: room ? 77 : 1, is_bot: false }, message = { message_id: 1, date: Math.floor(now / 1000), chat }
  const update = pressed ? { update_id: 1, callback_query: { id: "q", from, data: text, message } } : { update_id: 1, message: { ...message, text, from } }
  const response = await POST(new Request("http://bot", { method: "POST", headers: { "x-telegram-bot-api-secret-token": "s" }, body: JSON.stringify(update) }))
  return { status: response.status, sent, also }
}
const names = (buttons: Button[]) => buttons.map((b) => b.text)
const kinds = (sent: Sent[]) => sent.map((m) => m.method)

test("every answer is a picture that fits a phone, drawn from the data of the day", async () => {
  for (const [text, count] of [["/today", 1], ["/portfolio", null], ["/buy 3000만", 2], ["/odds", 1], ["/stock 삼성전자 5년", 1], ["/stock NVDA", 1], ["/stock 코스피", 1], ["/stock ZZZZ", 1]] as const) {
    const { status, sent, also } = await ask(text)
    assert.ok(status === 200 && sent.length >= (count ?? 2) && sent.length <= (count ?? 4) && also.includes("sendChatAction"), `${text}: ${sent.length}`)
    for (const { method, size, text: caption } of sent) assert.ok(method === "sendPhoto" && size![0] === 1080 && size![1]! > 300 && size![1]! < 2700 && caption.length > 10 && !/undefined|NaN|null/.test(caption), `${text}: ${method} ${size} ${caption}`)
  }
  assert.equal(errors.mock.callCount(), 0, JSON.stringify(errors.mock.calls.map((c) => String(c.arguments))))
})

test("the menu that is registered with Telegram, the help and what the bot answers are the same commands", async () => {
  const menu = [...readFileSync(new URL("../../verdict/telegram/webhook.py", WEB), "utf8").matchAll(/\{"command": "(\w+)", "description": "([^"]+)"\}/g)].filter(([, command]) => command !== "help"), help = (await ask("/help")).sent[0]!.text
  assert.deepEqual(menu.map(([, command]) => command), [...help.matchAll(/^\/(\w+)/gm)].map(([, command]) => command))
  for (const [, command, description] of menu) {
    const example = /예: ([^)]+)/.exec(description!)?.[1] ?? `/${command}`
    if (command !== "refresh") assert.ok((await ask(`${example} 텍스트`)).sent.every(({ text }) => text !== help && !/읽지 못했습니다|찾지 못했습니다/.test(text)), example)
  }
})

test("an amount brings one picture for each strategy, and the buttons under the input box remember it", async () => {
  const { sent } = await ask("3000만")
  assert.deepEqual([kinds(sent), sent[0]!.keys, sent[1]!.keys], [["sendPhoto", "sendPhoto"], null, ["오늘 할 일", "현재 포트폴리오", "상위 3종목 3,000만원", "듀얼 모멘텀 3,000만원", "종목 분석", "목표 금액 확률"]])
  assert.ok(sent[0]!.text.startsWith("미국 상승률 상위 3종목, 투자금 3,000만원") && sent[1]!.text.startsWith("듀얼 모멘텀, 투자금 3,000만원"))
})

test("a command without an amount says how to name one, and leaves those buttons alone", async () => {
  const { sent } = await ask("/top3")
  assert.deepEqual([sent.length, sent[0]!.keys], [1, null])
  assert.match(sent[0]!.text, /투자금 1억원\n[^]*\/top3 3000만처럼/)
  assert.equal((await ask("/today")).sent[0]!.keys, null)
  assert.deepEqual((await ask("/start")).sent[0]!.keys, ["오늘 할 일", "현재 포트폴리오", "상위 3종목", "듀얼 모멘텀", "종목 분석", "목표 금액 확률"])
})

test("the portfolio shows what each strategy holds at the latest price, with a button for each share", async () => {
  const { sent } = await ask("현재 포트폴리오"), first = sent[0]!
  assert.match(first.text, /^미국 상승률 상위 3종목 현재 포트폴리오\n하루 수익률 \+\d/)
  assert.deepEqual(first.buttons.slice(0, 3).map((b) => b.callback_data).sort(), strategies.top3!.items.map((i) => `/stock ${i.ticker}`).slice(0, 3).sort())
  assert.equal(first.buttons.at(-1)!.url, "https://verdict-archive.vercel.app/strategy/top3")
  const words = (await ask("/portfolio 텍스트")).sent.map((m) => m.text).join("\n")
  assert.match(words, /최근 1년 수익률: 상위 3종목[^]*비중 [\d.]+%, [^\n]*현재가 \$999\.00 \(하루 \+11\.0%\), 현재 수익률 [+–\d-]/)
  // Without prices it stands on the published closes, and says so.
  const silent = await ask("/portfolio 텍스트", { priced: false })
  assert.ok(silent.status === 200 && silent.sent[0]!.text.includes("지금 시세를 받지 못해"), silent.sent[0]!.text)
})

test("a share is analysed, and its buttons bring other periods", async () => {
  const { sent } = await ask("삼성전자 3000만"), [one] = sent
  assert.match(one!.text, /^삼성전자 999원, \+99 \(\+11\.00%\)\n주가가 50일선과 200일선보다 높아/)
  assert.deepEqual([names(one!.buttons), one!.buttons[1]!.callback_data], [["6개월 차트", "5년 차트", "사이트에서 보기"], "/stock 005930 5년 3,000만원"])
  const pressed = await ask(one!.buttons[1]!.callback_data!, { pressed: true })
  assert.deepEqual([kinds(pressed.sent), pressed.also.sort(), names(pressed.sent[0]!.buttons)], [["sendPhoto"], ["answerCallbackQuery", "sendChatAction"], ["6개월 차트", "1년 차트", "사이트에서 보기"]])
  assert.match((await ask("/stock 005930 텍스트", { priced: false })).sent[0]!.text, /지금은 시세를 받지 못해 차트를 그리지 못했습니다\.[^]*RS/)
})

test("what is asked for unclearly comes back as buttons, and what nobody knows is said to be so", async () => {
  const which = (await ask("종목 분석")).sent[0]!, several = (await ask("삼성")).sent[0]!
  assert.ok(which.text.startsWith("어느 종목을 볼까요?") && ["코스피", "S&P 500", "나스닥 100"].every((name) => names(which.buttons).includes(name)))
  assert.ok(several.text.startsWith("어느 종목을 볼까요?") && names(several.buttons).includes("삼성전자"))
  for (const { text, callback_data } of [...which.buttons, ...several.buttons]) {
    const [found] = (await ask(`${callback_data} 텍스트`, { pressed: true })).sent
    assert.ok(Buffer.byteLength(callback_data!) <= 64 && found!.text.startsWith(text), `${callback_data}: ${found!.text.slice(0, 80)}`)
  }
  assert.match((await ask("/stock ZZZZ")).sent[0]!.text, /^ZZZZ Inc\. \$999\.00[^]*시세만 보여 드립니다\.$/)
  for (const text of ["/stock 999999", "없는회사이름"]) assert.match((await ask(text)).sent[0]!.text, /맞는 종목을 찾지 못했습니다/, text)
  assert.match((await ask("/stock ZZZZ", { priced: false })).sent[0]!.text, /시세를 받지 못했습니다/)
  assert.deepEqual((await ask("/refresh", { pressed: true })).sent, [], "a button can start nothing")
})

test("a picture that is not taken comes as text, and only a text that is not taken asks Telegram to try again", async () => {
  const { status, sent } = await ask("/dual 3000만", { refused: ["sendPhoto", "sendChatAction"] })
  assert.ok(status === 200 && sent.every((m) => m.method === "sendMessage") && sent[0]!.text.includes("매수 금액"), JSON.stringify(sent))
  assert.equal((await ask("/dual 3000만", { refused: ["sendPhoto", "sendMessage"] })).status, 503)
  assert.deepEqual(kinds((await ask("/dual 3000만 text")).sent), ["sendMessage"])
  assert.ok(errors.mock.calls.length && !errors.mock.calls.some((c) => /botx|api\.telegram/.test(String(c.arguments))), "the log never holds the bot's address")
})

test("an amount that cannot be read is asked for again, not replaced by another", async () => {
  for (const text of ["/top3 5만", "/dual 2000억", "/buy 많이"]) {
    const { sent } = await ask(text)
    assert.deepEqual([sent.length, sent[0]!.method, sent[0]!.keys], [1, "sendMessage", null], text)
    assert.match(sent[0]!.text, /^금액을 읽지 못했습니다\. 10만원에서 1,000억원 사이로 적어 주세요\. 예: \/(top3|dual|buy) 3000만$/)
  }
})

test("a room gets answers to commands only, without the buttons of the input box, and cannot start an update", async () => {
  assert.deepEqual((await ask("3000만", { room: true })).sent, [])
  const { sent } = await ask("/buy 3000만", { room: true })
  assert.deepEqual([sent.length, sent[1]!.keys], [2, null])
  assert.equal((await ask("/stock NVDA 6개월", { room: true, pressed: true })).sent[0]!.method, "sendPhoto")
  assert.match((await ask("/refresh", { room: true })).sent[0]!.text, /관리자만/)
  assert.doesNotMatch((await ask("/help", { room: true })).sent[0]!.text, /명령 없이|refresh/)
})
