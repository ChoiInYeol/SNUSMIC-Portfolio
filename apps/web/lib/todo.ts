import type { Followed, IdeaItem, IndexState, Market, Trade } from "@/lib/schemas"

import { pct } from "./format.ts"
import { leaning } from "./gap.ts"
import { josa } from "./josa.ts"
import { dayText, dayWord, endedAt, eveningOf, isOver, lateAt, midnight, monthDay, openWord, outBy, PLACE } from "./moments.ts"
import { INSTRUMENTS } from "./prices/instruments.ts"
import { closing, opening } from "./prices/session.ts"
import { TOP3 } from "./strategies.ts"

/**
 * What a followed strategy asks for at a moment, in the words that the pages and the bot share. `at` is the moment and `now`
 * the exact time for 오늘 and 내일, or null in a page that was built hours before (components/live/stages.tsx).
 */
type Asking = { market: Market } & Pick<Followed, "as_of" | "next" | "trades">

/** What is still to be sold and bought: a trade is over with the session it was meant for. */
export const dueOf = (trades: Trade[], at: Date) => trades.filter((t) => !isOver(t.market, t.day, at))
/** The same in words, for each market with the time it opens. */
export const todoOf = (trades: Trade[], at: Date, now: Date | null) =>
  dueOf(trades, at).map(({ market, day, lines }) => {
    const when = `${openWord(market, day, now)}에`, ahead = at.getTime() < opening(market, day)
    return { when: ahead ? `${PLACE[market]} ${when} 시가로 사고팝니다.` : `${PLACE[market]} 시장이 ${when} 열렸습니다.`, lines }
  })

/**
 * Where a strategy is between two decisions. `overdue`: the evening has passed on which the next one should have come, so there may
 * be a trade that is not known here. `late`: a close is missing, but none that decides. `lacking`: the deciding day has been, and
 * data for it had not come in. `tonight`: the next one comes this evening.
 */
export type Phase = "ahead" | "tonight" | "lacking" | "late" | "overdue" | "ended"
export function phaseOf(s: Asking, at: Date): Phase {
  const now = at.getTime(), evening = eveningOf(s.market, s.next)
  if (now >= endedAt(s)) return "ended"
  if (now >= lateAt(s)) return now >= outBy(evening) ? "overdue" : "late"
  return s.next <= s.as_of ? "lacking" : now >= midnight(evening) ? "tonight" : "ahead"
}
/** For a page that is built once, the moments (ms) from which it would be wrong: a trade is over, or an update has not come. */
export const closingsOf = (trades: Trade[]) => trades.map((t) => closing(t.market, t.day))
export const turnsOf = (s: Asking) => [...closingsOf(s.trades), lateAt(s), outBy(eveningOf(s.market, s.next)), endedAt(s)]

/** What a reader has to be warned of; null while all is as it should be. */
export function warningOf({ as_of, next }: Asking, phase: Phase): string | null {
  const seen = `지금 보이는 것은 ${monthDay(as_of)} 종가까지의 내용입니다.`
  if (phase === "overdue") return `${dayText(next)} 리밸런싱 결과가 아직 올라오지 않았습니다. 사고팔 종목이 있을 수 있습니다. ${seen}`
  if (phase === "late") return `갱신이 늦어지고 있습니다. ${seen}`
  return phase === "lacking" ? `${dayText(next)} 리밸런싱에 필요한 자료가 아직 다 들어오지 않아 보유 종목을 그대로 둡니다. 자료가 들어온 날 저녁에 리밸런싱합니다.` : null
}
/** When it decides next and when the reader hears of it; null where the warning says it. */
export function decidesText({ market, next }: Asking, phase: Phase, now: Date | null): string | null {
  if (phase === "overdue" || phase === "lacking") return null
  const evening = eveningOf(market, next), word = dayWord(evening, now)
  return `다음 리밸런싱일: ${dayText(next)}, 결과는 ${word === dayText(next) ? "그날" : word} 저녁`
}

/** What the share counts beside it are for. */
export const countsText = (trading: boolean, phase: Phase) =>
  trading ? "수량은 보유할 전체 수량입니다. 이미 가진 수량과 다른 만큼만 사고파세요."
    : phase === "overdue" ? "리밸런싱 결과가 올라오면 종목과 수량이 바뀔 수 있습니다." : "수량은 지금 시작할 때 살 수량입니다. 이미 보유하고 있으면 그대로 두세요."

