import { NextResponse } from "next/server"

import { REPOSITORY, workflowUrl } from "@/lib/repository"
import { KEYS } from "@/lib/strategies"
import { answer, type Answer } from "@/lib/telegram/answer"
import { help, messageOf, requestRefresh, roleFor, secretMatches, splitTelegram, TelegramUpdateSchema } from "@/lib/telegram/bot"
import { wordsOf } from "@/lib/telegram/card"
import { keyboard, readMessage } from "@/lib/telegram/orders"

export const maxDuration = 60
const reply = (body: unknown, status = 200) => NextResponse.json(body, { status, headers: { "Cache-Control": "no-store" } })
const MOST = 1000 // letters under a picture

export async function POST(request: Request) {
  const config = {
    secret: process.env.TELEGRAM_WEBHOOK_SECRET ?? "", chatId: process.env.TELEGRAM_CHAT_ID ?? "", userId: process.env.TELEGRAM_ALLOWED_USER_ID ?? "",
    allowedChatIds: (process.env.TELEGRAM_ALLOWED_CHAT_IDS ?? "").split(",").map((id) => id.trim()).filter((id) => /^-?\d+$/.test(id)),
    githubToken: process.env.TELEGRAM_REFRESH_ENABLED === "true" ? process.env.TELEGRAM_ACTIONS_TOKEN : undefined, repository: REPOSITORY,
  }
  if (!config.secret || !config.chatId || !process.env.TELEGRAM_BOT_TOKEN) return reply({ error: "Bot unavailable" }, 503)
  if (!secretMatches(config.secret, request.headers.get("x-telegram-bot-api-secret-token"))) return reply({ error: "Unauthorized" }, 401)
  // Telegram text updates are small. Reject oversized/untrusted payloads before parsing them.
  const body = await request.text()
  if (body.length > 32_000) return reply({ error: "Payload too large" }, 413)
  let raw: unknown
  try { raw = JSON.parse(body) } catch { return reply({ error: "Invalid JSON" }, 400) }
  const parsed = TelegramUpdateSchema.safeParse(raw), message = parsed.data && messageOf(parsed.data)
  if (!parsed.success || !message?.text) return reply({ ok: true })
  const personal = message.chat.type === "private", intent = readMessage(message.text, personal), role = roleFor(message, config)
  if (!intent) return reply({ ok: true })
  const { command, textOnly } = intent
  // An administrator can discover a new group's id before explicitly adding it to the allowlist.
  const discoveringRoom = command === "/chatid" && config.userId !== "" && String(message.from?.id) === config.userId && !message.from?.is_bot && !message.forward_origin
  if (!role && !discoveringRoom) return reply({ ok: true })

  const chat = String(message.chat.id)
  // While the answer is made the chat shows that it is coming, and a pressed button stops waiting. Neither matters enough to fail for.
  const courtesy = Promise.allSettled([
    ...(parsed.data.callback_query ? [call("answerCallbackQuery", { callback_query_id: parsed.data.callback_query.id })] : []),
    ...(textOnly ? [] : [call("sendChatAction", { chat_id: chat, action: "upload_photo" })]),
  ])
  let answers: Answer[]
  try {
    if (discoveringRoom) {
      answers = [{ text: `🔐 공유 방 연결 정보\n\n현재 방 ID\n${chat}\n\n관리자 사용자 ID\n${message.from?.id}\n\n이 방 ID를 TELEGRAM_ALLOWED_CHAT_IDS에 등록한 뒤 webhook setup을 다시 실행하세요.\n참여자는 조회만 할 수 있습니다.` }]
    } else if (command === "/refresh") {
      const age = Date.now() / 1000 - message.date
      answers = [{ text: role !== "admin" ? "관리자만 갱신할 수 있습니다." : age > 600 || age < -60 ? "오래된 갱신 요청입니다. /refresh를 다시 보내 주세요." : await requestRefresh(parsed.data, config) }]
    } else answers = (await answer(intent, new Date())) ?? [{ text: help(role ?? "admin", personal) }]
  } catch (error) {
    console.error(`telegram ${command}:`, error)
    // A dispatch timeout is ambiguous: it may have reached GitHub. Do not automatically dispatch again.
    answers = [{ text: command === "/refresh" ? `⚠️ 처리 여부를 확인하지 못했습니다. 실행 목록을 확인해 주세요.\n${workflowUrl("refresh-daily.yml")}` : "⚠️ 답을 만들지 못했습니다. 잠시 뒤에 다시 보내 주세요." }]
  }
  const pictures = await Promise.all(answers.map((a) => ("card" in a && !textOnly ? pictureOf(a) : null)))
  // The buttons under the input box remember the last amount: only an answer that counts shares changes them, and the first one of a chat, /start, brings them.
  const counts = ["/buy", ...KEYS.map((key) => `/${key}`)].includes(command) && intent.capital != null, buttons = personal && (counts || ["/start", "/help"].includes(command)) ? keyboard(intent.capital) : null
  try {
    await courtesy
    for (const [index, a] of answers.entries()) {
      const markup = a.press?.length ? { inline_keyboard: a.press } : index === answers.length - 1 ? buttons : null, png = pictures[index]
      if (png && "card" in a) {
        // The bytes go up directly: no public image endpoint, secret-bearing URL, or permanent image file.
        const form = new FormData()
        form.set("chat_id", chat)
        form.set("photo", new Blob([new Uint8Array(png)], { type: "image/png" }), "answer.png")
        form.set("caption", a.card.caption.join("\n").slice(0, MOST))
        if (markup) form.set("reply_markup", JSON.stringify(markup))
        try { await call("sendPhoto", form); continue } catch (error) { console.error(`telegram ${command}: ${error}`) } // the text says the same
      }
      const parts = splitTelegram(("card" in a ? wordsOf(a.card) : a.text).replace(/[—·]/g, " "))
      for (const [i, part] of parts.entries()) {
        await call("sendMessage", {
          chat_id: chat, text: parts.length > 1 ? `📄 ${i + 1}/${parts.length}\n\n${part.trim()}` : part, disable_web_page_preview: true,
          ...(markup && i === parts.length - 1 ? { reply_markup: markup } : {}),
        })
      }
    }
    return reply({ ok: true })
  } catch (error) {
    console.error(`telegram ${command}: ${error}`)
    // Telegram can retry delivery; /refresh is deduped above.
    return reply({ error: "Reply unavailable" }, 503)
  }
}

async function pictureOf(a: Extract<Answer, { card: unknown }>): Promise<Uint8Array | null> {
  try {
    const { drawCard } = await import("@/lib/telegram/image")
    return await drawCard(a.card)
  } catch (error) {
    console.error("telegram picture:", error)
    return null
  }
}

/** One call to Telegram. What it throws holds no address: that would hold the bot's token. */
async function call(method: string, body: FormData | Record<string, unknown>): Promise<void> {
  const form = body instanceof FormData
  const response = await fetch(`https://api.telegram.org/bot${process.env.TELEGRAM_BOT_TOKEN}/${method}`, {
    method: "POST", ...(form ? {} : { headers: { "Content-Type": "application/json" } }), signal: AbortSignal.timeout(15_000), body: form ? body : JSON.stringify(body),
  }).catch(() => null)
  const result = (await response?.json().catch(() => null)) as { ok?: unknown; description?: unknown } | null | undefined
  if (!response?.ok || result?.ok !== true) throw new Error(`${method} was not taken (${response ? `HTTP ${response.status}` : "no answer"}${typeof result?.description === "string" ? `, ${result.description}` : ""})`)
}
