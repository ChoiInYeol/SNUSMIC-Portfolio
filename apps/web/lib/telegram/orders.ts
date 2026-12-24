import type { Ideas, Report, Stock } from "@/lib/schemas"

import { date, num, pct, price } from "../format.ts"
import { SITE } from "../links.ts"
import { monthDay, weekday, type Age } from "../moments.ts"
import { amountText, DEFAULT_CAPITAL, holdsText, isQuiet, noteOf, order, parseAmount, STRATEGY, thin, waitingText } from "../sizing.ts"

export type Intent = { command: string; capital: number | null; query: string; textOnly: boolean }

// The words on the button. Telegram sends a pressed button back as plain text, and phones may still show the older ones.
const BUTTON = "보유와 수량"
const BUTTONS: Record<string, string> = {
  [BUTTON]: "/buy", "매수 후보": "/buy", "모델 비중": "/buy", "모델 보유": "/buy", "살 종목": "/buy", "추천 종목": "/buy", "따라 사기": "/buy", "내 보유": "/buy", "매매 대기": "/buy", "현황": "/buy", "도움말": "/help",
}
// Commands of earlier versions, which had several lists and a ledger.
const MERGED = new Set(["/follow", "/holdings", "/trades", "/picks", "/signals", "/status"])

/**
 * What a message asks for. "/buy 3000만" and "보유와 수량 3,000만원" are the same; an amount alone means /buy, and any
 * other words are a share to look up. Plain words are read only in a private chat: a group has other conversations.
 */
export function readMessage(text: string, plain: boolean): Intent | null {
  const trimmed = text.trim().replace(/\s+/g, " ")
  if (!trimmed || trimmed.length > 60) return trimmed.startsWith("/") ? readMessage(trimmed.slice(0, 60), plain) : null
  let command: string, rest = trimmed
  if (trimmed.startsWith("/")) {
    const [head = "", ...words] = trimmed.split(" ")
    command = head.split("@", 1)[0]!.toLowerCase()
    if (MERGED.has(command)) command = "/buy"
    rest = words.join(" ")
  } else {
    if (!plain) return null
    const button = Object.keys(BUTTONS).find((label) => trimmed === label || trimmed.startsWith(`${label} `))
    if (button) {
      command = BUTTONS[button]!
      rest = trimmed.slice(button.length).trim()
    } else command = parseAmount(trimmed) == null ? "/stock" : "/buy"
  }
  const textOnly = /(^|\s)(text|텍스트)$/i.test(rest)
  if (textOnly) rest = rest.replace(/\s*(text|텍스트)$/i, "")
  // "/stock 삼성전자 3000만": the amount is the longest tail that reads as one.
  const words = rest.split(" ").filter(Boolean)
  let capital: number | null = null
  const from = command === "/stock" ? 1 : 0 // a share's code alone ("005930") is not an amount
  for (let i = from; i < words.length && capital == null; i++) {
    capital = parseAmount(words.slice(i).join(" "))
    if (capital != null) words.length = i
  }
  return { command, capital, query: words.join(" "), textOnly }
}

/** The button that stays under the input box and remembers the amount last used. */
export const keyboard = (capital: number | null) => ({
  keyboard: [[{ text: capital == null ? BUTTON : `${BUTTON} ${amountText(capital)}` }]],
  is_persistent: true, resize_keyboard: true, input_field_placeholder: "금액 또는 종목명",
})

export type SheetRow = { id: string; name: string; note: string; shares: number; cost_krw: number; price: string }
export type Sheet = { title: string; heading: string; how: string; rows: SheetRow[]; total: string; notes: string[]; waiting: string | null }

const FEWEST = 5 // an average of fewer picks says nothing
const WAITING = 5

/** What the strategy holds, as whole shares for this much money. */
export function orderSheet(capital: number, { items, waiting, trend, decision, evidence: e, record: r, usdkrw, as_of }: Ideas): Sheet {
  const rows = items.map((i) => order(i, i.weight_pct, capital, usdkrw))
  const spent = rows.reduce((sum, o) => sum + o.cost_krw, 0)
  return {
    title: STRATEGY.name, heading: `${date(as_of)} 종가`,
    how: [`${holdsText(trend.parts)} 보유. 코스피는 ${trend.average}일선보다 ${num(Math.abs(trend.gap), 1)}% ${trend.gap > 0 ? "높음" : "낮음"}. 다음 판단 ${monthDay(trend.next)}(${weekday(trend.next)})`, ...decision.filter((line) => !isQuiet(line))].join(". "),
    rows: rows.map((o) => ({ id: `${o.market}-${o.ticker}`, name: o.name, note: `${pct(o.weight_pct, o.weight_pct % 1 ? 1 : 0, false)}, ${noteOf(o)}${thin(o) ? ", 나눠 매수" : ""}`, shares: o.shares, cost_krw: o.cost_krw, price: price(o.price, o.market) })),
    total: `매수 ${num(spent)}원, 잔액 ${num(capital - spent)}원`,
    notes: [
      "손절가 없음. 수량은 전체 목표이니 보유 수량과 다른 만큼만 주문하세요.",
      `백테스트 ${e.start.slice(0, 4)}~: CAGR ${pct(e.cagr_pct)} (코스피 ${pct(e.index_cagr_pct)}), MDD ${pct(e.mdd_pct)} (코스피 ${pct(e.index_mdd_pct)})${e.low > 0 ? "" : ", 입증 전"}`,
      ...(r.scored < FEWEST ? [] : [`공개 후 ${date(r.since)}~: ${r.scored}종목 평균 ${pct(r.avg_return_pct)} (코스피 ${pct(r.avg_index_pct)})`]),
    ],
    waiting: waiting.length ? `상승장이 되면 살 종목: ${waiting.slice(0, WAITING).map((i) => i.name).join(", ")}` : null,
  }
}

