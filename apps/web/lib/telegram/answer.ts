import "server-only"

import { ideasData, largest, navData, oddsLines, strategiesData, universeData, type FollowedStrategy } from "@/lib/data"
import type { History } from "@/lib/prices/contract"
import { knownOf, latest } from "@/lib/prices/latest"
import { history, UnknownSymbol } from "@/lib/prices/yahoo"
import type { IdeaItem, Purchase } from "@/lib/schemas"
import { sharePage } from "@/lib/share-page"
import { shareOf } from "@/lib/universe"

import type { Quotes } from "../book.ts"
import { SITE, stockPath } from "../links.ts"
import { INSTRUMENTS } from "../prices/instruments.ts"
import { indexOf, type Index } from "../search.ts"
import { amountText, DEFAULT_CAPITAL } from "../sizing.ts"
import { strategyPath } from "../strategies.ts"
import { dueOf, phaseOf } from "../todo.ts"
import { bookCards, soldCard } from "./book.ts"
import type { Card } from "./card.ts"
import { oddsAnswer } from "./odds.ts"
import { endedText, sheetCard, todayCard, unreadText, type Intent } from "./orders.ts"
import { labelOf, priceCard, rangeOf, seek, shareCard, sinceOf } from "./share.ts"

/** A button under a message, as Telegram wants it. What is behind one is read as if it had been typed. */
type Button = { text: string; callback_data: string } | { text: string; url: string }
export type Answer = ({ card: Card } | { text: string }) & { press?: Button[][] }

const WIDE = 24 // letters that a row of buttons has room for
const OFFERED = 12 // shares
const PERIODS = ["6개월", "1년", "5년"]

/** Shares or indices to look at, as many in a row as can be read. */
function choices(names: { name: string; ask: string }[]): Button[][] {
  const rows: Button[][] = []
  let room = 0
  for (const { name, ask } of names) {
    if (room < name.length || rows.at(-1)!.length > 2) { rows.push([]); room = WIDE }
    rows.at(-1)!.push({ text: name, callback_data: `/stock ${ask}` })
    room -= name.length + 2
  }
  return rows
}
const onSite = (path: string): Button[] => [{ text: "사이트에서 보기", url: `${SITE}${path}` }]
/** What the strategies are about to trade and what they hold, called as in their lists: what a reader is likely to look at. */
function followed(strategies: FollowedStrategy[]) {
  const held = new Map(strategies.flatMap((s) => s.items.map((i) => [i.ticker, i.name]))), traded = strategies.flatMap((s) => s.trades.flatMap((t) => [...t.buy, ...t.sell]))
  return [...new Set([...traded, ...held.keys()])].slice(0, OFFERED).map((ticker) => ({ name: held.get(ticker) ?? shareOf(ticker)?.name ?? ticker, ask: ticker }))
}

/** Prices as of now, or none: an answer says what it can without them. */
async function pricesNow(keys: string[]): Promise<Quotes> {
  try { return await latest(knownOf(keys)) } catch (error) { console.error("telegram quotes:", error); return {} }
}
/** `unknown`: there is no such symbol. Null when the source does not answer. */
async function pricesOf(ticker: string, symbol: string, since: Date): Promise<History | "unknown" | null> {
  try { return await history(ticker, symbol, since) } catch (error) {
    if (error instanceof UnknownSymbol) return "unknown"
    console.error(`telegram prices ${ticker}:`, error)
    return null
  }
}

/** What prices of today are needed for besides the shares: the indices they are compared with, and the won. */
const besides = (items: IdeaItem[], leaving: Purchase[] = []) => [...new Set([...items.flatMap((i) => i.signal?.index ?? []), ...leaving.map((p) => p.index)]), "USDKRW"]

async function portfolio(strategies: FollowedStrategy[], now: Date): Promise<Answer[]> {
  const held = strategies.flatMap((s) => s.items), leaving = strategies.flatMap((s) => s.leaving)
  const quotes = await pricesNow([...new Set([...held, ...leaving].map((i) => i.ticker)), ...besides(held, leaving)])
  const books: Answer[] = strategies.flatMap((s) => bookCards(s, navData, quotes, ideasData, now).map((card, i) => (i ? { card } : { card, press: [...choices(followed([s])), onSite(strategyPath(s.key))] })))
  const card = soldCard(strategies)
  return card ? [...books, { card, press: [strategies.map((s) => ({ text: `${s.short} 더 보기`, url: `${SITE}${strategyPath(s.key)}#returns` }))] }] : books
}

let index: Index | undefined
const shares = () => (index ??= indexOf(universeData.shares, { model: [], large: largest }))
const EXAMPLES = "예: 삼성전자, 005930, NVDA, 코스피"
const SILENT = "지금은 시세를 받지 못했습니다. 잠시 뒤에 다시 보내 주세요."

