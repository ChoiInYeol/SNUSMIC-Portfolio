import { IconAlertTriangle } from "@tabler/icons-react"
import { Alert, AlertTitle } from "@workspace/ui/components/alert"

import { AccountSummary } from "@/components/account/account-summary"
import { Holdings, type HoldingRow } from "@/components/account/holdings"
import { TimeChart } from "@/components/charts/time-chart"
import { CopyShare } from "@/components/copy-share"
import { Section } from "@/components/section"
import { accountText } from "@/lib/account-text"
import { shareOf } from "@/lib/data"
import { date, num, price } from "@/lib/format"
import { placeOf } from "@/lib/holdings"
import type { Account, Nav } from "@/lib/schemas"

const REASON: Record<string, string> = { chandelier_stop: "손절가 이탈", new_report: "새 매수 리포트" }
const FIRST = 6
const TEN_THOUSAND = 10_000 // won: finer than the chart can show, and half the bytes
const round = (values: number[]) => values.map((v) => Math.round(v / TEN_THOUSAND) * TEN_THOUSAND)

/** Savings that follow the strategy in whole shares: what they are worth, how they came there, and the next orders. */
export function AccountSection({ account, history, strategyName, usdkrw }: { account: Account; history: Nav["account"]; strategyName: string; usdkrw: number }) {
  const orders = account.orders.filter((plan) => plan.items.length > 0)
  const rows: HoldingRow[] = account.positions.map((p) => ({
    market: p.market, ticker: p.ticker, ...placeOf(p.market, p.ticker, p.name), price: p.price, weight_pct: p.weight_pct, stop: p.stop, leaving: p.exit_pending,
    return_pct: p.return_pct, entry_date: p.entry_date, entry_price: p.price / (1 + p.return_pct / 100), owned: { shares: p.shares, value: p.value_krw, pnl: p.pnl_krw },
  }))
  const summary = { nav_krw: account.nav_krw, principal_krw: account.principal_krw, pnl_krw: account.pnl_krw, twr_pct: account.twr_pct, live: account.live, live_since: account.live_since, next_contribution: account.next_contribution, cash_krw: account.cash_krw }

  return (
    <Section
      id="account"
      title="모의 계좌"
      description={`${strategyName} 전략을 매달 납입하며 정수 주식으로 따라가는 계좌입니다. ${date(account.live_since)} 이전은 백테스트입니다.`}
      action={<CopyShare text={accountText(account, strategyName)} title={`모의 계좌 ${date(account.as_of)}`} />}
    >
      {account.stale && (
        <Alert className="mb-4">
          <IconAlertTriangle aria-hidden />
          <AlertTitle>{date(account.as_of)} 이후 갱신되지 않았습니다</AlertTitle>
        </Alert>
      )}
      <AccountSummary rows={rows} account={summary} usdkrw={usdkrw} />

      <div className="mt-6 grid gap-6 *:min-w-0 lg:grid-cols-[minmax(0,1fr)_18rem]">
        {history && (
          <TimeChart
            label="모의 계좌 평가액과 납입 원금" dates={history.dates} format="krw" mark={{ day: history.live_since, label: "모의투자 시작" }}
            series={[
              { key: "value", label: "평가액", color: "--chart-1", values: round(history.value), area: true },
              { key: "principal", label: "납입 원금", color: "--chart-3", values: round(history.principal), dash: "dashed" },
            ]}
          />
        )}
        <section aria-labelledby="orders" className="flex flex-col gap-2">
          <h3 id="orders" className="text-sm font-semibold">다음 거래일 주문</h3>
          {orders.length === 0 ? (
            <p className="rounded-xl border bg-card p-4 text-sm/relaxed break-keep text-muted-foreground">
              {account.waiting.length > 0 ? `매수 신호 ${account.waiting.map((name) => shareOf(name)?.name ?? name).join(", ")}. 주문은 저녁 7시 이후 확정됩니다.` : "예정된 주문이 없습니다."}
            </p>
          ) : orders.map((plan) => (
            <div key={plan.market} className="rounded-xl border bg-card">
              <p className="border-b px-4 py-2 text-xs text-muted-foreground">{date(plan.trading_day)} {plan.market === "US" ? "미국" : "국내"} 시가, 수량은 {date(plan.basis_session)} 종가 기준</p>
              <ul className="flex flex-col divide-y">
                {plan.items.map((o) => (
                  <li key={`${o.side}:${o.ticker}`} className="flex items-center justify-between gap-3 px-4 py-2 text-sm">
                    <span className="flex min-w-0 items-center gap-2">
                      <span className={o.side === "buy" ? "shrink-0 text-xs font-semibold text-up" : "shrink-0 text-xs font-semibold text-down"}>{o.side === "buy" ? "매수" : "매도"}</span>
                      <span className="truncate font-medium" title={o.reason}>{placeOf(plan.market, o.ticker, o.name).name}</span>
                    </span>
                    <span className="shrink-0 text-right text-xs text-muted-foreground tabular-nums">{num(o.shares)}주, 약 {price(o.price, plan.market)}<span className="block">{REASON[o.reason_code] ?? o.reason_code}</span></span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </section>
      </div>

      <h3 className="mt-8 mb-2 text-sm font-semibold">보유 {rows.length}종목</h3>
      <Holdings rows={rows} usdkrw={usdkrw} caption="모의 계좌 보유 종목" param="account" cards={FIRST} lines={FIRST} />
    </Section>
  )
}
