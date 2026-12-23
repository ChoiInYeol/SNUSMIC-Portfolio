import type { Quotes } from "@/lib/book"
import type { Ideas } from "@/lib/schemas"

import { date } from "./format.ts"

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

export type Priced = { market: "KR" | "US"; price: number; stop: number | null }
export type Order<T> = T & { shares: number; cost_krw: number; budget_krw: number; loss_krw: number | null }

/** Whole shares that `weight_pct` of the money buys at the last close. */
export function order<T extends Priced>(item: T, weight_pct: number, capital: number, usdkrw: number): Order<T> {
  const rate = item.market === "US" ? usdkrw : 1
  const each = item.price * rate * (1 + BUY_COST), budget = capital * weight_pct / 100
  const shares = Math.floor(budget / each + 1e-9)
  return {
    ...item, shares, budget_krw: Math.round(budget), cost_krw: Math.round(shares * each),
    loss_krw: item.stop == null ? null : Math.round(shares * (item.price - item.stop) * rate),
  }
}

export type Basis = "now" | "close"
export type Sized<T> = Order<T> & { /** The close that chose it. */ close: number; /** The latest price against that close, in %. */ moved: number | null; below: boolean }

/** Orders for a list at the latest prices, or at the closes that chose it. How a share stands now is told either way. */
export function sized<T extends Priced & { ticker: string; weight_pct: number }>(items: T[], capital: number, usdkrw: number, quotes: Quotes, basis: Basis): Sized<T>[] {
  const rate = (basis === "now" && quotes.USDKRW?.price) || usdkrw
  return items.map((i) => {
    const now = quotes[i.ticker]?.price ?? null
    return {
      ...order({ ...i, price: (basis === "now" && now) || i.price }, i.weight_pct, capital, rate),
      close: i.price, moved: now === null ? null : (now / i.price - 1) * 100, below: i.stop != null && (now ?? i.price) <= i.stop,
    }
  })
}

export type IdeaList = Ideas["lists"][number]
export const LIST_TEXT: Record<IdeaList["key"], { title: string; how: string }> = {
  signal: { title: "매수 신호", how: "새 매수 리포트가 나온 종목을 다음 거래일 시가에 매수합니다. 종목당 5%." },
  steady: { title: "리포트 듀얼 모멘텀", how: "코스피가 100일선 위면 최근 18개월 매수 리포트 종목 중 RS 상위 20종목을 5%씩, 아래면 올웨더를 보유합니다. 조건에 맞는 종목이 20개보다 적으면 남는 돈도 올웨더에 둡니다. 자금을 넷으로 나눠 월말과 5·10·15거래일 뒤에 따로 판단합니다." },
  KOSPI200: { title: "코스피 200 듀얼 모멘텀", how: "리포트 듀얼 모멘텀과 같은 규칙을 코스피 200 구성종목에 적용합니다. 시장도 코스피 200의 100일선으로 판단합니다." },
  KOSDAQ150: { title: "코스닥 150 추세", how: "코스닥 150이 200일선 위면 구성종목 중 RS 상위 20종목을 5%씩, 아래면 올웨더를 보유합니다." },
}

export const COMPARED_TEXT = { reports: "이전 규칙 (RS 상위 10종목)" } as const

/** What the rule says today, for the lists an index decides: "지금은 하락장이라 올웨더입니다." */
export function nowText(list: IdeaList): string | null {
  if (!list.trend) return null
  const up = list.trend.parts.filter((p) => p.up).length
  if (up && up < list.trend.parts.length) return `지금은 자금의 ${list.trend.parts.length}분의 ${up}이 RS 상위 종목, 나머지는 올웨더입니다.`
  return `지금은 ${list.trend.up ? "추세장이라 RS 상위 종목" : "하락장이라 올웨더"}입니다.`
}

const INDEX_NAME: Partial<Record<IdeaList["key"], string>> = { steady: "코스피가", KOSPI200: "코스피 200이" }
/** The index that decides each list, and what carries it at request time: the rules measure the KRX indices, a fund tells how far one has moved since. */
export const LIST_INDEX = { steady: { name: "코스피", of: "KOSPI" }, KOSPI200: { name: "코스피 200", of: "KODEX200" }, KOSDAQ150: { name: "코스닥 150", of: "KODEX150" } } as const

/** When the shares in `waiting` are bought: "12.30 종가에 코스피가 100일선 위면 매수합니다." */
export const waitingText = (list: IdeaList) => list.trend && `${date(list.trend.next).slice(5)} 종가에 ${INDEX_NAME[list.key] ?? "지수가"} ${list.trend.average}일선 위면 ${list.trend.parts.length > 1 ? `자금의 ${list.trend.parts.length}분의 1로 ` : ""}매수합니다.`

const DUAL_EXIT = "손절가는 없습니다. 판단일마다 자금의 4분의 1씩 교체하며, 수량은 넷을 더한 전체 목표입니다. 하락을 줄이려면 투자 자산의 50% 이내를 권합니다."
const MONTH_EXIT = "손절가 없이, 매월 마지막 거래일 종가로 다시 판단해 교체합니다."
const STOP_EXIT = "종가가 손절가 아래면 다음 거래일 시가에 매도합니다. 손절가는 주가를 따라 올라갑니다."
export const EXIT_TEXT: Record<IdeaList["key"] | "follow", string> = { signal: STOP_EXIT, follow: STOP_EXIT, steady: DUAL_EXIT, KOSPI200: DUAL_EXIT, KOSDAQ150: MONTH_EXIT }

/** Why a share is on its list, without what stands beside it anyway: its weight, or an industry given as the reason. */
export function whyOf({ reason }: { reason: string }, industry: string | null): string | null {
  const text = reason.replace(/, 비중 [\d.]+%$/, "")
  return text && text !== industry ? text : null
}

export const orders = (list: IdeaList, capital: number, usdkrw: number) => list.items.map((i) => order(i, i.weight_pct, capital, usdkrw))
/** An order this large beside a day's trading moves the price: 1% of the middle day. */
export const thin = (o: { cost_krw: number; traded_krw: number | null }) => o.traded_krw != null && o.cost_krw > o.traded_krw / 100
export const noteOf = (i: { rs: number | null; reason: string }) => [i.rs != null && `RS ${i.rs}`, i.reason].filter(Boolean).join(", ")
