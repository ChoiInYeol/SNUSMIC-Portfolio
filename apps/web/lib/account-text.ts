import type { Account } from "@/lib/schemas"

import { date, krw, num, pct, price } from "./format.ts"

export const SITE = "https://verdict-archive.vercel.app"

const REASON: Record<string, string> = { chandelier_stop: "스탑", new_report: "새 리포트", error_correction: "오류 정정" }
const SIDE = { buy: "매수", sell: "매도" } as const

/**
 * The account as plain text for a messenger: one fact per line, no tabs, dashes or middle dots,
 * which some messengers reflow. Built on the server; the copy button only receives the string.
 */
export function accountText(account: Account, strategyName: string): string {
  const lines = [
    `[내 계좌] ${date(account.as_of)} 종가 기준`,
    `평가액 ${krw(account.nav_krw)}, 원금 ${krw(account.principal_krw)}, 손익 ${account.pnl_krw >= 0 ? "+" : ""}${krw(account.pnl_krw)}`,
    `실전 ${date(account.live_since)}부터 ${pct(account.live.twr_pct)} (${strategyName})`,
    `보유 ${account.positions.length}종목, 현금 ${pct(account.cash_weight_pct, 1, false)}`,
    "",
    ...account.positions.map((p, i) =>
      `${i + 1}. ${p.name} ${num(p.shares)}주, 비중 ${pct(p.weight_pct, 1, false)}, ${pct(p.return_pct)}${p.exit_pending ? ", 청산 대기" : ""}`),
  ]
  for (const plan of account.orders) {
    if (plan.items.length === 0) continue
    lines.push("", `${date(plan.trading_day)} ${plan.market === "US" ? "미국" : "국내"} 시가 주문`)
    for (const o of plan.items) {
      lines.push(`${SIDE[o.side]} ${o.name} ${num(o.shares)}주 (약 ${price(o.price, plan.market)}, ${REASON[o.reason_code] ?? o.reason_code})`)
    }
  }
  if (account.next_contribution) {
    lines.push("", `다음 납입 ${date(account.next_contribution.date)} ${krw(account.next_contribution.amount_krw)}`)
  }
  lines.push(SITE)
  return lines.join("\n")
}
