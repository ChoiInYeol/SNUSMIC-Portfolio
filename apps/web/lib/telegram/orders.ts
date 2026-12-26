import type { FollowedStrategy } from "@/lib/data"
import type { Report, Stock } from "@/lib/schemas"

import { date, num, pct, price } from "../format.ts"
import { josa } from "../josa.ts"
import { SITE } from "../links.ts"
import { PLACE } from "../moments.ts"
import { INSTRUMENTS } from "../prices/instruments.ts"
import { RS_TEXT } from "../rotation.ts"
import { amountText, DEFAULT_CAPITAL, holdsShares, holdsText, LIMITS, order, parseAmount, reasonOf, thin, weightText } from "../sizing.ts"
import { KEYS, STRATEGIES, strategyPath } from "../strategies.ts"
import { countsText, decidesText, dueOf, marketText, phaseOf, slippedText, standingOf, standingText, todoOf, UNRANKED, warningOf } from "../todo.ts"

/** `query`: the words that are no amount: a share, or what /odds is asked. */
export type Intent = { command: string; capital: number | null; query: string; textOnly: boolean }

// The words on the buttons. Telegram sends a pressed one back as plain text, and phones may still show the older ones.
const BUTTONS: Record<string, string> = {
  "오늘 할 일": "/today", ...Object.fromEntries(KEYS.flatMap((key) => [[STRATEGIES[key].short, `/${key}`], [STRATEGIES[key].name, `/${key}`]])), "목표 금액": "/odds", "도움말": "/help",
  "보유 종목과 수량": "/buy", "보유와 수량": "/buy", "매수 후보": "/buy", "모델 비중": "/buy", "모델 보유": "/buy", "살 종목": "/buy", "추천 종목": "/buy", "따라 사기": "/buy", "내 보유": "/buy", "매매 대기": "/today", "현황": "/today",
}
// Commands of earlier versions, which had several lists and a ledger.
const MERGED: Record<string, string> = { "/follow": "/buy", "/holdings": "/buy", "/picks": "/buy", "/trades": "/today", "/signals": "/today", "/status": "/today" }

/**
 * What a message asks for. "/top3 3000만" and "상위 3종목 3,000만원" are the same; an amount alone asks for the shares of
 * every strategy, and any other words are a share to look up, as are six digits, which are a Korean share's code. Plain words
 * are read only in a private chat: a group has other conversations.
 */
