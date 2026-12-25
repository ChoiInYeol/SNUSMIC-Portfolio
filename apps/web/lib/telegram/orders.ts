import type { Ideas, Report, Stock } from "@/lib/schemas"

import { date, num, pct, price } from "../format.ts"
import { josa } from "../josa.ts"
import { SITE } from "../links.ts"
import { monthDay, PLACE, weekday, type Age } from "../moments.ts"
import { INSTRUMENTS } from "../prices/instruments.ts"
import { RS_TEXT } from "../rotation.ts"
import { amountText, DEFAULT_CAPITAL, holdsShares, holdsText, isNews, isQuiet, marketText, missingText, noteOf, order, parseAmount, reasonOf, STRATEGY, thin, waitingText, weightText } from "../sizing.ts"

export type Intent = { command: string; capital: number | null; query: string; textOnly: boolean }

// The words on the button. Telegram sends a pressed button back as plain text, and phones may still show the older ones.
const BUTTON = "보유 종목과 수량"
const BUTTONS: Record<string, string> = {
  [BUTTON]: "/buy", "보유와 수량": "/buy", "매수 후보": "/buy", "모델 비중": "/buy", "모델 보유": "/buy", "살 종목": "/buy", "추천 종목": "/buy", "따라 사기": "/buy", "내 보유": "/buy", "매매 대기": "/buy", "현황": "/buy", "도움말": "/help",
}
// Commands of earlier versions, which had several lists and a ledger.
const MERGED = new Set(["/follow", "/holdings", "/trades", "/picks", "/signals", "/status"])

/**
 * What a message asks for. "/buy 3000만" and "보유 종목과 수량 3,000만원" are the same; an amount alone means /buy, and any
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
export type Sheet = { title: string; heading: string; how: string[]; rows: SheetRow[]; total: string; notes: string[] }

const FEWEST = 5 // an average of fewer picks says nothing
const WAITING = 5

/** What the strategy holds, as whole shares for this much money, with why and what comes next. */
export function orderSheet(capital: number, { items, waiting, trend, decision, record: r, usdkrw, as_of }: Ideas): Sheet {
  const rows = items.map((i) => order(i, i.weight_pct, capital, usdkrw))
  const spent = rows.reduce((sum, o) => sum + o.cost_krw, 0)
  const next = trend.markets.flatMap(({ market, index, up }) => {
    const names = waiting.filter((i) => i.market === market).slice(0, WAITING).map((i) => i.name).join(", ")
    return names ? [`${up ? "다음에" : `${josa(INSTRUMENTS[index].name, "이/가")} ${trend.average}일선보다 높아지면`} 살 ${PLACE[market]} 종목: ${names}`] : []
  })
  return {
    title: STRATEGY.name, heading: `투자금 ${amountText(capital)}, ${date(as_of)} 종가`,
    how: [
      `보유: ${holdsText(items)}`,
      ...decision.filter((line) => !isQuiet(line) || isNews(line)),
      ...trend.markets.map((m) => marketText(m, m.gap, trend.average, holdsShares(items, m.market)).join("")),
      missingText(trend.next, as_of) ?? `다음 판단일: ${monthDay(trend.next)}(${weekday(trend.next)})`,
    ],
    rows: rows.map((o) => ({ id: `${o.market}-${o.ticker}`, name: o.name, note: `비중 ${weightText(o.weight_pct)}, ${noteOf(o)}${thin(o) ? ", 거래가 적어 나눠 매수" : ""}`, shares: o.shares, cost_krw: o.cost_krw, price: price(o.price, o.market) })),
    total: `매수 금액 ${num(spent)}원, 남는 금액 ${num(capital - spent)}원`,
    notes: [
      "수량은 보유할 전체 수량입니다. 이미 가진 수량과 다른 만큼만 사고파세요. 손절가는 없습니다.",
      ...(r.scored < FEWEST ? [] : [`${date(r.since)}부터 산 ${r.scored}종목의 평균 수익률 ${pct(r.avg_return_pct)}, 같은 기간 지수 ${pct(r.avg_index_pct)}`]),
      ...next,
      ...(items.some((i) => i.rs !== null) ? [RS_TEXT] : []),
    ],
  }
}

export const sheetText = (s: Sheet) => [s.title, s.heading, "", ...s.how, "", ...s.rows.map((r) => `${r.name}: ${r.shares ? `${num(r.shares)}주, ${num(r.cost_krw)}원` : "1주 미만"}\n  ${r.note}, 종가 ${r.price}`), "", s.total, ...s.notes].join("\n")

export const orderCaption = (capital: number, given: boolean, age: Age, as_of: string) =>
  [`투자금 ${amountText(capital)} 기준입니다.`, ...(age === "late" ? [`${date(as_of)} 종가까지의 내용입니다. 새 판단이 아직 올라오지 않았습니다.`] : []), ...(given ? [] : ["다른 금액은 3000만처럼 보내 주세요."]), `${SITE}/strategy`].join("\n")

/** Once the updates have ended, what was held last, without share counts: nobody should trade on it. */
export const endedText = ({ items, as_of }: Ideas) =>
  [`${date(as_of)} 종가를 끝으로 갱신이 끝났습니다. 매매에 쓰지 마세요.`, "", `마지막 보유: ${items.map((i) => `${i.name} ${weightText(i.weight_pct)}`).join(", ")}`, "", `${SITE}/strategy`].join("\n")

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
  if (stock) {
    if (stock.industry) lines.push(`업종 ${stock.industry}`)
    lines.push(`수익률 1개월 ${pct(stock.return_1m)}, 3개월 ${pct(stock.return_3m)}, 12개월 ${pct(stock.return_12m)}`)
    lines.push(`RS ${stock.rs}${stock.rs_month_ago == null ? "" : `, 한 달 전 ${stock.rs_month_ago}`} (시장에서 몇 번째로 강한지, 99가 가장 강함)`)
  }
  const waiting = age !== "ended" && ideas.waiting.find((i) => i.ticker === ticker)
  if (item) {
    const o = order(item, item.weight_pct, capital ?? DEFAULT_CAPITAL, ideas.usdkrw), held = `${STRATEGY.name} 전략이 보유한 종목입니다. 비중`, weight = weightText(item.weight_pct)
    if (item.rs === null) lines.push(reasonOf(item))
    lines.push(age === "ended" ? `${date(ideas.as_of)}까지 ${held}은 ${weight}였습니다.` : `${held} ${weight}, ${amountText(capital ?? DEFAULT_CAPITAL)}이면 ${num(o.shares)}주${thin(o) ? "(거래가 적어 나눠 매수)" : ""}입니다.`)
  } else if (waiting) lines.push(`${STRATEGY.name} 전략이 다음에 살 종목입니다. ${waitingText(ideas.trend.markets.find((m) => m.market === waiting.market)!, ideas.trend.average)}`)
  if (reports.length) {
    lines.push("", `학회 리포트 ${reports.length}건${scored.length ? `, 목표가가 있는 ${scored.length}건 중 ${scored.filter((r) => r.target_hit).length}건 도달` : ""}`)
    for (const r of reports.slice(0, 3)) {
      const call = r.target == null ? "목표가 없음" : `목표가 ${price(r.target, r.market)}${r.target_hit == null ? "" : r.target_hit ? " 도달" : " 미도달"}`
      lines.push(`${date(r.date)} ${clubLabel(r.club)}: ${call}, 발간 후 수익률 ${pct(r.return_pct)}`)
    }
    lines.push("", `${SITE}/stocks/${ticker}`)
  } else lines.push("", "학회 리포트가 없습니다.")
  return lines.join("\n")
}
