import type { FollowedStrategy } from "@/lib/data"
import type { History } from "@/lib/prices/contract"
import type { Market, Purchase, Share } from "@/lib/schemas"
import type { SharePage } from "@/lib/share-page"

import { lookOf } from "../../components/strategy/lines.ts"
import { atOrBefore, average, barOf, isoOf, join, unitFor } from "../bars.ts"
import type { Quotes } from "../book.ts"
import { dayOf, targetLine } from "../calls.ts"
import { date, direction, num, pct, price, rounded } from "../format.ts"
import { josa } from "../josa.ts"
import { dayOf as sessionOf, momentText, stampOf } from "../moments.ts"
import { INSTRUMENTS, type InstrumentKey } from "../prices/instruments.ts"
import { RANGES, type RangeKey } from "../ranges.ts"
import { MARKET_NAME, RS_TEXT, STAGE_NAME } from "../rotation.ts"
import { findShares, type Index } from "../search.ts"
import { dayBy, entryOf, entryText, fundOf, upToNow, type Levels } from "../signals.ts"
import { amountText, DEFAULT_CAPITAL, order, thin, weightText } from "../sizing.ts"
import { phaseOf, standingOf, standingText } from "../todo.ts"
import { change, urgentIn, type Block, type Card, type Chart, type Figure } from "./card.ts"

const MOST = 8 // names to choose from
const LISTED = 3 // reports
const MONTH = 21, YEAR = 252, OLD = 5 * 86_400

/** What a message asks about. `choices`: the words fit several. `code`: no share of this site, but the price source may know it. */
type Sought = { kind: "share"; ticker: string } | { kind: "index"; key: InstrumentKey } | { kind: "choices"; shares: Share[]; more: number } | { kind: "code"; code: string } | null

const ALSO: [InstrumentKey, RegExp][] = [
  ["KOSPI", /^(코스피지수|kospi)$/], ["KOSDAQ", /^(코스닥지수|kosdaq)$/], ["KODEX200", /^(코스피|kospi)200$/], ["KODEX150", /^(코스닥|kosdaq)150$/],
  ["SP500", /^(sp|에스앤피)500$/], ["NASDAQ100", /^(나스닥(지수)?|nasdaq(100)?)$/], ["USDKRW", /^(환율|달러|원달러|달러환율|원달러환율)$/],
]
const plain = (text: string) => text.toLowerCase().replace(/[\s&/]/g, "")

export function seek(index: Index, query: string): Sought {
  const typed = plain(query), key = (Object.keys(INSTRUMENTS) as InstrumentKey[]).find((k) => plain(INSTRUMENTS[k].name) === typed) ?? ALSO.find(([, words]) => words.test(typed))?.[0]
  if (key) return { kind: "index", key }
  const { shares, fit } = findShares(index, query)
  if (fit === 0 || shares.length === 1) return { kind: "share", ticker: shares[0]!.ticker }
  if (/^([a-z]{2,5}|\d{6})$/i.test(typed) && !shares.some((s) => s.ticker.toLowerCase().startsWith(typed))) return { kind: "code", code: typed.toUpperCase() }
  return shares.length ? { kind: "choices", shares: shares.slice(0, MOST), more: shares.length - MOST } : null
}

const FILLER = /(?<=\S) (분석|차트|주가|시세|가격|현재가|목표가|리포트|전망|어때|얼마|보여|알려|해줘)\S*/g
/** "삼성전자 5년": the range named last, and the words without it. What people add, as in "삼성전자 차트 보여줘", is no part of a name. */
export function rangeOf(query: string): { words: string; range: RangeKey } {
  const words = query.replace(FILLER, "").split(" "), named = RANGES.find((r) => r.label === words.at(-1) && r.key !== "ALL")
  return named ? { words: words.slice(0, -1).join(" "), range: named.key } : { words: words.join(" "), range: "1Y" }
}
export const labelOf = (range: RangeKey) => RANGES.find((r) => r.key === range)!.label
/** From when prices are asked for: the 200-day average has to be there on the first day shown. */
export const sinceOf = (range: RangeKey, now: Date) => new Date(now.getTime() - (Math.max(RANGES.find((r) => r.key === range)!.days, 366) + 300) * 86_400_000)

const priceOf = (value: number, market: Market, index: boolean) => (index ? num(value, 2) : price(value, market))

