import type { Ideas, Report, Stock } from "@/lib/schemas"

import { date, num, pct, price } from "../format.ts"
import { amountText, DEFAULT_CAPITAL, EXIT_TEXT, LIST_TEXT, order, orders, parseAmount, type IdeaList, type Order, type Priced } from "../sizing.ts"
import { SITE, type Book } from "./ledger.ts"

export const ORDER_COMMANDS = ["/buy", "/picks", "/follow"] as const
export type OrderCommand = (typeof ORDER_COMMANDS)[number]
export type Intent = { command: string; capital: number | null; query: string; textOnly: boolean }

// The words on the buttons. Telegram sends a pressed button back as plain text.
const BUTTONS: Record<string, string> = { "살 종목": "/buy", "추천 종목": "/picks", "따라 사기": "/follow", "내 보유": "/holdings", "매매 대기": "/signals", "현황": "/status", "도움말": "/help" }

/**
 * What a message asks for. "/buy 3000만" and "살 종목 3,000만원" are the same; an amount alone means /buy, and any
 * other words are a share to look up. Plain words are read only in a private chat: a group has other conversations.
 */
export function readMessage(text: string, plain: boolean): Intent | null {
  const trimmed = text.trim().replace(/\s+/g, " ")
  if (!trimmed || trimmed.length > 60) return trimmed.startsWith("/") ? readMessage(trimmed.slice(0, 60), plain) : null
  let command = "", rest = trimmed
  if (trimmed.startsWith("/")) {
    const [head = "", ...words] = trimmed.split(" ")
    command = head.split("@", 1)[0]!.toLowerCase()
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

/** Buttons that stay under the input box and remember the amount last used. */
export function keyboard(capital: number | null) {
  const money = capital == null ? "" : ` ${amountText(capital)}`
  return {
    keyboard: [[`살 종목${money}`, `추천 종목${money}`], [`따라 사기${money}`, "내 보유"], ["매매 대기", "현황", "도움말"]].map((row) => row.map((text) => ({ text }))),
    is_persistent: true, resize_keyboard: true, input_field_placeholder: "금액이나 종목 이름",
  }
}

export type SheetRow = { id: string; name: string; note: string; shares: number; cost_krw: number; price: string; stop: string; loss_krw: number | null; held: boolean }
export type Sheet = { title: string; how: string; exit: string; rows: SheetRow[]; empty: string; total: string; proof: string | null; record: string | null }

const row = (o: Order<Priced & { ticker: string; name: string }>, note: string, held: boolean): SheetRow => ({
  id: `${o.market}-${o.ticker}`, name: o.name, note, shares: o.shares, cost_krw: o.cost_krw, held,
  price: price(o.price, o.market), stop: o.stop == null ? "" : price(o.stop, o.market), loss_krw: o.loss_krw,
})

function total(rows: SheetRow[], capital: number): string {
  const spent = rows.reduce((sum, r) => sum + r.cost_krw, 0), loss = rows.reduce((sum, r) => sum + (r.loss_krw ?? 0), 0)
  return `합계 ${num(spent)}원, 남는 돈 ${num(capital - spent)}원, 모두 손절하면 -${num(loss)}원`
}

const proof = (list: IdeaList) => list.evidence &&
  `이 규칙의 백테스트 ${list.evidence.start.slice(0, 4)}~: 연 ${pct(list.evidence.cagr_pct)} (지수 ${pct(list.evidence.index_cagr_pct)}), 최대 낙폭 ${pct(list.evidence.mdd_pct)} (지수 ${pct(list.evidence.index_mdd_pct)})`

const FEWEST = 5 // an average of fewer picks says nothing
const record = (list: IdeaList) => !list.record ? null : list.record.scored < FEWEST ? `실제 추천 성적은 ${date(list.record.since)}부터 기록하고 있습니다`
  : `실제 추천 성적 ${date(list.record.since)}~: ${list.record.scored}종목 평균 ${pct(list.record.avg_return_pct)} (지수 ${pct(list.record.avg_index_pct)}), 지수보다 나은 종목 ${list.record.beat}개`

function ideaSheet(list: IdeaList, capital: number, usdkrw: number): Sheet {
  const rows = orders(list, capital, usdkrw).map((o) => row(o, o.rs == null ? o.reason : `RS ${o.rs}, ${o.reason}`, o.held))
  const text = LIST_TEXT[list.key]
  return { ...text, exit: EXIT_TEXT[list.key], rows, empty: list.key === "signal" ? "지금 새로 살 신호가 없습니다" : "조건에 맞는 종목이 없습니다", total: total(rows, capital), proof: proof(list), record: record(list) }
}

export function orderSheets(command: OrderCommand, capital: number, ideas: Ideas, book: Book): Sheet[] {
  if (command === "/follow") {
    const staying = book.positions.filter((p) => !p.exit_pending)
    const rows = staying.map((p) => row(order(p, p.weight_pct, capital, ideas.usdkrw), `비중 ${pct(p.weight_pct, 1, false)}, ${date(p.entry_date)} 진입, 수익률 ${pct(p.return_pct)}`, false))
    const leaving = book.positions.length - staying.length
    return [{
      title: "모델 포트폴리오 따라 사기", rows, empty: "보유 종목이 없습니다", total: total(rows, capital), proof: null, record: null, exit: EXIT_TEXT.follow,
      how: `${book.strategy}. 지금 비중대로 나눕니다.${book.parked_weight_pct >= 1 ? ` ${pct(book.parked_weight_pct, 0, false)}는 지수 바구니라 현금으로 남습니다.` : ""}${leaving ? ` 팔 예정인 ${leaving}종목은 뺐습니다.` : ""}`,
    }]
  }
  return ideas.lists.filter((l) => command === "/buy" || l.key !== "signal").map((l) => ideaSheet(l, capital, ideas.usdkrw))
}

export function sheetsText(sheets: Sheet[]): string {
  return sheets.map((s) => [s.title, s.how, "", ...(s.rows.length ? s.rows.map((r) =>
    `${r.name}: ${r.shares ? `${num(r.shares)}주, ${num(r.cost_krw)}원` : "금액이 1주보다 작음"}\n  지금 ${r.price}, 손절 ${r.stop || "없음"}${r.held ? ", 모델 보유" : ""}`) : [s.empty]),
  "", ...(s.rows.length ? [s.exit, s.total] : []), ...(s.proof ? [s.proof] : []), ...(s.record ? [s.record] : [])].join("\n")).join("\n\n")
}

export function orderCaption(command: OrderCommand, capital: number, given: boolean, ideas: Ideas): string {
  const several = command === "/follow" ? "" : "\n그림마다 이 돈을 그 방법에 모두 쓸 때의 주수입니다."
  return `${amountText(capital)} 기준 / ${ideas.as_of} 종가${several}${given ? "" : "\n금액을 보내면 다시 계산합니다. 예: 3000만"}`
}

export type Shelf = { reports: Report[]; stocks: Stock[]; ideas: Ideas; book: Book; clubLabel: (key: string) => string }

/** One share in a few lines, or the names to choose from. */
export function stockCard(query: string, capital: number | null, shelf: Shelf): string {
  const q = query.replace(/\s/g, "").toLowerCase()
  if (!q) return "종목 이름이나 코드를 보내 주세요. 예: 삼성전자"
  const known = new Map<string, string>()
  for (const s of [...shelf.stocks, ...shelf.reports]) if (!known.has(s.ticker)) known.set(s.ticker, s.name)
  const plain = (name: string) => name.replace(/\s/g, "").toLowerCase()
  const all = [...known]
  const exact = all.filter(([t, n]) => t.toLowerCase() === q || plain(n) === q)
  // Names that begin with the words first, short ones ahead: 삼성전자 before 삼성전자우.
  const near = exact.length ? exact : all.filter(([, n]) => plain(n).includes(q))
    .sort(([, a], [, b]) => Number(plain(b).startsWith(q)) - Number(plain(a).startsWith(q)) || a.length - b.length || a.localeCompare(b, "ko"))
  if (!near.length) return `'${query}'에 맞는 종목이 없습니다.\n학회가 다뤘거나 시가총액이 큰 종목만 찾을 수 있습니다.`
  if (near.length > 1) return ["어느 종목인가요? 이름이나 코드를 그대로 보내 주세요.", "", ...near.slice(0, 12).map(([t, n]) => `${n} ${t}`), ...(near.length > 12 ? [`외 ${near.length - 12}종목`] : [])].join("\n")

  const [ticker, name] = near[0]!
  const stock = shelf.stocks.find((s) => s.ticker === ticker)
  const reports = shelf.reports.filter((r) => r.ticker === ticker).sort((a, b) => (b.date ?? "").localeCompare(a.date ?? ""))
  const scored = reports.filter((r) => r.target_hit != null)
  const position = shelf.book.positions.find((p) => p.ticker === ticker)
  const lines = [name === ticker ? name : `${name} ${ticker}`, ""]
  lines.push(stock ? `RS ${stock.rs} (한 달 전 ${stock.rs_month_ago ?? "없음"})${stock.industry ? `, ${stock.industry}` : ""}` : "RS 없음 (시가총액 상위 종목이 아님)")
  if (stock) lines.push(`1개월 ${pct(stock.return_1m)}, 3개월 ${pct(stock.return_3m)}, 12개월 ${pct(stock.return_12m)}`)
  if (position) lines.push(`모델 포트폴리오 보유 ${pct(position.weight_pct, 1, false)}, 수익률 ${pct(position.return_pct)}${position.exit_pending ? ", 매도 대기" : ""}`)
  for (const list of shelf.ideas.lists) {
    const item = list.items.find((i) => i.ticker === ticker)
    if (!item) continue
    const o = order(item, list.weight_pct, capital ?? DEFAULT_CAPITAL, shelf.ideas.usdkrw)
    lines.push(`${LIST_TEXT[list.key].title}: ${amountText(capital ?? DEFAULT_CAPITAL)}이면 ${num(o.shares)}주, 손절 ${price(o.stop, o.market)}`)
  }
  if (reports.length) {
    lines.push("", `학회 리포트 ${reports.length}건${scored.length ? `, 목표가 도달 ${scored.filter((r) => r.target_hit).length}/${scored.length}` : ""}`)
    for (const r of reports.slice(0, 3)) {
      const call = r.target == null ? "목표가 없음" : `목표 ${price(r.target, r.market)}${r.target_hit == null ? "" : r.target_hit ? " 도달" : " 미도달"}`
      lines.push(`${date(r.date)} ${shelf.clubLabel(r.club)}: ${call}, 지금 ${pct(r.return_pct)}`)
    }
    lines.push("", `${SITE}/stocks/${ticker}`)
  } else lines.push("", "학회 리포트 없음")
  return lines.join("\n")
}