export const sheetText = (s: Sheet) => [s.title, s.heading, s.how, "", ...s.rows.map((r) => `${r.name}: ${r.shares ? `${num(r.shares)}주, ${num(r.cost_krw)}원` : "1주 미만"}\n  ${r.note}, 현재가 ${r.price}`), "", s.total, ...s.notes, ...(s.waiting ? [s.waiting] : [])].join("\n")

export const orderCaption = (capital: number, given: boolean, age: Age, as_of: string) =>
  [`${amountText(capital)} 기준`, ...(age === "late" ? [`⚠️ ${date(as_of)} 자료, 갱신 지연`] : []), ...(given ? [] : ["금액 변경: 3000만"]), `${SITE}/strategy`].join("\n")

/** Once the updates have ended, what was held last, without share counts: nobody should trade on it. */
export const endedText = ({ items, as_of }: Ideas) =>
  [`${date(as_of)} 종가를 끝으로 갱신이 끝났습니다. 매매 안내로 쓰지 마세요.`, "", `마지막 보유: ${items.map((i) => `${i.name} ${pct(i.weight_pct, i.weight_pct % 1 ? 1 : 0, false)}`).join(", ")}`, "", `${SITE}/strategy`].join("\n")

export type Shelf = { reports: Report[]; stocks: Stock[]; ideas: Ideas; age: Age; clubLabel: (key: string) => string }

/** One share in a few lines, or the names to choose from. */
export function stockCard(query: string, capital: number | null, { reports: every, stocks, ideas, age, clubLabel }: Shelf): string {
  const q = query.replace(/\s/g, "").toLowerCase()
  if (!q) return "종목명이나 코드를 보내 주세요. 예: 삼성전자"
  const known = new Map<string, string>()
  for (const s of [...stocks, ...every, ...ideas.items]) if (!known.has(s.ticker)) known.set(s.ticker, s.name)
  const plain = (name: string) => name.replace(/\s/g, "").toLowerCase()
  const all = [...known]
  const exact = all.filter(([t, n]) => t.toLowerCase() === q || plain(n) === q)
  // Names that begin with the words first, short ones ahead: 삼성전자 before 삼성전자우.
  const near = exact.length ? exact : all.filter(([, n]) => plain(n).includes(q))
    .sort(([, a], [, b]) => Number(plain(b).startsWith(q)) - Number(plain(a).startsWith(q)) || a.length - b.length || a.localeCompare(b, "ko"))
  if (!near.length) return `'${query}' 검색 결과가 없습니다.`
  if (near.length > 1) return ["종목을 골라 이름이나 코드를 보내 주세요.", "", ...near.slice(0, 12).map(([t, n]) => `${n} ${t}`), ...(near.length > 12 ? [`외 ${near.length - 12}종목`] : [])].join("\n")

  const [ticker, name] = near[0]!
  const stock = stocks.find((s) => s.ticker === ticker), item = ideas.items.find((i) => i.ticker === ticker)
  const reports = every.filter((r) => r.ticker === ticker).sort((a, b) => (b.date ?? "").localeCompare(a.date ?? ""))
  const scored = reports.filter((r) => r.target_hit != null)
  const lines = [name === ticker ? name : `${name} ${ticker}`, ""]
  lines.push(stock ? `RS ${stock.rs} (한 달 전 ${stock.rs_month_ago ?? "없음"})${stock.industry ? `, ${stock.industry}` : ""}` : "RS 없음")
  if (stock) lines.push(`1개월 ${pct(stock.return_1m)}, 3개월 ${pct(stock.return_3m)}, 12개월 ${pct(stock.return_12m)}`)
  if (item) {
    const o = order(item, item.weight_pct, capital ?? DEFAULT_CAPITAL, ideas.usdkrw)
    lines.push(`${STRATEGY.name} 보유, 비중 ${pct(item.weight_pct, item.weight_pct % 1 ? 1 : 0, false)}${age === "ended" ? ` (${date(ideas.as_of)})` : `. ${amountText(capital ?? DEFAULT_CAPITAL)}이면 ${num(o.shares)}주${thin(o) ? ", 거래가 적어 나눠 매수" : ""}`}`)
  } else if (age !== "ended" && ideas.waiting.some((i) => i.ticker === ticker)) lines.push(`${STRATEGY.name} 매수 대기. ${waitingText(ideas.trend)}`)
  if (reports.length) {
    lines.push("", `학회 리포트 ${reports.length}건${scored.length ? `, 목표가 도달 ${scored.filter((r) => r.target_hit).length}/${scored.length}` : ""}`)
    for (const r of reports.slice(0, 3)) {
      const call = r.target == null ? "목표가 없음" : `목표 ${price(r.target, r.market)}${r.target_hit == null ? "" : r.target_hit ? " 도달" : " 미도달"}`
      lines.push(`${date(r.date)} ${clubLabel(r.club)}: ${call}, 현재 수익률 ${pct(r.return_pct)}`)
    }
    lines.push("", `${SITE}/stocks/${ticker}`)
  } else lines.push("", "학회 리포트 없음")
  return lines.join("\n")
}
