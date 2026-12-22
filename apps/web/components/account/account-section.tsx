import { IconAlertTriangle } from "@tabler/icons-react"
import { Alert, AlertDescription, AlertTitle } from "@workspace/ui/components/alert"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@workspace/ui/components/empty"

import { AccountHoldings } from "@/components/account/account-holdings"
import { CopyShare } from "@/components/copy-share"
import { KpiList } from "@/components/kpi"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { accountText } from "@/lib/account-text"
import { reportedTickers } from "@/lib/data"
import { date, krw, num, pct, price } from "@/lib/format"
import type { Account } from "@/lib/schemas"

const REASON: Record<string, string> = { chandelier_stop: "스탑 이탈", new_report: "새 매수 리포트", error_correction: "오류 정정" }

export function AccountSection({ account, strategyName }: { account: Account; strategyName: string }) {
  const orders = account.orders.filter((plan) => plan.items.length > 0)
  const signedKrw = (v: number) => <span className={v > 0 ? "text-up" : v < 0 ? "text-down" : undefined}>{v > 0 ? "+" : ""}{krw(v)}</span>

  return (
    <Section
      id="account"
      title="내 계좌"
      description={`${strategyName} 규칙을 따르는 납입식 모의 계좌입니다. ${date(account.live_since)}부터 실제 시세로 기록하고, 그 전은 같은 규칙의 백테스트입니다. 실계좌 주문은 아닙니다.`}
      action={<CopyShare text={accountText(account, strategyName)} title={`내 계좌 ${date(account.as_of)}`} />}
    >
      {account.stale && (
        <Alert className="mb-4">
          <IconAlertTriangle aria-hidden />
          <AlertTitle>계좌를 {date(account.as_of)} 이후 갱신하지 못했습니다</AlertTitle>
          <AlertDescription>마지막으로 기록한 보유 종목과 주문 계획을 보여 줍니다.</AlertDescription>
        </Alert>
      )}

      <KpiList
        items={[
          { label: "평가액", value: krw(account.nav_krw), detail: `원금 ${krw(account.principal_krw)}, ${date(account.as_of)} 종가` },
          { label: `실전 수익률 (${date(account.live_since)}~)`, value: <Signed value={account.live.twr_pct} />, detail: <>실전 손익 {signedKrw(account.live.pnl_krw)}</> },
          { label: "누적 손익 (백테스트 포함)", value: signedKrw(account.pnl_krw), detail: `시간가중 ${pct(account.twr_pct)}` },
          {
            label: "다음 납입",
            value: account.next_contribution ? krw(account.next_contribution.amount_krw) : "–",
            detail: account.next_contribution ? `${date(account.next_contribution.date)}, ${account.next_contribution.installment}회차. 현금 ${pct(account.cash_weight_pct, 1, false)}` : `현금 ${pct(account.cash_weight_pct, 1, false)}`,
          },
        ]}
      />

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_20rem] [&>*]:min-w-0">
        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">보유 {account.positions.length}종목</h3>
          <AccountHoldings positions={account.positions} asOf={date(account.as_of)} linked={account.positions.map((p) => p.ticker).filter((t) => reportedTickers.has(t))} />
        </div>

        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">다음 시가 주문</h3>
          {orders.length === 0 ? (
            <Empty className="border">
              <EmptyHeader>
                <EmptyTitle>내일 시가에 낼 주문이 없습니다</EmptyTitle>
                <EmptyDescription>새 매수 리포트나 스탑 이탈이 생기면 여기에 나옵니다.</EmptyDescription>
              </EmptyHeader>
            </Empty>
          ) : (
            orders.map((plan) => (
              <div key={plan.market} className="rounded-xl border">
                <p className="border-b px-4 py-2 text-xs text-muted-foreground">
                  {date(plan.trading_day)} {plan.market === "US" ? "미국" : "국내"} 시가, {date(plan.basis_session)} 종가로 계산한 예상 수량
                </p>
                <ul className="flex flex-col divide-y">
                  {plan.items.map((o) => (
                    <li key={`${o.side}:${o.ticker}`} className="flex items-center justify-between gap-3 px-4 py-2 text-sm">
                      <span className="flex min-w-0 items-center gap-2">
                        <span className={o.side === "buy" ? "shrink-0 text-xs font-semibold text-up" : "shrink-0 text-xs font-semibold text-down"}>
                          {o.side === "buy" ? "매수" : "매도"}
                        </span>
                        <span className="truncate font-medium" title={o.reason}>{o.name}</span>
                      </span>
                      <span className="shrink-0 text-right text-xs text-muted-foreground tabular-nums">
                        {num(o.shares)}주, 약 {price(o.price, plan.market)}
                        <span className="block">{REASON[o.reason_code] ?? o.reason_code}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))
          )}
        </div>
      </div>
    </Section>
  )
}