/** The price now, at the right of the name. The won is traded around the clock: its rate has a time and no close. */
function asideOf({ ticker, price: value, previous, at }: History, market: Market, index: boolean, now: Date): Card["aside"] {
  const moved = previous ? value - previous : null, digits = index || market === "US" ? 2 : 0
  return {
    figure: { text: priceOf(value, market, index) },
    lines: [
      ...(moved === null ? [] : [{ text: `${moved > 0 ? "+" : moved < 0 ? "-" : ""}${num(Math.abs(moved), digits)} (${pct((moved / previous!) * 100, 2)})`, way: direction(rounded(moved, digits)) }]),
      { text: now.getTime() / 1000 - at > OLD ? `${date(sessionOf(market, at))} 마지막 거래` : ticker === "USDKRW" ? momentText(at) : stampOf(market, at, now).text },
    ],
  }
}

/** "모더나 $250.86, +5.12 (+2.08%)" */
const headline = (title: string, aside: Card["aside"]) => [[title, aside?.figure.text].filter(Boolean).join(" "), aside?.lines.find((line) => line.way)?.text].filter(Boolean).join(", ")

type Stand = { fifty: number | null; twoHundred: number | null; high: number; back: (sessions: number) => number | null }
/** How far the price is, in %, from its averages, its highest of a year and where it stood so many sessions ago. */
function standOf({ close, high }: History): Stand {
  const last = close.at(-1)!, from = (value: number | null | undefined) => (value ? (last / value - 1) * 100 : null)
  return { fifty: from(average(close, 50).at(-1)), twoHundred: from(average(close, 200).at(-1)), high: from(Math.max(...high.slice(-YEAR)))!, back: (n) => from(close.at(-1 - n)) }
}

/** The trend in a sentence, from the two averages everyone looks at. */
export function trendText({ fifty, twoHundred }: Pick<Stand, "fifty" | "twoHundred">): string {
  if (fifty === null) return "상장한 지 얼마 되지 않아 50일선이 아직 없습니다."
  if (twoHundred === null) return `주가가 50일선보다 ${fifty >= 0 ? "높습니다" : "낮습니다"}. 200일선은 아직 없습니다.`
  if (fifty >= 0) return twoHundred >= 0 ? "주가가 50일선과 200일선보다 높아 오르는 흐름입니다." : "내리던 주가가 최근 반등해 50일선보다 높지만 200일선보다는 낮습니다."
  return twoHundred >= 0 ? "오르던 주가가 최근 쉬어 200일선보다 높지만 50일선보다는 낮습니다." : "주가가 50일선과 200일선보다 낮아 내리는 흐름입니다."
}
const strengthText = (rs: number) => (rs >= 90 ? "매우 강합니다" : rs >= 70 ? "강합니다" : rs >= 30 ? "중간쯤입니다" : rs >= 10 ? "약합니다" : "매우 약합니다")

const PLOT = 880 // px of the picture that the candles share

type Entered = { day: string; name: string; color: string }
/** The candles of a range with both averages, the clubs' reports and the days the share came into the strategies' portfolios. */
function chartOf(past: History, market: Market, range: RangeKey, reports: SharePage["reports"], entries: Entered[], write: (value: number) => string): Chart {
  const end = past.day.length - 1, from = atOrBefore(past.day, past.day[end]! - RANGES.find((r) => r.key === range)!.days) + 1
  const all = join(past, unitFor(end - from + 1, PLOT)), first = barOf(all, from), bars = <T>(column: T[]) => column.slice(first), at = (index: number) => barOf(all, index) - first
  const lines = [{ n: 50, color: "--foreground" }, { n: 200, color: "--chart-muted" }].map(({ n, color }) => {
    const values = average(past.close, n)
    return { name: `${n}일선`, color, values: bars(all.end).map((i) => values[i]!), last: { text: values[end] == null ? "없음" : write(values[end]) } }
  })
  const inView = reports.flatMap((r) => { const day = dayOf(past, r.date); return day >= from ? [{ ...r, day }] : [] }).sort((a, b) => a.day - b.day)
  const targets = inView.flatMap((r) => { const line = targetLine(r, past, market); return line ? [{ price: line.price, from: at(line.from), to: at(line.to) }] : [] })
  const [high, low] = [Math.max(...past.high.slice(from)), Math.min(...past.low.slice(from))], title = `최근 ${labelOf(range)}`, now = past.close[end]!
  return {
    title: title + { day: "", week: " (주봉)", month: " (월봉)" }[all.unit], dates: bars(all.end).map((i) => isoOf(past.day[i]!)), lines, write: num,
    candles: { open: bars(all.open), high: bars(all.high), low: bars(all.low), close: bars(all.close), now: num(now, now < 1000 && now % 1 ? 2 : 0) },
    reports: inView.map((r) => ({ at: at(r.day), name: `${r.club_label}${r.stance === "sell" ? " 매도" : ""}` })), targets,
    entries: entries.flatMap(({ day, name, color }) => { const index = dayOf(past, day); return index >= from ? [{ at: at(index), name, color }] : [] }),
    words: `${title}${range === "3M" || range === "1Y" ? "" : ` ${pct((now / past.close[from]! - 1) * 100)},`} 최고 ${write(high)}, 최저 ${write(low)}. ${lines.map((l) => `${l.name} ${l.last.text}`).join(", ")}`,
  }
}

