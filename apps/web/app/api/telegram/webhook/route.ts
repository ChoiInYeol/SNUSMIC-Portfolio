import { NextResponse } from "next/server";
import { clubLabel, ideasData, oddsLines, reportsData, stocksData, strategiesData } from "@/lib/data";
import { REPOSITORY, workflowUrl } from "@/lib/repository";
import { DEFAULT_CAPITAL } from "@/lib/sizing";
import { help, roleFor, requestRefresh, secretMatches, splitTelegram, TelegramUpdateSchema } from "@/lib/telegram/bot";
import { oddsText } from "@/lib/telegram/odds";
import { endedText, keyboard, orderCaption, orderSheet, readMessage, sheetText, stockCard, todayText, unreadText } from "@/lib/telegram/orders";
import { phaseOf } from "@/lib/todo";

export const maxDuration = 60;
const headers = { "Cache-Control": "no-store" };

export async function POST(request: Request) {
  const config = { secret: process.env.TELEGRAM_WEBHOOK_SECRET ?? "", chatId: process.env.TELEGRAM_CHAT_ID ?? "",
    userId: process.env.TELEGRAM_ALLOWED_USER_ID ?? "",
    allowedChatIds: (process.env.TELEGRAM_ALLOWED_CHAT_IDS ?? "").split(",").map((id) => id.trim()).filter((id) => /^-?\d+$/.test(id)),
    githubToken: process.env.TELEGRAM_REFRESH_ENABLED === "true" ? process.env.TELEGRAM_ACTIONS_TOKEN : undefined,
    repository: REPOSITORY };
  if (!config.secret || !config.chatId || !process.env.TELEGRAM_BOT_TOKEN) return NextResponse.json({ error: "Bot unavailable" }, { status: 503, headers });
  if (!secretMatches(config.secret, request.headers.get("x-telegram-bot-api-secret-token"))) return NextResponse.json({ error: "Unauthorized" }, { status: 401, headers });
  // Telegram text updates are small. Reject oversized/untrusted payloads before parsing them.
  const body = await request.text();
  if (body.length > 32_000) return NextResponse.json({ error: "Payload too large" }, { status: 413, headers });
  let raw: unknown;
  try { raw = JSON.parse(body); } catch { return NextResponse.json({ error: "Invalid JSON" }, { status: 400, headers }); }
  const parsed = TelegramUpdateSchema.safeParse(raw);
  if (!parsed.success) return NextResponse.json({ ok: true }, { headers });
  const update = parsed.data;
  if (!update.message?.text) return NextResponse.json({ ok: true }, { headers });
  const personal = update.message.chat.type === "private";
  const intent = readMessage(update.message.text, personal);
  if (!intent) return NextResponse.json({ ok: true }, { headers });
  const { command, textOnly } = intent, now = new Date();
  // Shares are counted for the strategy that is named, or for every one.
  const counted = strategiesData.filter((s) => command === "/buy" || command === `/${s.key}`);
  // The buttons remember the last amount: only an answer with an amount changes them, and the first one of a chat, /start, brings them.
  const buttons = personal && (intent.capital != null || ["/start", "/help"].includes(command)) ? keyboard(intent.capital) : null;
  const role = roleFor(update, config);
  // An administrator can discover a new group's id before explicitly adding it to the allowlist.
  const discoveringRoom = command === "/chatid" && config.userId !== "" &&
    String(update.message.from?.id) === config.userId && !update.message.from?.is_bot && !update.message.forward_origin;
  if (!role && !discoveringRoom) return NextResponse.json({ ok: true }, { headers });
  let text = "";
  let sheets: { text: string; caption: string; png?: Uint8Array }[] = []; // one message for each strategy, a picture if it can be drawn
  try {
    if (discoveringRoom) {
      text = `🔐 공유 방 연결 정보\n\n현재 방 ID\n${update.message.chat.id}\n\n관리자 사용자 ID\n${update.message.from?.id}\n\n이 방 ID를 TELEGRAM_ALLOWED_CHAT_IDS에 등록한 뒤 webhook setup을 다시 실행하세요.\n참여자는 조회만 할 수 있습니다.`;
    } else if (command === "/refresh" && role !== "admin") {
      text = "관리자만 갱신할 수 있습니다.";
    } else if (command === "/refresh") {
      const age = Date.now() / 1000 - update.message.date;
      text = age > 600 || age < -60 ? "오래된 갱신 요청입니다. /refresh를 다시 보내 주세요." : await requestRefresh(update, config);
    } else if (command === "/today") {
      text = todayText(strategiesData, now);
    } else if (counted.length && intent.query) {
      text = unreadText(command);
    } else if (counted.length) {
      const capital = intent.capital ?? DEFAULT_CAPITAL;
      sheets = await Promise.all(counted.map(async (s) => {
        if (phaseOf(s, now) === "ended") return { text: endedText(s), caption: "" };
        const sheet = orderSheet(capital, s, ideasData.usdkrw, now), caption = orderCaption(capital, intent.capital != null, s, now), told = { text: `${caption}\n\n${sheetText(sheet)}`, caption };
        if (textOnly) return told;
        try {
          const { renderSheet } = await import("@/lib/telegram/image");
          return { ...told, png: await renderSheet(sheet) };
        } catch { return told; }
      }));
    } else if (command === "/odds") {
      text = oddsText(intent.query, oddsLines.lines);
    } else if (command === "/stock") {
      text = stockCard(intent.query, intent.capital, { reports: reportsData.reports, stocks: stocksData.stocks, strategies: strategiesData, usdkrw: ideasData.usdkrw, now, clubLabel });
    } else text = help(role ?? "admin", personal);
  } catch {
    // A dispatch timeout is ambiguous: it may have reached GitHub. Do not automatically dispatch again.
    text = `⚠️ 처리 여부를 확인하지 못했습니다. 실행 목록을 확인해 주세요.\n${workflowUrl("refresh-daily.yml")}`;
  }
  try {
    const send = async (method: string, body: FormData | string) => {
      const response = await fetch(`https://api.telegram.org/bot${process.env.TELEGRAM_BOT_TOKEN}/${method}`, {
        method: "POST", headers: typeof body === "string" ? { "Content-Type": "application/json" } : undefined,
        signal: AbortSignal.timeout(15000), body,
      });
      if (!response.ok) throw new Error("Telegram delivery failed");
      const result: unknown = await response.json();
      if (typeof result !== "object" || result === null || !("ok" in result) || result.ok !== true) throw new Error("Telegram delivery failed");
    };
    const chat = String(update.message.chat.id), messages = sheets.length ? sheets : [{ text, caption: "" }];
    for (const [index, { text, caption, png }] of messages.entries()) {
      const markup = index === messages.length - 1 ? buttons : null;
      if (png) {
        // The bytes go up directly: no public image endpoint, secret-bearing URL, or permanent image file.
        const form = new FormData();
        form.set("chat_id", chat);
        form.set("photo", new Blob([new Uint8Array(png)], { type: "image/png" }), "strategy.png");
        form.set("caption", caption);
        if (markup) form.set("reply_markup", JSON.stringify(markup));
        try { await send("sendPhoto", form); continue; } catch { /* the text says the same */ }
      }
      const parts = splitTelegram(text.replace(/[—·]/g, " "));
      for (const [i, part] of parts.entries()) {
        await send("sendMessage", JSON.stringify({ chat_id: chat, text: parts.length > 1 ? `📄 ${i + 1}/${parts.length}\n\n${part.trim()}` : part,
          ...(markup && i === parts.length - 1 ? { reply_markup: markup } : {}), disable_web_page_preview: true }));
      }
    }
    return NextResponse.json({ ok: true }, { headers });
  } catch {
    // Avoid exposing token-bearing fetch errors. Telegram can retry delivery; /refresh is deduped above.
    return NextResponse.json({ error: "Reply unavailable" }, { status: 503, headers });
  }
}
