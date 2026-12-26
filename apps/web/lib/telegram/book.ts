import type { FollowedStrategy } from "@/lib/data"
import type { IdeaItem, Nav, Purchase } from "@/lib/schemas"

import { lookOf } from "../../components/strategy/lines.ts"
import { bookNow, type Quotes } from "../book.ts"
import { date, pct, price } from "../format.ts"
import { monthDay, stampOf } from "../moments.ts"
import { byYear } from "../performance.ts"
import { INSTRUMENTS } from "../prices/instruments.ts"
import { fallsFrom, startIn } from "../ranges.ts"
import { dayBy, earlyText, entryOf, fundOf, upToNow, winsOf, type Levels } from "../signals.ts"
import { groupsOf, holdsText, reasonOf, weightText, type Group } from "../sizing.ts"
import { change, LONG, type Block, type Card, type Figure, type Row } from "./card.ts"
import { askedOf } from "./orders.ts"

const LISTED = 5, YEAR = 366 // shares that leave or have left

/** What a share has made, over its benchmark. */
const returned = (p: Purchase | null): Figure => (p?.return_pct == null ? { text: "–" } : { ...change(p.return_pct), note: `${fundOf(p.index)} ${pct(p.index_pct)}` })

/** When a share came in, and at which price. */
const cameIn = (p: Purchase | null, asOf: string): Figure => ({ text: price(p?.price, p?.market ?? null), note: !p ? undefined : p.entry_date ? dayBy(p.entry_date, asOf) : "편입 예정" })

/** One group of the holdings, each share with what it has made since it came in, up to the price now. */
function heldBlock({ name, weight, items, key }: Group<IdeaItem>, s: FollowedStrategy, quotes: Quotes, levels: Levels, dense: boolean): Block {
  const rows = items.map((item) => { const entry = entryOf(item); return { item, entry: entry && upToNow(entry, quotes, levels) } }), entered = rows.some((r) => r.entry?.entry_date)
  return {
    kind: "table", dense, title: `${name} ${weightText(weight)}${key === "FUNDS" ? "" : `, ${items.length}종목`}`,
    heads: ["종목", "비중", ...(dense || !entered ? [] : ["편입가"]), ...(dense ? [] : ["현재가"]), ...(entered ? ["현재 수익률"] : ["하루"])],
    rows: rows.map(({ item: i, entry }): Row => {
      const quote = quotes[i.ticker], day = quote?.previous ? (quote.price / quote.previous - 1) * 100 : null
      const now: Figure = { text: price(quote?.price ?? i.price, i.market), note: entered && day !== null ? `하루 ${pct(day)}` : undefined }
      return {
        name: i.name, note: i.rs === null ? reasonOf(i) : s.trend ? `RS ${i.rs}` : i.rank ? `지금 ${i.rank}위` : undefined,
        figures: [{ text: weightText(i.weight_pct) }, ...(dense || !entered ? [] : [cameIn(entry, s.as_of)]), ...(dense ? [] : [now]), entered ? returned(entry) : change(day)],
      }
    }),
  }
}

/** Shares that leave the portfolio at the next open, or that have left it, with what came of them. */
function goneBlock(title: string, last: string, made: string, rows: Purchase[], asOf: string): Block[] {
  if (!rows.length) return []
  return [{
    kind: "table", title: rows.length > LISTED ? `${title} (${rows.length}종목 중 ${LISTED}종목)` : title, heads: ["종목", "편입가", last, made],
    rows: rows.slice(0, LISTED).map((p) => ({ name: p.name, figures: [cameIn(p, asOf), { text: price(p.last, p.market), note: p.exit_date ? dayBy(p.exit_date, asOf) : undefined }, returned(p)] })),
  }]
}

/** What the strategy has made since the first of what it holds now came in, beside its benchmarks. */
function earnedBlock({ signal, as_of }: FollowedStrategy): Block[] {
  if (!signal) return []
  const [first] = signal.indexes, ahead = first!.return_pct === null ? null : signal.return_pct - first!.return_pct
  return [{ kind: "facts", facts: [
    { label: "누적 수익률", ...change(signal.return_pct), note: `${dayBy(signal.entry_date, as_of)} 편입 이후` },
    ...signal.indexes.map(({ key, return_pct }) => ({ label: fundOf(key), ...change(return_pct), note: "벤치마크" })),
    ...(ahead === null ? [] : [{ label: "초과 수익률", ...change(ahead), text: `${pct(ahead)}p`, note: `${fundOf(first!.key)} 대비` }]),
  ] }]
}

/** The latest prices the holdings are told at: "국내 12.24 종가, 미국 12.24 종가". */
function stampsOf(items: IdeaItem[], quotes: Quotes, now: Date): string {
  const newest = (["KR", "US"] as const).flatMap((market) => {
    const at = Math.max(...items.filter((i) => i.market === market).map((i) => quotes[i.ticker]?.at ?? 0))
    return at > 0 ? [stampOf(market, at, now).text] : []
  })
  return newest.join(", ")
}