const YEAR_HIGH = "52주 최고가 대비"
/** Counted from the price now, in sessions as the published ones are. */
const returnsOf = (stand: Stand) => [{ label: "1개월", ...change(stand.back(MONTH)) }, { label: "3개월", ...change(stand.back(3 * MONTH)) }, { label: "1년", ...change(stand.back(YEAR)) }, { label: YEAR_HIGH, ...change(stand.high) }]
const distances = (stand: Stand) => [{ label: "50일선 대비", ...change(stand.fifty) }, { label: "200일선 대비", ...change(stand.twoHundred) }]

/** One that is known by its prices alone: an index, or a code that the site has no page for. */
export function priceCard({ title, sub, market, index }: { title: string; sub: string; market: Market; index: boolean }, past: History, range: RangeKey, notes: string[], now: Date): Card {
  const stand = standOf(past), aside = asideOf(past, market, index, now), trend = trendText(stand).replace("주가가", josa(index ? sub : "주가", "이/가"))
  return {
    title, sub, aside, caption: [headline(title, aside), trend, ...notes],
    blocks: [
      { kind: "text", tone: "strong", lines: [trend] }, ...(notes.length ? [{ kind: "text" as const, lines: notes }] : []),
      { kind: "chart", chart: chartOf(past, market, range, [], [], (value) => priceOf(value, market, index)) },
      { kind: "facts", facts: returnsOf(stand) },
      { kind: "facts", facts: distances(stand) },
    ],
  }
}

export type Asked = {
  range: RangeKey; /** The money to count shares for, if a sum was named. */ capital: number | null; strategies: FollowedStrategy[]; levels: Levels; now: Date
  /** The latest of the share itself, of the index it is compared with, and of the won. */
  quotes: Quotes
}

type Held = { strategy: FollowedStrategy; entry: Purchase; text: string }
/** The strategies whose portfolio the share has come into, with what it has made there up to now. */
const heldBy = (ticker: string, { strategies, quotes, levels, now }: Asked): Held[] => strategies.flatMap((strategy) => {
  const item = phaseOf(strategy, now) === "ended" ? undefined : strategy.items.find((i) => i.ticker === ticker), came = item && entryOf(item), entry = came && upToNow(came, quotes, levels), text = entry && entryText(entry, strategy)
  return text ? [{ strategy, entry, text: `${strategy.short}: ${text}` }] : []
})
const heldBlock = ({ strategy: { short, as_of, record }, entry: p }: Held): Block => ({ kind: "facts", facts: [
  { label: `${short} 편입일`, text: dayBy(p.entry_date!, as_of), note: record.since && p.day < record.since ? "백테스트" : undefined }, { label: "편입가", text: price(p.price, p.market) },
  { label: "현재 수익률", ...change(p.return_pct), note: "원화 기준" }, { label: "벤치마크", ...change(p.index_pct), note: fundOf(p.index) },
] })

/** What each strategy does with the share, and with which count. */
function strategiesBlock({ share, fund }: SharePage, stand: Stand | null, { capital, strategies, levels, now }: Asked): Block[] {
  const lines = strategies.flatMap((s) => {
    const at = standingOf(s, share.ticker), ended = phaseOf(s, now) === "ended"
    if (at?.state === "held" || at?.state === "buy") {
      const money = capital ?? DEFAULT_CAPITAL, o = order(at.item, at.item.weight_pct, money, levels.usdkrw), weight = weightText(o.weight_pct)
      return [ended ? `${date(s.as_of)}까지 ${s.name} 전략이 보유한 종목입니다. 비중은 ${weight}였습니다.`
        : `${standingText(s, at, now)} 비중 ${weight}, ${amountText(money)}이면 ${num(o.shares)}주입니다.${thin(o) ? " 거래가 적으니 나눠서 사세요." : ""}`]
    }
    return at && !ended ? [standingText(s, at, now)] : []
  })
  if (lines.length) return [{ kind: "todo", lines }]
  const fits = stand && stand.fifty !== null && stand.fifty > 0 && stand.high >= -15
  return fund || !share.symbol ? [] : [{ kind: "text", lines: ["두 전략이 보유하거나 사려는 종목이 아닙니다.", ...(stand ? [`듀얼 모멘텀의 가격 조건(50일선보다 높고 52주 최고가의 85% 이상)에는 ${fits ? "맞습니다" : "맞지 않습니다"}.`] : [])] }]
}

