"use client"

import { KpiList } from "@/components/kpi"
import { Tick, useFreshQuotes } from "@/components/live/live"
import { Signed } from "@/components/signed"
import { bookNow } from "@/lib/book"
import { date, krw, pct } from "@/lib/format"
import type { HoldingRow } from "@/components/account/holdings"
import type { Account } from "@/lib/schemas"

const won = (value: number) => <Tick value={value}><span className={value > 0 ? "text-up" : value < 0 ? "text-down" : undefined}>{value > 0 && "+"}{krw(value)}</span></Tick>

/** The paper account at the latest prices. What has been earned since the last close adds to both of its records. */
export function AccountSummary({ rows, account, usdkrw }: {
  rows: HoldingRow[]
  account: Pick<Account, "nav_krw" | "principal_krw" | "pnl_krw" | "twr_pct" | "live" | "live_since" | "next_contribution" | "cash_krw">
  usdkrw: number
}) {
  const { nav_krw, principal_krw, live, next_contribution: next } = account
  const now = bookNow(rows, nav_krw, useFreshQuotes([...rows.map((r) => r.ticker), "USDKRW"]), usdkrw)
  const value = now?.value ?? nav_krw, grown = (twr: number) => ((1 + twr / 100) * (value / nav_krw) - 1) * 100
  const paper = grown(live.twr_pct)
  return (
    <KpiList items={[
      { label: "평가액", value: <Tick value={value}>{krw(value)}</Tick>, detail: <span className="break-keep">원금 {krw(principal_krw)}, 현금 {krw(account.cash_krw)}</span> },
      { label: `${date(account.live_since).slice(5)} 모의투자 시작 후`, value: <Tick value={paper}><Signed value={paper} digits={2} /></Tick>, detail: <>손익 {won(live.pnl_krw + value - nav_krw)}</> },
      { label: "누적 손익, 백테스트 포함", value: won(account.pnl_krw + value - nav_krw), detail: `시간가중 수익률 ${pct(grown(account.twr_pct))}` },
      { label: "다음 납입", value: next ? krw(next.amount_krw) : "–", detail: next ? `${date(next.date)}, ${next.installment}회차` : "예정 없음" },
    ]} />
  )
}
