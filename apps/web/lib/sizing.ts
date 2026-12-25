import type { Quotes } from "@/lib/book"
import type { Ideas, IndexState, Market } from "@/lib/schemas"

import { pct } from "./format.ts"
import { leaning } from "./gap.ts"
import { josa } from "./josa.ts"
import { monthDay, PLACE } from "./moments.ts"
import { INSTRUMENTS } from "./prices/instruments.ts"

/** The one strategy the site follows, in words that can be followed by hand. The numbers behind it: strategies/dual-momentum.toml. */
export const STRATEGY = {
  name: "듀얼 모멘텀",
  steps: [
    ["판단일", "자금의 4분의 1씩 다른 날에 종목을 다시 고릅니다. 매월 마지막 거래일과 그로부터 5, 10, 15거래일 뒤입니다(국내 거래일 기준). 그날 종가로 정하고 다음 거래일 시가에 사고팝니다."],
    ["후보", "S&P 500, 나스닥 100, 코스피 200, 코스닥 150에 들어 있는 종목과 최근 18개월 안에 대학 투자학회가 매수 리포트를 낸 종목입니다."],
    ["지수", "코스피가 100일선보다 높을 때만 국내 종목을, S&P 500이 100일선보다 높을 때만 미국 종목을 보유합니다."],
    ["조건", "종가가 50일선보다 높고 52주 최고가의 85% 이상인 종목만 남깁니다."],
    ["순위", "3개월 수익률의 40%에 6개월, 9개월, 12개월 수익률의 20%씩을 더한 값이 큰 순서입니다."],
    ["매도", "위의 지수나 조건에 맞지 않거나 30위 밖으로 밀린 종목은 판단일에 팝니다. 그 사이에는 팔지 않고, 손절가도 없습니다."],
    ["매수", "계속 보유하는 종목은 비중을 5%로 다시 맞추고, 1위부터 5%씩 새로 사서 20종목을 채웁니다. 5%는 그날 판단하는 자금을 100%로 본 비중입니다."],
    ["남는 돈", "살 종목이 20개보다 적으면 남는 돈은 올웨더에 둡니다. SPYM 30%, TLT 40%, IEF 15%, GLDM 7.5%, DBC 7.5%입니다."],
  ],
} as const

/** Buying costs set aside per order, so the shares counted here can really be paid for. */
export const BUY_COST = 0.003
/** With a tenth of it, up to half of the shares the strategy holds would come to less than one. The evening message counts for the same amount. */
export const DEFAULT_CAPITAL = 100_000_000
const LEAST = 100_000, MOST = 100_000_000_000

/** "3000만", "3천만원", "1억 5천", "1.5억", "30,000,000", and a bare "3000" (만원). Null when it is not an amount. */
export function parseAmount(text: string): number | null {
  const s = text.replace(/[\s,]/g, "").replace(/원$/, "")
  let won: number
  if (/^\d+(\.\d+)?$/.test(s)) {
    const n = Number(s)
    won = n < 100_000 ? n * 10_000 : n
  } else {
    const m = /^(?:(\d+(?:\.\d+)?)억)?(?:(\d+(?:\.\d+)?)천만?)?(?:(\d+(?:\.\d+)?)백만?)?(?:(\d+(?:\.\d+)?)만)?$/.exec(s)
    if (!s || !m) return null
    won = [1e8, 1e7, 1e6, 1e4].reduce((sum, unit, i) => sum + Number(m[i + 1] ?? 0) * unit, 0)
  }
  won = Math.round(won)
  return won >= LEAST && won <= MOST ? won : null
}

/** 3,000만원, 1억원, 1억 5,000만원. parseAmount reads it back. */
export function amountText(won: number): string {
  const eok = Math.floor(won / 1e8), man = Math.round((won % 1e8) / 1e4)
  return [eok && `${eok.toLocaleString("ko-KR")}억`, (man || !eok) && `${man.toLocaleString("ko-KR")}만`].filter(Boolean).join(" ") + "원"
}

export type Priced = { market: "KR" | "US"; price: number }
export type Order<T> = T & { shares: number; cost_krw: number }

/** Whole shares that `weight_pct` of the money buys at the last close. */
export function order<T extends Priced>(item: T, weight_pct: number, capital: number, usdkrw: number): Order<T> {
  const each = item.price * (item.market === "US" ? usdkrw : 1) * (1 + BUY_COST)
  const shares = Math.floor(capital * weight_pct / 100 / each + 1e-9)
  return { ...item, shares, cost_krw: Math.round(shares * each) }
}

export type Basis = "now" | "close"
export type Sized<T> = Order<T> & { /** The latest price against the close that chose it, in %. */ moved: number | null }

