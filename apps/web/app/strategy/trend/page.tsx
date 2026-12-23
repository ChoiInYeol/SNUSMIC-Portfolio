import { IconAlertTriangle } from "@tabler/icons-react"
import type { Metadata } from "next"
import { Alert, AlertTitle } from "@workspace/ui/components/alert"

import { HeatTable } from "@/components/charts/heat-table"
import { RateBars } from "@/components/charts/rate-bars"
import { reachOf, Spread } from "@/components/charts/spread"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { StockName } from "@/components/stock/stock-name"
import { StrategyNav } from "@/components/strategy/strategy-nav"
import { GrowthChart } from "@/components/trend/growth-chart"
import { TrendState } from "@/components/trend/trend-state"
import { trendData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import type { TrendIndex } from "@/lib/schemas"
import { monthDay, overdue } from "@/lib/trend"

export const metadata: Metadata = {
  title: "지수 추세",
  description: "추세장에는 지수 구성종목 중 RS 상위, 하락장에는 올웨더를 보유하는 전략의 백테스트.",
}

const reach = reachOf(trendData.indexes.flatMap((i) => i.test.rows.filter((r) => r.key === "rule").flatMap((r) => [r.low, r.high])))

function IndexSection({ index: i }: { index: TrendIndex }) {
  const { test } = i, row = (key: string) => test.rows.find((r) => r.key === key)!
  const rule = row("rule"), bench = row("index"), lead = rule.cagr_pct - bench.cagr_pct
  const facts: [name: string, value: string, index?: string][] = [
    ["CAGR", pct(rule.cagr_pct), pct(bench.cagr_pct)],
    ["MDD", pct(rule.mdd_pct), pct(bench.mdd_pct)],
    ["후반 절반의 초과수익", `${pct(test.late_gap)}p`],
    ["설정을 바꿔도 지수 상회", `${num(test.sweep.tried)}가지 중 ${num(test.sweep.beat)}가지`],
    ["주식 보유 기간", `${pct(test.invested_pct, 0, false)}, 전환 ${num(test.switches)}회`],
  ]
  return (
    <Section id={i.key} title={i.name} description={`${date(test.start)}부터 ${date(test.end)}까지의 백테스트입니다.`}>
      <div className="flex flex-col gap-8">
        <div className="grid gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="flex flex-col gap-5 lg:order-last">
            <div className="flex flex-col gap-1">
              <p className="text-xs text-muted-foreground">{i.name} 대비 연 초과수익</p>
              <p className={lead > 0 ? "text-4xl font-bold tracking-tight text-up tabular-nums" : "text-4xl font-bold tracking-tight text-down tabular-nums"}>{pct(lead)}p</p>
              <Spread low={rule.low} mid={rule.gap} high={rule.high} reach={reach} className="mt-1" />
              <p className="text-xs/relaxed break-keep text-muted-foreground">95% 구간 {pct(rule.low, 0)}p ~ {pct(rule.high, 0)}p. {rule.low > 0 ? "0보다 커서 우연으로 보기 어렵습니다." : "0을 포함해 지수를 이긴다고 입증되지 않았습니다."}</p>
            </div>
            <table className="w-full text-xs tabular-nums [&_td]:py-1.5 [&_td]:text-right [&_th]:py-1.5 [&_th]:font-normal [&_tr]:border-b">
              <caption className="sr-only">{i.name} 추세 전략과 지수의 성과</caption>
              <thead className="text-muted-foreground"><tr><td /><th scope="col" className="text-right">전략</th><th scope="col" className="text-right">지수</th></tr></thead>
              <tbody>
                {facts.map(([name, value, index]) => <tr key={name}><th scope="row" className="text-left text-muted-foreground">{name}</th><td colSpan={index ? 1 : 2} className="font-medium">{value}</td>{index && <td>{index}</td>}</tr>)}
              </tbody>
            </table>
          </div>
          <GrowthChart name={i.name} dates={test.dates} on={test.on} curves={test.curves} />
        </div>
        <div>
          <h3 className="mb-3 text-sm font-semibold">연도별 수익률</h3>
          <HeatTable
            caption={`${i.name}: 전략, 지수, 올웨더의 연도별 수익률`} head="연도" digits={0}
            columns={test.years.map((y) => ({ key: String(y.year), name: y.year }))}
            lines={[
              { key: "rule", name: "전략", values: test.years.map((y) => y.rule), strong: true, phone: true },
              { key: "index", name: "지수", values: test.years.map((y) => y.index), phone: true },
              { key: "parked", name: "올웨더", values: test.years.map((y) => y.parked) },
            ]}
            gap={{ name: "전략 − 지수", values: test.years.map((y) => y.rule - y.index) }}
          />
        </div>
        <RateBars
          title="보유 방식별 성과" caption={`${i.name}: 전략의 구성 요소를 바꾼 결과`} head="보유 방식"
          rows={test.rows.filter((r) => r.key !== "index").map((r) => ({ key: r.key, name: r.name, cagr: r.cagr_pct, mdd: r.mdd_pct, strong: r.key === "rule" }))}
          lines={[{ key: "index", name: bench.name, color: "--muted-foreground", cagr: bench.cagr_pct }]}
        />
        <details open={i.up} className="group">
          <summary className="tap-area w-fit cursor-pointer text-sm font-semibold underline-offset-4 hover:underline">{i.up ? `보유 종목 ${i.shares.length}개` : `추세장이었다면 샀을 종목 ${i.shares.length}개`}</summary>
          <p className="mt-2 text-xs text-muted-foreground">{date(i.decided)} 종가 기준이며 숫자는 {i.name} 안에서의 RS입니다. {monthDay(i.next)} 종가로 다시 고릅니다.</p>
          <ul className="mt-2 grid grid-cols-2 gap-x-6 border-t text-sm sm:grid-cols-3 lg:grid-cols-4">
            {i.shares.map((s) => (
              <li key={s.ticker} className="flex items-baseline justify-between gap-2 border-b py-1.5">
                <span className="min-w-0 truncate"><StockName name={s.name} ticker={s.ticker} /></span>
                <span className="font-semibold tabular-nums">{s.rs}</span>
              </li>
            ))}
          </ul>
        </details>
      </div>
    </Section>
  )
}

export default function TrendPage() {
  const { indexes, parked, as_of } = trendData
  return (
    <>
      <StrategyNav current="/strategy/trend" />
      <PageHeader
        title="지수 추세"
        description="매월 마지막 거래일에 지수가 200일선 위면 구성종목 중 RS 80 이상이고 50일선과 200일선 위에 있는 상위 20종목을 각 5%, 아래면 올웨더를 보유합니다."
        meta={`${date(as_of)} 종가 기준`}
      />
      <Section id="now" className="mt-0" title="현재 상태">
        {indexes.some((i) => overdue(i, as_of)) && (
          <Alert className="mb-4"><IconAlertTriangle aria-hidden /><AlertTitle>추세 판단일이 지났지만 시장 자료가 갱신되지 않았습니다.</AlertTitle></Alert>
        )}
        <div className="grid gap-4 md:grid-cols-2">{indexes.map((i) => <TrendState key={i.key} index={i} />)}</div>
        <h3 className="mt-6 mb-2 text-sm font-semibold">올웨더 구성</h3>
        <ul className="flex flex-col gap-0.5 text-xs sm:flex-row">
          {parked.map((p) => (
            <li key={p.ticker} style={{ flexGrow: p.weight_pct, flexBasis: 0 }} className="flex min-w-0 items-baseline justify-between gap-2 bg-muted px-3 py-2 first:rounded-t-lg last:rounded-b-lg sm:flex-col sm:gap-0.5 sm:first:rounded-l-lg sm:first:rounded-tr-none sm:last:rounded-r-lg sm:last:rounded-bl-none">
              <span className="text-sm font-semibold tabular-nums max-sm:order-last">{pct(p.weight_pct, p.weight_pct % 1 ? 1 : 0, false)}</span>
              <span className="truncate">{p.name} <span className="text-muted-foreground">{p.ticker}</span></span>
            </li>
          ))}
        </ul>
      </Section>
      {indexes.map((i) => <IndexSection key={i.key} index={i} />)}
      <Section id="notes" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed break-keep text-muted-foreground">
          <li>장중의 200일선 대비 값은 지수를 따르는 ETF(KODEX 200, KODEX 코스닥150)의 현재가를 전일 200일선과 비교한 것입니다.</li>
          <li>당시 지수 구성종목으로 계산했고 상장폐지된 종목도 포함합니다. 구성종목은 분기 말 기준입니다.</li>
          <li>개별 종목의 배당은 제외했고, 지수와 올웨더에는 분배금 재투자를 반영했습니다. 전략 수익률이 조금 낮게 나옵니다.</li>
          <li>거래세, 수수료, 슬리피지를 반영했습니다. 올웨더는 원화로 환산한 미국 ETF입니다.</li>
          <li>자료 출처: KRX, 네이버 증권, FinanceData/marcap, Yahoo Finance</li>
        </ul>
      </Section>
    </>
  )
}