function reportsBlock({ share, reports }: SharePage): Block[] {
  const scored = reports.filter((r) => r.target_hit != null)
  if (!reports.length) return []
  return [{
    kind: "table", title: `학회 리포트 ${reports.length}건${scored.length ? `, 목표가가 있는 ${scored.length}건 중 ${scored.filter((r) => r.target_hit).length}건 도달` : ""}`,
    heads: ["발간일", "목표가", "발간 후 수익률"],
    rows: reports.slice(0, LISTED).map((r) => ({
      name: `${date(r.date)} ${r.club_label}${r.stance === "sell" ? " 매도 의견" : ""}`,
      figures: [r.target == null ? { text: "없음" } : { text: price(r.target, share.market), note: r.target_hit == null ? undefined : r.target_hit ? "도달" : "미도달" }, change(r.return_pct)],
    })),
  }]
}

/** One share: its price over time, how strong it is, where it stands in its market, and what the strategies and the clubs make of it. */
export function shareCard(page: SharePage, past: History | null, asked: Asked): Card {
  const { share, stock, industry, places, fund, close } = page, { market } = share, stand = past && standOf(past), ranked = fund?.ranked
  const rank = stock ?? ranked, write = (value: number) => price(value, market)
  const returns: (Figure & { label: string })[] = stand ? returnsOf(stand) : [
    { label: "1개월", ...change(rank?.return_1m) }, { label: "3개월", ...change(rank?.return_3m) }, { label: "1년", ...change(rank?.return_12m) }, ...(stock ? [{ label: YEAR_HIGH, ...change(stock.from_high) }] : []),
  ]
  const strength: (Figure & { label: string })[] = [
    ...(rank ? [{ label: "RS (1~99)", text: `${rank.rs}`, note: stock ? `한 달 전 ${stock.rs_month_ago ?? "–"}` : `업종 ETF ${fund!.of}개 중 ${ranked!.rank}위` }] : []),
    ...(industry ? [{ label: "업종 흐름", text: STAGE_NAME[industry.stage], note: `업종 RS ${num(industry.rs)}, 한 달 전 ${num(industry.rs_month_ago)}` }] : []),
    ...(stand ? distances(stand) : []),
  ]
  const held = heldBy(share.ticker, asked), entries = held.map(({ strategy: s, entry }): Entered => ({ day: entry.entry_date!, name: `편입 ${dayBy(entry.entry_date!, s.as_of)}`, color: lookOf(s).color }))
  const aside = past ? asideOf(past, market, false, asked.now) : close ? { figure: { text: write(close.price) }, lines: [{ text: `${date(close.day)} 종가` }] } : undefined, followed = strategiesBlock(page, stand, asked)
  const lines = [...(stand ? [trendText(stand)] : []), ...(stock ? [`RS ${stock.rs}로 ${MARKET_NAME[market]} 종목 중 ${strengthText(stock.rs)}.`] : [])]
  return {
    title: page.title, sub: [page.title !== share.ticker && share.ticker, fund ? [fund.holds, "ETF"].filter(Boolean).join(" ") : share.industry && `${share.industry} 업종`, page.venue].filter(Boolean).join(", "),
    aside, caption: [headline(page.title, aside), ...lines, ...urgentIn(followed), ...held.map((h) => h.text)],
    blocks: [
      ...(lines.length ? [{ kind: "text" as const, tone: "strong" as const, lines }] : []),
      past ? { kind: "chart", chart: chartOf(past, market, asked.range, page.reports, entries, write) } : { kind: "text", lines: [share.symbol ? "지금은 시세를 받지 못해 차트를 그리지 못했습니다." : "상장폐지나 합병으로 거래가 끝나 주가가 없습니다."] },
      ...(rank || stand ? [{ kind: "facts" as const, facts: returns }] : []),
      ...(strength.length ? [{ kind: "facts" as const, facts: strength }] : []),
      ...(places.length ? [{ kind: "facts" as const, inline: true, facts: places.map(({ label, text }) => ({ label, text: text.join("") })) }] : []),
      ...followed,
      ...held.map(heldBlock),
      ...reportsBlock(page),
      ...(stock ? [{ kind: "text" as const, tone: "quiet" as const, lines: [RS_TEXT] }] : []),
    ],
  }
}