/** Orders at the latest prices, or at the closes that chose the shares. How a share stands now is told either way. */
export function sized<T extends Priced & { ticker: string; weight_pct: number }>(items: T[], capital: number, usdkrw: number, quotes: Quotes, basis: Basis): Sized<T>[] {
  const rate = (basis === "now" && quotes.USDKRW?.price) || usdkrw
  return items.map((i) => {
    const now = quotes[i.ticker]?.price ?? null
    return { ...order({ ...i, price: (basis === "now" && now) || i.price }, i.weight_pct, capital, rate), moved: now === null ? null : (now / i.price - 1) * 100 }
  })
}

type Item = Pick<Ideas["items"][number], "market" | "rs" | "weight_pct">
export type Group<T> = { key: Market | "FUNDS"; name: string; weight: number; items: T[] }

/** What the money is in: Korean shares, American shares, the all-weather funds. A fund is known by having no RS. A share is held in steps of 1.25%, so quarters of a percent are exact. */
export function groupsOf<T extends Item>(items: T[]): Group<T>[] {
  const own = (key: Market) => ({ key, name: `${PLACE[key]} 종목`, items: items.filter((i) => i.rs !== null && i.market === key) })
  return [own("KR"), own("US"), { key: "FUNDS" as const, name: "올웨더", items: items.filter((i) => i.rs === null) }]
    .filter((g) => g.items.length).map((g) => ({ ...g, weight: Math.round(4 * g.items.reduce((sum, i) => sum + i.weight_pct, 0)) / 4 }))
}
export const weightText = (weight: number) => `${Number(weight.toFixed(2))}%`
/** "올웨더 100%", "미국 종목 75%, 올웨더 25%" */
export const holdsText = (items: Item[]) => groupsOf(items).map((g) => `${g.name} ${weightText(g.weight)}`).join(", ")
export const holdsShares = (items: Item[], market: Market) => items.some((i) => i.rs !== null && i.market === market)

/**
 * What an index's place against its average means for the shares of its country. In three pieces, so that a page can set
 * the gap apart. `held`: some of these shares are held now.
 */
export function marketText({ market, index }: Pick<IndexState, "market" | "index">, gap: number, average: number, held: boolean): [string, string, string] {
  const name = josa(INSTRUMENTS[index].name, "이/가"), shares = `${PLACE[market]} 종목`, side = leaning(gap), by = pct(Math.abs(gap), 1, false)
  if (!side) return [`${name} ${average}일선과 `, "거의 같습니다.", ` 판단일 종가가 ${average}일선보다 높아야 ${shares}을 보유합니다.`]
  const start = `${name} ${average}일선보다 `
  if (side === "up") return [start, `${by} 높아`, held ? ` ${shares}을 보유합니다.` : ` ${shares}을 살 수 있습니다.`]
  return held ? [start, `${by} 낮습니다.`, ` 판단일 종가에도 낮으면 ${shares}을 팝니다.`] : [start, `${by} 낮아`, ` ${shares}은 사지 않습니다.`]
}

/** When the shares of one country in `waiting` are bought. */
export const waitingText = ({ index, up }: Pick<IndexState, "index" | "up">, average: number) =>
  up ? "판단일에 새로 살 종목이 필요하면 순서대로 삽니다." : `판단일 종가에 ${josa(INSTRUMENTS[index].name, "이/가")} ${average}일선보다 높으면 순서대로 삽니다.`

/** Lines of a decision that only say that a part was decided again, or that nothing came of it. */
export const isQuiet = (line: string) => /^변경 없음|새로 판단했습니다\.$/.test(line)
/** The line of an evening on which the strategy itself changed: nothing to trade, but the reader has to know. */
export const isNews = (line: string) => line.startsWith("전략이 ")
/** `decides` stays the day it was when a source is missing on it. Null on every other evening. */
export const missingText = (decides: string, asOf: string) =>
  decides > asOf ? null : `${monthDay(decides)} 종가로 판단할 자료가 아직 다 들어오지 않아 보유 종목을 그대로 둡니다. 자료가 들어온 날 저녁에 판단합니다.`

/** An order this large beside a day's trading moves the price: 1% of the middle day. */
export const thin = (o: { cost_krw: number; traded_krw: number | null }) => o.traded_krw != null && o.cost_krw > o.traded_krw / 100
/** Why it is held: the indexes a share is in and its newest report, or what a fund holds. */
export const reasonOf = (i: { rs: number | null; reason: string }) => (i.rs === null ? `${i.reason} ETF` : i.reason)
export const noteOf = (i: { rs: number | null; reason: string }) => [i.rs !== null && `RS ${i.rs}`, reasonOf(i)].filter(Boolean).join(", ")
