import type { FollowedStrategy } from "@/lib/data"

import { date, direction, krwChange, num, pct, price } from "../format.ts"
import { josa } from "../josa.ts"
import { PLACE } from "../moments.ts"
import { INSTRUMENTS } from "../prices/instruments.ts"
import { RS_TEXT } from "../rotation.ts"
import { earnedText, elsewhere, grown, sinceText } from "../signals.ts"
import { amountText, groupsOf, holdsShares, holdsText, LIMITS, order, parseAmount, reasonOf, thin, weightText } from "../sizing.ts"
import { KEYS, STRATEGIES } from "../strategies.ts"
import { countsText, decidesText, dueOf, marketText, phaseOf, slippedText, todoOf, UNRANKED, warningOf } from "../todo.ts"
import { change, LONG, urgentIn, type Block, type Card } from "./card.ts"

/** `query`: the words that are no amount: a share, or what /odds is asked. */
export type Intent = { command: string; capital: number | null; query: string; textOnly: boolean }

// The words on the buttons. Telegram sends a pressed one back as plain text, and phones may still show the older ones.
const BUTTONS: Record<string, string> = {
  "오늘 할 일": "/today", "현재 포트폴리오": "/portfolio", "종목 분석": "/stock", "목표 금액 확률": "/odds",
  ...Object.fromEntries(KEYS.flatMap((key) => [[STRATEGIES[key].short, `/${key}`], [STRATEGIES[key].name, `/${key}`]])), "도움말": "/help",
  "포트폴리오": "/portfolio", "포폴": "/portfolio", "내 보유": "/portfolio", "모델 보유": "/portfolio", "모델 비중": "/portfolio", "현황": "/portfolio", "체결 내역": "/portfolio",
  "보유 종목과 수량": "/buy", "보유와 수량": "/buy", "매수 후보": "/buy", "살 종목": "/buy", "추천 종목": "/buy", "따라 사기": "/buy", "매매 대기": "/today", "목표 금액": "/odds",
}
// Commands of earlier versions, which had several lists and a ledger.
const MERGED: Record<string, string> = { "/holdings": "/portfolio", "/status": "/portfolio", "/trades": "/portfolio", "/follow": "/buy", "/picks": "/buy", "/signals": "/today" }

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
  // "/stock 삼성전자 3000만": the amount is the longest tail that reads as one. A share's code alone ("005930") is none, nor is the number of "S&P 500".
  const words = rest.split(" ").filter(Boolean), named = command === "/stock"
  let capital: number | null = null
  for (let i = named ? 1 : 0; i < words.length && capital == null; i++) {
    const tail = words.slice(i).join(" ")
    capital = named && /^\d{1,3}( |$)/.test(tail) ? null : parseAmount(tail)
    if (capital != null) words.length = i
  }
  return { command, capital, query: words.join(" "), textOnly }
}

/** The buttons that stay under the input box. Those of the strategies remember the amount last used. */
export const keyboard = (capital: number | null) => ({
  keyboard: [["오늘 할 일", "현재 포트폴리오"], KEYS.map((key) => (capital == null ? STRATEGIES[key].short : `${STRATEGIES[key].short} ${amountText(capital)}`)), ["종목 분석", "목표 금액 확률"]].map((row) => row.map((text) => ({ text }))),
  is_persistent: true, resize_keyboard: true, input_field_placeholder: "금액 또는 종목명",
})

const endingText = (s: FollowedStrategy) => `${date(s.as_of)} 종가를 끝으로 갱신이 끝났습니다. 매매에 쓰지 마세요.`

/** What a strategy has to trade now or to be warned of, and what that stands on. */
export function askedOf(s: FollowedStrategy, now: Date) {
  const phase = phaseOf(s, now), warning = phase === "ended" ? endingText(s) : warningOf(s, phase), todo = todoOf(s.trades, now, now).map(({ when, lines }) => [when, ...lines])
  // The trades of a strategy without funds name all it holds afterwards.
  const holds = s.trend ? holdsText(s.items) : !todo.length && s.items.map((i) => i.name).join(", ")
  const how = s.trend ? s.trend.markets.map((m) => marketText(m, m.gap, s.trend!.average, holdsShares(s.items, m.market)).join("")) : [slippedText(s)]
  return {
    phase, state: todo.length ? "매매 있음" : phase === "overdue" ? "갱신 지연" : phase === "ended" ? "갱신 끝남" : "매매 없음",
    /** To be set off: what to do, market by market, then what is wrong. */
    urgent: [...todo, ...(warning ? [[warning]] : [])].map((lines): Block => ({ kind: "todo", lines })),
    trading: todo.length > 0,
    holds: holds ? `${todo.length ? "매매 후 보유" : "보유"}: ${holds}` : null,
    how: [...how, s.news].filter((line) => line !== null), next: decidesText(s, phase, now),
    /** What it has made since the first of what it holds now came in. */
    earned: earnedText(s),
  }
}

/** Both strategies on one card: what there is to trade, so that nothing is overlooked. */
export const todayCard = (strategies: FollowedStrategy[], now: Date): Card => ({
  title: "오늘 할 일", sub: "두 전략이 지금 사고파는 종목입니다.",
  caption: ["오늘 할 일", ...strategies.flatMap((s) => { const { state, urgent } = askedOf(s, now); return [`${s.name}: ${state}`, ...urgentIn(urgent)] })],
  blocks: strategies.flatMap((s): Block[] => {
    const { phase, state, urgent, trading, holds, how, next, earned } = askedOf(s, now), part: Block = { kind: "part", title: s.name, state, strong: trading }
    if (phase === "ended") return [part, ...urgent, { kind: "text", lines: [lastText(s)] }]
    return [part, ...urgent, ...(holds ? [{ kind: "text" as const, tone: "strong" as const, lines: [holds] }] : []), { kind: "text", lines: [...how, ...(earned ? [earned] : []), ...(next ? [next] : [])] }]
  }),
})

