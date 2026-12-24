import type { Quotes } from "@/lib/book"
import type { Ideas } from "@/lib/schemas"

import { monthDay } from "./moments.ts"

/** The one strategy the site follows, in words. The numbers behind it: strategies/steady-reports.toml. */
export const STRATEGY = {
  name: "리포트 듀얼 모멘텀",
  rule: "코스피가 100일선 위면 최근 18개월 매수 리포트 종목 중 RS 상위 20종목을 5%씩, 아래면 올웨더를 보유합니다. 종목은 50일선 위에 있고 52주 최고가의 85% 이상이어야 하며, 20개보다 적으면 남는 돈도 올웨더에 둡니다. 자금을 넷으로 나눠 월말과 5·10·15거래일 뒤에 따로 판단합니다.",
  exit: "손절가는 없습니다. 판단일마다 자금의 4분의 1씩 교체하며, 수량은 넷을 더한 전체 목표입니다.",
} as const

/** Buying costs set aside per order, so the shares counted here can really be paid for. */
export const BUY_COST = 0.003
export const DEFAULT_CAPITAL = 10_000_000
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

type Parts = Ideas["trend"]["parts"]
/** What the money is in, in a few words: "올웨더", "RS 상위 종목", "주식 4분의 1, 올웨더 4분의 3". */
export function holdsText(parts: Pick<Parts[number], "up">[]): string {
  const up = parts.filter((p) => p.up).length, n = parts.length
  return !up ? "올웨더" : up === n ? "RS 상위 종목" : `주식 ${n}분의 ${up}, 올웨더 ${n}분의 ${n - up}`
}

/** When the shares in `waiting` are bought: "12.30 종가에 코스피가 100일선 위면 자금의 4분의 1로 매수합니다." */
export const waitingText = ({ next, average, parts }: Ideas["trend"]) => `${monthDay(next)} 종가에 코스피가 ${average}일선 위면 ${parts.length > 1 ? `자금의 ${parts.length}분의 1로 ` : ""}매수합니다.`

/** Lines of a decision that only say that a part was decided again, or that nothing came of it. */
export const isQuiet = (line: string) => /^변경 없음|새로 판단했습니다\.$/.test(line)

/** An order this large beside a day's trading moves the price: 1% of the middle day. */
export const thin = (o: { cost_krw: number; traded_krw: number | null }) => o.traded_krw != null && o.cost_krw > o.traded_krw / 100
export const noteOf = (i: { rs: number | null; reason: string }) => [i.rs != null && `RS ${i.rs}`, i.reason].filter(Boolean).join(", ")