/** What the shares sold within a year have brought, for all strategies in one picture. Null when none was. */
export function soldCard(strategies: FollowedStrategy[]): Card | null {
  const told = strategies.filter((s) => s.sold.scored > 0).map((s) => ({ ...s, wins: winsOf(s.sold) }))
  if (!told.length) return null
  return {
    title: "최근 1년 편출 종목", sub: "편입일부터 편출일까지의 실현 수익률",
    caption: ["최근 1년 편출 종목", ...told.map(({ name, sold, wins }) => `${name}: 승률 ${wins.rate}(${wins.of}), 평균 실현 수익률 ${pct(sold.avg_return_pct)}, 벤치마크 평균 ${pct(sold.avg_index_pct)}`)],
    blocks: [
      ...told.flatMap(({ name, sold, wins, as_of }): Block[] => [
        { kind: "part", title: name },
        { kind: "facts", facts: [
          { label: "평균 실현 수익률", ...change(sold.avg_return_pct), note: `편출 ${wins.count}종목` },
          { label: "벤치마크 평균", ...change(sold.avg_index_pct), note: "같은 기간 지수 ETF" }, { label: "승률", text: wins.rate, note: wins.of },
        ] },
        ...goneBlock("", "편출가", "실현 수익률", sold.picks.slice(0, LISTED), as_of),
      ]),
      { kind: "text", tone: "quiet", lines: [
        `전략마다 최근에 편출한 ${LISTED}종목까지 표시합니다. 수익률은 환율과 거래비용을 반영한 원화 기준입니다.`,
        ...new Set(told.flatMap((s) => earlyText([s.sold.day], s.record.since ?? s.as_of) ?? [])),
      ] },
    ],
  }
}

/** What a strategy holds now, what each share has made, and how the whole has done beside its index. Many holdings take a picture of their own. */
export function bookCards(s: FollowedStrategy, nav: Nav, quotes: Quotes, levels: Levels, now: Date): Card[] {
  const line = (key: string) => nav.lines.find((l) => l.key === key)!.values, own = line(s.key), index = line(s.index), indexName = INSTRUMENTS[s.index].name
  const moved = bookNow(s.items, quotes, levels.usdkrw), { phase, urgent, trading, earned, next } = askedOf(s, now), today = moved && phase !== "ended" ? change(moved.today, 2) : null
  const last = nav.dates.length - 1, year = nav.as_of.slice(0, 4), since = (values: number[], days: number) => (values[last]! / values[startIn(nav.dates, days)]! - 1) * 100
  const fact = (label: string, of: (values: number[]) => number) => ({ label, ...change(of(own)), note: `${indexName} ${pct(of(index))}` })
  const from = startIn(nav.dates, YEAR), beside = (values: number[]) => values.slice(from).map((v) => (v / values[from]! - 1) * 100)
  const lines = [{ key: s.key, name: s.short, values: own }, { key: s.index, name: indexName, values: index }].map(({ key, name, values }) => {
    const { color, dash } = lookOf({ key }), drawn = beside(values)
    return { name, color, dashed: dash !== undefined, values: drawn, last: change(drawn.at(-1)) }
  })
  const words = `최근 1년 수익률: ${lines.map((l) => `${l.name} ${l.last.text}`).join(", ")}`, chart: Block = { kind: "chart", chart: { title: "최근 1년", dates: nav.dates.slice(from), lines, write: (value) => pct(value, 0), words } }
  const facts: Block = { kind: "facts", facts: [
    ...(s.track ? [{ label: `${monthDay(s.track.since)} 공개 후`, ...change(s.track.values.at(-1)), note: `${indexName} ${pct(s.track.indexes.find((i) => i.key === s.index)?.values.at(-1))}` }] : []),
    fact("1개월", (v) => since(v, 31)), fact("3개월", (v) => since(v, 92)), fact("올해", (v) => byYear(nav.dates, v)[year]!), fact("최고점 대비", (v) => fallsFrom(v, 0)[last]!),
  ] }
  const dense = s.items.length > LONG, held = groupsOf(s.items).map((group) => heldBlock(group, s, quotes, levels, dense)), leaving = goneBlock("편출 예정 종목", "현재가", "현재 수익률", s.leaving.map((p) => upToNow(p, quotes, levels)), s.as_of)
  const early = earlyText([nav.dates[from], ...s.items.map((i) => i.signal?.day)], s.record.since ?? s.as_of) // the chart begins a year ago
  const notes: Block = { kind: "text", tone: "quiet", lines: [
    ...(moved ? [] : [`지금 시세를 받지 못해 ${date(s.as_of)} 종가로 적었습니다.`]), ...(next ? [next] : []),
    `수익률은 환율과 거래비용을 반영한 원화 기준이고, 종목별 현재 수익률을 뺀 나머지는 ${date(nav.as_of)} 종가까지입니다.`,
    ...(early ? [early] : []),
  ] }
  const name = phase === "ended" ? "마지막 포트폴리오" : "현재 포트폴리오"
  const card: Card = {
    title: s.name, sub: trading ? `${name} (매매 후 보유할 종목)` : name,
    ...(today ? { aside: { figure: today, lines: [{ text: trading ? "보유할 종목의 하루 수익률" : "하루 수익률" }, { text: stampsOf(s.items, quotes, now) }] } } : {}),
    caption: [`${s.name} ${name}`, ...(today ? [`하루 수익률 ${today.text}`] : []), `${trading ? "매매 후 보유" : "보유"}: ${s.trend ? holdsText(s.items) : s.items.map((i) => i.name).join(", ")}`, ...(earned ? [earned] : [])],
    blocks: [...urgent, facts, ...(dense ? [] : [chart]), ...earnedBlock(s), ...held, ...(dense ? [] : leaving), notes],
  }
  return dense ? [card, { title: s.name, sub: `최근 1년 수익률${leaving.length ? "과 편출 예정 종목" : ""}`, caption: [s.name, words], blocks: [chart, ...leaving] }] : [card]
}