export function readMessage(text: string, plain: boolean): Intent | null {
  const whole = text.trim().replace(/\s+/g, " "), trimmed = whole.replace(/ (text|텍스트)$/i, ""), textOnly = trimmed !== whole
  if (!trimmed || (trimmed.length > 60 && !trimmed.startsWith("/"))) return null
  let command: string, rest = trimmed
  if (trimmed.startsWith("/")) {
    const [head = "", ...words] = trimmed.split(" "), typed = head.split("@", 1)[0]!.toLowerCase()
    command = MERGED[typed] ?? typed
    rest = words.join(" ")
  } else {
    if (!plain) return null
    const button = Object.keys(BUTTONS).find((label) => trimmed === label || trimmed.startsWith(`${label} `))
    if (button) {
      command = BUTTONS[button]!
      rest = trimmed.slice(button.length).trim()
    } else command = parseAmount(trimmed) == null || /^\d{6}$/.test(trimmed) ? "/stock" : "/buy"
  }
  if (command === "/odds") return { command, capital: null, query: rest, textOnly }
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

/** The buttons that stay under the input box and remember the amount last used. */
export const keyboard = (capital: number | null) => ({
  keyboard: [[{ text: "오늘 할 일" }], KEYS.map((key) => ({ text: capital == null ? STRATEGIES[key].short : `${STRATEGIES[key].short} ${amountText(capital)}` }))],
  is_persistent: true, resize_keyboard: true, input_field_placeholder: "금액 또는 종목명",
})

/** What there is to trade now or to be warned of, and what that stands on. `listed`: the shares are named below, one by one. */
type Asked = { todo: string[]; how: string[] }
function askedOf(s: FollowedStrategy, now: Date, listed: boolean): Asked {
  const phase = phaseOf(s, now), trades = todoOf(s.trades, now, now).flatMap(({ when, lines }) => [when, ...lines])
  const quiet = phase !== "overdue" && `지금은 사고팔 것이 없습니다.${phase === "tonight" ? " 오늘 저녁에 새 판단이 나옵니다." : ""}`
  const holds = s.trend ? holdsText(s.items) : !listed && s.items.map((i) => i.name).join(", ")
  const how = s.trend ? s.trend.markets.map((m) => marketText(m, m.gap, s.trend!.average, holdsShares(s.items, m.market)).join("")) : [slippedText(s)]
  const told = (lines: (string | false | null)[]) => lines.filter((line) => typeof line === "string")
  return {
    todo: told([...(trades.length ? trades : [quiet]), warningOf(s, phase)]),
    how: told([holds && `${trades.length ? "매매 뒤 보유" : "보유"}: ${holds}`, ...how, s.news, decidesText(s, phase, now)]),
  }
}

/** Both strategies in a few lines each: what there is to trade, so that nothing is overlooked. */
export const todayText = (strategies: FollowedStrategy[], now: Date) =>
  strategies.map((s) => {
    if (phaseOf(s, now) === "ended") return endedText(s)
    const { todo, how } = askedOf(s, now, false)
    return [`[${s.name}]`, ...todo, ...how].join("\n")
  }).concat("금액을 적으면 몇 주씩 살지 알려 드립니다. 예: /buy 3000만").join("\n\n")

export type SheetRow = { id: string; name: string; note: string; shares: number; cost_krw: number; price: string }
export type Sheet = Asked & { title: string; heading: string; rows: SheetRow[]; total: string; notes: string[] }

const FEWEST = 5 // an average of fewer picks says nothing
const WAITING = 5

/** What a strategy holds, as whole shares for this much money, with why and what comes next. */
export function orderSheet(capital: number, s: FollowedStrategy, usdkrw: number, now: Date): Sheet {
  const { items, waiting, trend, record: r } = s, rows = items.map((i) => order(i, i.weight_pct, capital, usdkrw)), spent = rows.reduce((sum, o) => sum + o.cost_krw, 0)
  const next = trend ? trend.markets.flatMap(({ market, index, up }) => {
    const names = waiting.filter((i) => i.market === market).slice(0, WAITING).map((i) => i.name).join(", ")
    return names ? [`${up ? "다음에" : `${josa(INSTRUMENTS[index].name, "이/가")} ${trend.average}일선보다 높아지면`} 살 ${PLACE[market]} 종목: ${names}`] : []
  }) : [`다음 순위: ${waiting.slice(0, WAITING).map((i) => `${i.rank}위 ${i.name}`).join(", ")}`]
  return {
    title: s.name, heading: `투자금 ${amountText(capital)}, ${date(s.as_of)} 종가`, ...askedOf(s, now, true),
    rows: rows.map((o) => ({
      id: `${o.market}-${o.ticker}`, name: o.name, shares: o.shares, cost_krw: o.cost_krw, price: price(o.price, o.market),
      note: [`비중 ${weightText(o.weight_pct)}`, o.rs !== null && (trend ? `RS ${o.rs}` : o.rank && `지금 ${o.rank}위`), reasonOf(o), thin(o) && "거래가 적어 나눠 매수"].filter(Boolean).join(", "),
    })),
    total: `매수 금액 ${num(spent)}원, 남는 금액 ${num(capital - spent)}원`,
    notes: [
      `${countsText(dueOf(s.trades, now).length > 0, phaseOf(s, now))} 손절가는 없습니다.`,
      ...(r.scored < FEWEST ? [] : [`${date(r.since)}부터 산 ${r.scored}종목의 평균 수익률 ${pct(r.avg_return_pct)}, 같은 기간 지수 ${pct(r.avg_index_pct)}`]),
      ...(waiting.length ? next : [UNRANKED]),
      ...(trend && items.some((i) => i.rs !== null) ? [RS_TEXT] : []),
    ],
  }
}

export const sheetText = (s: Sheet) => [s.title, s.heading, "", ...s.todo, ...s.how, "", ...s.rows.map((r) => `${r.name}: ${r.shares ? `${num(r.shares)}주, ${num(r.cost_krw)}원` : "1주 미만"}\n  ${r.note}, 종가 ${r.price}`), "", s.total, ...s.notes].join("\n")

/** Under the picture of a strategy. `given`: the amount was named in the message. */
export const orderCaption = (capital: number, given: boolean, s: FollowedStrategy, now: Date) =>
  [`${s.name}, 투자금 ${amountText(capital)} 기준입니다.`, warningOf(s, phaseOf(s, now)), !given && `다른 금액은 /${s.key} 3000만처럼 적어 주세요.`, `${SITE}${strategyPath(s.key)}`].filter(Boolean).join("\n")

/** For words after a command that are no amount: counting for another one would be a wrong answer. */
export const unreadText = (command: string) => `금액을 읽지 못했습니다. ${LIMITS}로 적어 주세요. 예: ${command} 3000만`

/** Once the updates have ended, what was held last, without share counts: nobody should trade on it. */
export const endedText = (s: FollowedStrategy) =>
  [`[${s.name}]`, `${date(s.as_of)} 종가를 끝으로 갱신이 끝났습니다. 매매에 쓰지 마세요.`, `마지막 보유: ${s.items.map((i) => `${i.name} ${weightText(i.weight_pct)}`).join(", ")}`].join("\n")

export type Shelf = { reports: Report[]; stocks: Stock[]; strategies: FollowedStrategy[]; usdkrw: number; now: Date; clubLabel: (key: string) => string }

/** One share in a few lines, or the names to choose from. */
export function stockCard(query: string, capital: number | null, { reports: every, stocks, strategies, usdkrw, now, clubLabel }: Shelf): string {
  const q = query.replace(/\s/g, "").toLowerCase()
  if (!q) return "종목명이나 코드를 보내 주세요. 예: 삼성전자"
  const known = new Map<string, string>()
  for (const s of [...stocks, ...every, ...strategies.flatMap((f) => [...f.items, ...f.waiting])]) if (!known.has(s.ticker)) known.set(s.ticker, s.name)
  const plain = (name: string) => name.replace(/\s/g, "").toLowerCase()
  const all = [...known]
  const exact = all.filter(([t, n]) => t.toLowerCase() === q || plain(n) === q)
  // Names that begin with the words first, short ones ahead: 삼성전자 before 삼성전자우.
  const near = exact.length ? exact : all.filter(([, n]) => plain(n).includes(q))
    .sort(([, a], [, b]) => Number(plain(b).startsWith(q)) - Number(plain(a).startsWith(q)) || a.length - b.length || a.localeCompare(b, "ko"))
  if (!near.length) return `'${query}' 검색 결과가 없습니다.`
  if (near.length > 1) return ["종목을 골라 이름이나 코드를 보내 주세요.", "", ...near.slice(0, 12).map(([t, n]) => `${n} ${t}`), ...(near.length > 12 ? [`외 ${near.length - 12}종목`] : [])].join("\n")

  const [ticker, name] = near[0]!
  const stock = stocks.find((s) => s.ticker === ticker), fund = strategies.flatMap((f) => f.items).find((i) => i.ticker === ticker && i.rs === null)
  const reports = every.filter((r) => r.ticker === ticker).sort((a, b) => (b.date ?? "").localeCompare(a.date ?? ""))
  const scored = reports.filter((r) => r.target_hit != null)
  const lines = [name === ticker ? name : `${name} ${ticker}`, ""]
  if (stock) {
    if (stock.industry) lines.push(`업종 ${stock.industry}`)
    lines.push(`수익률 1개월 ${pct(stock.return_1m)}, 3개월 ${pct(stock.return_3m)}, 12개월 ${pct(stock.return_12m)}`)
    lines.push(`RS ${stock.rs}${stock.rs_month_ago == null ? "" : `, 한 달 전 ${stock.rs_month_ago}`} (시장에서 몇 번째로 강한지, 99가 가장 강함)`)
  }
  if (fund) lines.push(reasonOf(fund))
  for (const s of strategies) {
    const at = standingOf(s, ticker), ended = phaseOf(s, now) === "ended"
    if (at?.state === "held" || at?.state === "buy") {
      const o = order(at.item, at.item.weight_pct, capital ?? DEFAULT_CAPITAL, usdkrw), weight = weightText(o.weight_pct)
      lines.push(ended ? `${date(s.as_of)}까지 ${s.name} 전략이 보유한 종목입니다. 비중은 ${weight}였습니다.`
        : `${standingText(s, at, now)} 비중 ${weight}, ${amountText(capital ?? DEFAULT_CAPITAL)}이면 ${num(o.shares)}주${thin(o) ? "(거래가 적어 나눠 매수)" : ""}입니다.`)
    } else if (at && !ended) lines.push(standingText(s, at, now))
  }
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