async function stock({ query, capital }: Intent, strategies: FollowedStrategy[], now: Date): Promise<Answer> {
  const { words, range } = rangeOf(query), sought = words ? seek(shares(), words) : null
  const again = (ask: string, period: string = labelOf(range)) => [ask, period, capital !== null && amountText(capital)].filter(Boolean).join(" ")
  const periods = (ask: string): Button[] => PERIODS.filter((label) => label !== labelOf(range)).map((label) => ({ text: `${label} 차트`, callback_data: `/stock ${again(ask, label)}` }))
  if (!words) return { text: `어느 종목을 볼까요? 종목명이나 코드를 보내 주세요.\n${EXAMPLES}`, press: choices([...followed(strategies), ...(["KOSPI", "SP500", "NASDAQ100"] as const).map((key) => ({ name: INSTRUMENTS[key].name, ask: INSTRUMENTS[key].name }))]) }
  if (!sought) return { text: `'${words}'에 맞는 종목을 찾지 못했습니다.\n${EXAMPLES}` }
  if (sought.kind === "choices") return { text: `어느 종목을 볼까요?${sought.more > 0 ? ` 맞는 종목이 ${sought.more}개 더 있습니다. 찾는 종목이 없으면 이름을 더 길게 적어 주세요.` : ""}`, press: choices(sought.shares.map((s) => ({ name: s.name, ask: again(s.ticker) }))) }
  const since = sinceOf(range, now)
  if (sought.kind === "index") {
    const { name, symbol, market } = INSTRUMENTS[sought.key], fund = symbol.endsWith(".KS"), past = await pricesOf(sought.key, symbol, since)
    const about = { title: name, sub: sought.key === "USDKRW" ? "환율" : fund ? `${symbol.slice(0, -3)}, ETF` : "지수", market, index: !fund }
    return past && past !== "unknown" ? { card: priceCard(about, past, range, [], now), press: [periods(name)] } : { text: SILENT }
  }
  if (sought.kind === "code") {
    const { code } = sought, korean = /^\d/.test(code)
    let past = await pricesOf(code, korean ? `${code}.KS` : code, since)
    if (korean && past === "unknown") past = await pricesOf(code, `${code}.KQ`, since)
    if (past === "unknown") return { text: `'${words}'에 맞는 종목을 찾지 못했습니다.\n${EXAMPLES}` }
    if (!past) return { text: SILENT }
    const about = { title: past.name ?? code, sub: `${code}, ${korean ? "국내" : "미국"}`, market: korean ? "KR" as const : "US" as const, index: false }
    return { card: priceCard(about, past, range, ["이 사이트가 다루지 않는 종목이라 시세만 보여 드립니다."], now), press: [periods(code)] }
  }
  const page = sharePage(sought.ticker)!, held = strategies.flatMap((s) => s.items.filter((i) => i.ticker === sought.ticker && i.signal))
  const [past, others] = await Promise.all([page.share.symbol ? pricesOf(sought.ticker, page.share.symbol, since) : null, held.length ? pricesNow(besides(held)) : {}]), known = past === "unknown" ? null : past
  const quotes = known ? { ...others, [sought.ticker]: { ...known, day: [] } } : {} // the return stands at the price the picture shows, or at the published close
  return { card: shareCard(page, known, { range, capital, strategies, levels: ideasData, quotes, now }), press: [...(known ? [periods(sought.ticker)] : []), onSite(stockPath(sought.ticker))] }
}

/** The answer to a question, one entry a message; null for words that ask nothing of the site. */
export async function answer(intent: Intent, now: Date): Promise<Answer[] | null> {
  const strategies = strategiesData.map((s) => ({ ...s, trades: dueOf(s.trades, now) })) // a trade is done with once its session is over
  const { command, capital, query } = intent, counted = strategies.filter((s) => command === "/buy" || command === `/${s.key}`)
  if (counted.length) {
    if (query) return [{ text: unreadText(command) }]
    return counted.map((s) => (phaseOf(s, now) === "ended" ? { text: endedText(s) } : { card: sheetCard(capital ?? DEFAULT_CAPITAL, capital !== null, s, ideasData.usdkrw, now) }))
  }
  if (command === "/today") return [{ card: todayCard(strategies, now), press: [...choices(followed(strategies.filter((s) => s.trades.length))), onSite("")] }]
  if (command === "/portfolio") return portfolio(strategies, now)
  if (command === "/stock") return [await stock(intent, strategies, now)]
  return command === "/odds" ? [{ ...oddsAnswer(query, oddsLines.lines), press: [onSite("/strategy/goal")] }] : null
}