const FEWEST = 5 // an average of fewer picks says nothing
const WAITING = 5

/** This much money in the strategy since the first of what it holds now came in, and kept elsewhere meanwhile. */
function costBlock({ signal, as_of, record }: FollowedStrategy, capital: number): Block[] {
  if (!signal) return []
  return [{
    kind: "table", title: `기회비용 (${amountText(capital)} 기준, ${sinceText(signal, as_of, record.since ?? as_of)})`, heads: ["", "수익률", "평가금액", "전략 대비"],
    rows: [
      { name: "전략", figures: [change(signal.return_pct), { text: amountText(grown(capital, signal.return_pct)) }, { text: "–" }] },
      ...elsewhere(signal, capital).map(({ name, made, worth, against }) => ({ name: `${name} 보유 시`, figures: [change(made), { text: amountText(worth) }, { text: krwChange(against), way: direction(Math.round(against)) }] })),
    ],
  }]
}

/** What a strategy holds, as whole shares for this much money, with why and what comes next. `given`: the amount was named in the message. */
export function sheetCard(capital: number, given: boolean, s: FollowedStrategy, usdkrw: number, now: Date): Card {
  const { items, waiting, trend, record: r } = s, rows = items.map((i) => order(i, i.weight_pct, capital, usdkrw)), spent = rows.reduce((sum, o) => sum + o.cost_krw, 0), dense = rows.length > LONG
  const { phase, urgent, trading, holds, how, next } = askedOf(s, now)
  const coming = trend ? trend.markets.flatMap(({ market, index, up }) => {
    const names = waiting.filter((i) => i.market === market).slice(0, WAITING).map((i) => i.name).join(", ")
    return names ? [`${up ? "다음에" : `${josa(INSTRUMENTS[index].name, "이/가")} ${trend.average}일선보다 높아지면`} 살 ${PLACE[market]} 종목: ${names}`] : []
  }) : [`다음 순위: ${waiting.slice(0, WAITING).map((i) => `${i.rank}위 ${i.name}`).join(", ")}`]
  return {
    title: s.name, sub: `투자금 ${amountText(capital)}으로 살 종목과 수량`,
    caption: [`${s.name}, 투자금 ${amountText(capital)}`, ...urgentIn(urgent), ...(given ? [] : [`다른 금액은 /${s.key} 3000만처럼 적어 주세요.`])],
    blocks: [
      ...urgent,
      ...(trading || phase === "overdue" ? [] : [{ kind: "text" as const, tone: "strong" as const, lines: ["지금은 사고팔 것이 없습니다."] }]),
      { kind: "text", lines: [...(dense ? [] : [...(trend && holds ? [holds] : []), ...how]), ...(next ? [next] : [])] },
      ...groupsOf(rows).map((group): Block => ({
        kind: "table", dense, title: `${group.name} ${weightText(group.weight)}`, heads: ["종목", "수량", "비중", ...(dense ? [] : ["종가"])],
        rows: group.items.map((o) => ({
          name: o.name, note: [o.rs !== null && (trend ? `RS ${o.rs}` : o.rank && `지금 ${o.rank}위`), reasonOf(o), thin(o) && "거래가 적어 나눠 매수"].filter(Boolean).join(", "),
          figures: [{ text: o.shares ? `${num(o.shares)}주` : "1주 미만", note: o.shares ? `${num(o.cost_krw)}원` : undefined }, { text: weightText(o.weight_pct) }, ...(dense ? [] : [{ text: price(o.price, o.market) }])],
        })),
      })),
      { kind: "text", tone: "strong", lines: [`매수 금액 ${num(spent)}원, 남는 금액 ${num(capital - spent)}원`] },
      ...costBlock(s, capital),
      { kind: "text", tone: "quiet", lines: [
        `${countsText(dueOf(s.trades, now).length > 0, phase)} ${date(s.as_of)} 종가로 셌고 손절가는 없습니다.`,
        ...(r.scored < FEWEST ? [] : [`${date(r.since)}부터 편입한 ${r.scored}종목의 평균 수익률 ${pct(r.avg_return_pct)}, 벤치마크 ${pct(r.avg_index_pct)}`]),
        ...(waiting.length ? coming : [UNRANKED]),
        ...(trend && !dense && items.some((i) => i.rs !== null) ? [RS_TEXT] : []),
      ] },
    ],
  }
}

/** For words after a command that are no amount: counting for another one would be a wrong answer. */
export const unreadText = (command: string) => `금액을 읽지 못했습니다. ${LIMITS}로 적어 주세요. 예: ${command} 3000만`

const lastText = (s: FollowedStrategy) => `마지막 보유: ${s.items.map((i) => `${i.name} ${weightText(i.weight_pct)}`).join(", ")}`
/** Once the updates have ended, what was held last, without share counts: nobody should trade on it. */
export const endedText = (s: FollowedStrategy) => [`[${s.name}]`, endingText(s), lastText(s)].join("\n")
