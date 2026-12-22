import type { Ideas } from "@/lib/schemas"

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

export type IdeaList = Ideas["lists"][number]
export const LIST_TEXT: Record<IdeaList["key"], { title: string; how: string }> = {
  signal: { title: "매수 신호", how: "새 매수 리포트가 나온 종목을 다음 거래일 시가에 매수합니다. 종목당 5%." },
  reports: { title: "학회 리포트 RS 상위", how: "최근 18개월 매수 리포트 종목 중 RS 상위입니다. 종목당 10%." },
  us: { title: "미국 대형주 RS 상위", how: "미국 대형주 중 RS 상위입니다. 종목당 10%." },
}

const TREND_EXIT = "종가가 매수가 -8% 또는 50일선 아래면 다음 거래일 시가에 매도합니다."
const STOP_EXIT = "종가가 손절가 아래면 다음 거래일 시가에 매도합니다. 손절가는 주가를 따라 올라갑니다."
export const EXIT_TEXT: Record<IdeaList["key"] | "follow", string> = { signal: STOP_EXIT, follow: STOP_EXIT, reports: TREND_EXIT, us: TREND_EXIT }

export const orders = (list: IdeaList, capital: number, usdkrw: number) => list.items.map((i) => order(i, list.weight_pct, capital, usdkrw))
