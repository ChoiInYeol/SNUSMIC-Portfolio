import type { FollowedStrategy } from "@/lib/data"
import type { IdeaItem, IdeaRecord, Nav } from "@/lib/schemas"

import { lookOf } from "../../components/strategy/lines.ts"
import { bookNow, type Quotes } from "../book.ts"
import { date, direction, pct, price, rounded } from "../format.ts"
import { monthDay, stampOf } from "../moments.ts"
import { byYear } from "../performance.ts"
import { INSTRUMENTS } from "../prices/instruments.ts"
import { fallsFrom, startIn } from "../ranges.ts"
import { groupsOf, holdsText, reasonOf, weightText, type Group } from "../sizing.ts"
import { LONG, type Block, type Card, type Figure, type Row } from "./card.ts"
import { askedOf } from "./orders.ts"

const SOLD = 5, YEAR = 366
/** A change in %, in its colour. */
export const change = (value: number | null | undefined, digits = 1): Figure => ({ text: pct(value, digits), way: value == null ? undefined : direction(rounded(value, digits)) })

type Pick = IdeaRecord["picks"][number]

/** What a held share has made since it was bought: the published figure, carried on from its close to the latest price. */
const sinceBought = (pick: Pick | undefined, item: IdeaItem, quotes: Quotes) =>
  pick?.return_pct == null ? null : ((1 + pick.return_pct / 100) * ((quotes[item.ticker]?.price ?? item.price) / item.price) - 1) * 100

/** One group of the holdings. Whether they have been bought is known for shares: the funds are only counted as a whole. */
function heldBlock({ name, weight, items, key }: Group<IdeaItem>, s: FollowedStrategy, quotes: Quotes, dense: boolean): Block {
  const picks = new Map(s.record.picks.filter((p) => p.status === "held").map((p) => [p.ticker, p])), bought = items.some((i) => picks.has(i.ticker)), buying = new Set(s.trades.flatMap((t) => t.buy))
  return {
    kind: "table", dense, title: `${name} ${weightText(weight)}${key === "FUNDS" ? "" : `, ${items.length}종목`}`,
    heads: ["종목", "비중", ...(dense ? [] : ["현재가"]), ...(dense && bought ? [] : ["하루"]), ...(bought ? ["산 뒤"] : [])],
    rows: items.map((i): Row => {
      const quote = quotes[i.ticker], pick = picks.get(i.ticker), day = quote?.previous ? (quote.price / quote.previous - 1) * 100 : null
      const place = i.rs === null ? reasonOf(i) : [s.trend ? `RS ${i.rs}` : i.rank && `지금 ${i.rank}위`, pick?.entry_date ? `${monthDay(pick.entry_date)} 매수` : buying.has(i.ticker) && "매수 예정"].filter(Boolean).join(", ")
      return { name: i.name, note: place, figures: [{ text: weightText(i.weight_pct) }, ...(dense ? [] : [{ text: price(quote?.price ?? i.price, i.market) }]), ...(dense && bought ? [] : [change(day)]), ...(bought ? [change(sinceBought(pick, i, quotes))] : [])] }
    }),
  }
}

/** What was sold last, and what came of it. */
function soldBlock({ record }: FollowedStrategy): Block[] {
  const sold = record.picks.filter((p) => p.status === "sold").sort((a, b) => b.exit_date!.localeCompare(a.exit_date!)).slice(0, SOLD)
  return sold.length ? [{
    kind: "table", title: "최근에 판 종목", heads: ["종목", "수익률", "같은 기간 지수"],
    rows: sold.map((p) => ({ name: p.name, note: `${date(p.entry_date)} 매수, ${date(p.exit_date)} 매도`, figures: [change(p.return_pct), change(p.index_pct)] })),
  }] : []
}

/** The latest prices the holdings are told at: "국내 12.24 종가, 미국 12.24 종가". */
function stampsOf(items: IdeaItem[], quotes: Quotes, now: Date): string {
  const newest = (["KR", "US"] as const).flatMap((market) => {
    const at = Math.max(...items.filter((i) => i.market === market).map((i) => quotes[i.ticker]?.at ?? 0))
    return at > 0 ? [stampOf(market, at, now).text] : []
  })
  return newest.join(", ")
}

/** What a strategy holds now, what each share has made, and how the whole has done beside its index. Many holdings take a picture of their own. */
export function bookCards(s: FollowedStrategy, nav: Nav, quotes: Quotes, usdkrw: number, now: Date): Card[] {
  const line = (key: string) => nav.lines.find((l) => l.key === key)!.values, own = line(s.key), index = line(s.index), indexName = INSTRUMENTS[s.index].name
  const moved = bookNow(s.items, quotes, usdkrw), { phase, urgent, trading, next } = askedOf(s, now), today = moved && phase !== "ended" ? change(moved.today, 2) : null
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
  const dense = s.items.length > LONG, held = groupsOf(s.items).map((group) => heldBlock(group, s, quotes, dense)), past = "과거 시세에 같은 규칙을 적용한 값입니다."
  const notes: Block = { kind: "text", tone: "quiet", lines: [
    ...(moved ? [] : [`지금 시세를 받지 못해 ${date(s.as_of)} 종가로 적었습니다.`]), ...(next ? [next] : []),
    `수익률은 ${date(nav.as_of)}까지 원화로 계산했습니다. ${s.record.since ? `${date(s.record.since)} 공개 전은 ` : ""}${past}`,
  ] }
  const name = phase === "ended" ? "마지막 포트폴리오" : "현재 포트폴리오"
  const card: Card = {
    title: s.name, sub: trading ? `${name} (매매 뒤 보유할 종목)` : name,
    ...(today ? { aside: { figure: today, lines: [{ text: trading ? "보유할 종목의 하루 수익률" : "하루 수익률" }, { text: stampsOf(s.items, quotes, now) }] } } : {}),
    caption: [`${s.name} ${name}`, ...(today ? [`하루 수익률 ${today.text}`] : []), `${trading ? "매매 뒤 보유" : "보유"}: ${s.trend ? holdsText(s.items) : s.items.map((i) => i.name).join(", ")}`],
    blocks: [...urgent, facts, ...(dense ? [] : [chart]), ...held, ...(dense ? [] : soldBlock(s)), notes],
  }
  return dense ? [card, { title: s.name, sub: "최근 1년 수익률과 최근에 판 종목", caption: [s.name, words], blocks: [chart, ...soldBlock(s)] }] : [card]
}