/** While the data for the ranks is missing the writer leaves `waiting` empty: nothing may then be said of what comes next, or of a held share's place. */
export const UNRANKED = "순위를 계산할 자료가 아직 들어오지 않아 다음에 살 종목을 알 수 없습니다."
/** For a strategy that goes by rank: the held shares that would be sold if it decided today. */
export function slippedText({ items, waiting, trend }: { items: { name: string; rank: number | null }[]; waiting: unknown[]; trend: Followed["trend"] }): string | null {
  const out = trend || !waiting.length ? [] : items.filter((i) => i.rank === null || i.rank > TOP3.stays)
  return out.length ? `지금 ${TOP3.stays}위 밖에 있는 종목: ${out.map((i) => `${i.name}(${i.rank ? `${i.rank}위` : "순위 없음"})`).join(", ")}. 리밸런싱일에도 그러면 팝니다.` : null
}

/**
 * What an index's place against its average means for the shares of its country. In three pieces, so that a page can set
 * the gap apart. `held`: some of these shares are held now.
 */
export function marketText({ market, index }: Pick<IndexState, "market" | "index">, gap: number, average: number, held: boolean): [string, string, string] {
  const name = josa(INSTRUMENTS[index].name, "이/가"), shares = `${PLACE[market]} 종목`, side = leaning(gap), by = pct(Math.abs(gap), 1, false)
  if (!side) return [`${name} ${average}일선과 `, "거의 같습니다.", ` 리밸런싱일 종가가 ${average}일선보다 높아야 ${shares}을 보유합니다.`]
  const start = `${name} ${average}일선보다 `
  if (side === "up") return [start, `${by} 높아`, held ? ` ${shares}을 보유합니다.` : ` ${shares}을 살 수 있습니다.`]
  return held ? [start, `${by} 낮습니다.`, ` 리밸런싱일 종가에도 낮으면 ${shares}을 팝니다.`] : [start, `${by} 낮아`, ` ${shares}은 사지 않습니다.`]
}

/** When the shares of one country in `waiting` are bought. */
export const waitingText = ({ index, up }: Pick<IndexState, "index" | "up">, average: number) =>
  up ? "리밸런싱일에 새로 살 종목이 필요하면 순서대로 삽니다." : `리밸런싱일 종가에 ${josa(INSTRUMENTS[index].name, "이/가")} ${average}일선보다 높으면 순서대로 삽니다.`

/** What a strategy does with one share. `next`: among those it buys when a place is free; `listed`: only in its list of the strongest. */
export type Standing = { state: "sell"; item?: IdeaItem; trade: Trade } | { state: "buy"; item: IdeaItem; trade: Trade } | { state: "held" | "next" | "listed"; item: IdeaItem }
export function standingOf({ items, waiting, trend, trades }: Pick<Followed, "items" | "waiting" | "trend" | "trades">, ticker: string): Standing | null {
  const item = [...items, ...waiting].find((i) => i.ticker === ticker), sold = trades.find((t) => t.sell.includes(ticker)), bought = trades.find((t) => t.buy.includes(ticker))
  if (sold) return { state: "sell", item, trade: sold }
  if (!item) return null
  if (bought) return { state: "buy", item, trade: bought }
  return { state: items.includes(item) ? "held" : trend || item.rank! <= TOP3.stays ? "next" : "listed", item }
}
/** The same in a sentence or two. Of a trade it says what was decided, which stays true once the session is over. */
export function standingText({ name, trend }: { name: string; trend: Followed["trend"] }, standing: Standing, now: Date | null): string {
  const { state, item } = standing, place = !trend && item?.rank ? ` 지금 ${item.rank}위입니다.` : ""
  if (state === "buy" || state === "sell") return `${name} 전략이 ${PLACE[standing.trade.market]} ${openWord(standing.trade.market, standing.trade.day, now)} 시가에 ${state === "buy" ? "사기로" : "팔기로"} 한 종목입니다.${place}`
  if (state === "held") return `${name} 전략이 보유한 종목입니다.${place}`
  const index = trend?.markets.find((m) => m.market === standing.item.market)
  return index ? `${name} 전략의 매수 대기 종목입니다. ${waitingText(index, trend!.average)}`
    : `${name} 전략이 보유하지 않은 종목입니다.${place} 보유 종목이 ${TOP3.stays}위 밖으로 밀리면 리밸런싱일에 순위가 높은 것부터 삽니다.`
}
