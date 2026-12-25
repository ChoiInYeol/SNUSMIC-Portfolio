import { IconAlertTriangle } from "@tabler/icons-react"
import type { Metadata } from "next"
import { Alert, AlertTitle } from "@workspace/ui/components/alert"

import { HeatTable } from "@/components/charts/heat-table"
import { RateBars } from "@/components/charts/rate-bars"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { StockName } from "@/components/stock/stock-name"
import { SectionNav } from "@/components/section-nav"
import { GrowthChart } from "@/components/trend/growth-chart"
import { TrendState } from "@/components/trend/trend-state"
import { trendData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import type { TrendIndex } from "@/lib/schemas"
import { monthDay, overdue } from "@/lib/trend"

export const metadata: Metadata = {
  title: "지수 추세",
  description: "코스피 200이나 코스닥 150이 상승장일 때만 강한 종목을 보유했다면 어떻게 됐을지 계산한 결과.",
}

function IndexSection({ index: i }: { index: TrendIndex }) {
  const { test } = i, row = (key: string) => test.rows.find((r) => r.key === key)!
  const rule = row("rule"), bench = row("index"), lead = rule.cagr_pct - bench.cagr_pct
  const facts: [name: string, value: string, index?: string][] = [
    ["연평균 수익률(CAGR)", pct(rule.cagr_pct), pct(bench.cagr_pct)],
    ["최대 낙폭(MDD)", pct(rule.mdd_pct), pct(bench.mdd_pct)],
    ["지수보다 높았던 해", `${test.years.length}년 중 ${test.years.filter((y) => y.rule > y.index).length}년`],
    ["이동평균선이나 종목 수를 바꿔 계산해도 지수보다 높은 경우", `${num(test.sweep.tried)}가지 중 ${num(test.sweep.beat)}가지`],
    ["주식을 보유한 기간", `전체의 ${pct(test.invested_pct, 0, false)}`],
    ["주식과 올웨더를 바꾼 횟수", `${num(test.switches)}번`],
  ]
  return (
    <Section id={i.key} title={i.name} description={`${date(test.start)}부터 ${date(test.end)}까지 이 방법대로 사고팔았다고 계산한 결과입니다.`}>
      <div className="flex flex-col gap-8">
        <div className="grid gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="flex flex-col gap-5 lg:order-last">
            <div className="flex flex-col gap-1">
              <p className="text-xs text-muted-foreground">{i.name}보다</p>
              <p className={lead > 0 ? "text-3xl font-bold tracking-tight text-up tabular-nums" : "text-3xl font-bold tracking-tight text-down tabular-nums"}>연 {pct(Math.abs(lead), 1, false)}p {lead > 0 ? "높음" : "낮음"}</p>
              <p className="text-xs/relaxed text-muted-foreground">{test.lucky ? "해마다 차이가 들쭉날쭉해 우연일 수 있습니다." : "우연으로 보기 어려운 차이입니다."}</p>
            </div>
            <table className="w-full text-xs tabular-nums [&_td]:py-1.5 [&_td]:text-right [&_th]:py-1.5 [&_th]:font-normal [&_tr]:border-b">
              <caption className="sr-only">이 방법과 {i.name}의 성과</caption>
              <thead className="text-muted-foreground"><tr><td /><th scope="col" className="text-right">이 방법</th><th scope="col" className="ps-3 text-right whitespace-nowrap">{i.name}</th></tr></thead>
              <tbody>
                {facts.map(([name, value, index]) => <tr key={name}><th scope="row" className="pe-3 text-left text-muted-foreground">{name}</th><td colSpan={index ? 1 : 2} className="font-medium whitespace-nowrap">{value}</td>{index && <td>{index}</td>}</tr>)}
              </tbody>
            </table>
          </div>
          <GrowthChart name={i.name} dates={test.dates} on={test.on} curves={test.curves} />
        </div>
        <div>
          <h3 className="mb-3 text-sm font-semibold">연도별 수익률</h3>
          <HeatTable
            caption={`이 방법, ${i.name}, 올웨더의 연도별 수익률`} head="연도" digits={0}
            columns={test.years.map((y) => ({ key: String(y.year), name: y.year }))}
            lines={[
              { key: "rule", name: "이 방법", values: test.years.map((y) => y.rule), strong: true, phone: true },
              { key: "index", name: "지수", values: test.years.map((y) => y.index), phone: true },
              { key: "parked", name: "올웨더", values: test.years.map((y) => y.parked) },
            ]}
            gap={{ name: "지수와의 차이", values: test.years.map((y) => y.rule - y.index) }}
          />
        </div>
        <RateBars
          title="보유 방법을 바꿨을 때의 수익률" caption={`${i.name}: 상승장과 하락장에 무엇을 보유하는지에 따른 연평균 수익률과 최대 낙폭`} head="보유 방법"
          rows={test.rows.filter((r) => r.key !== "index").map((r) => ({ key: r.key, name: r.name, cagr: r.cagr_pct, mdd: r.mdd_pct, strong: r.key === "rule" }))}
          lines={[{ key: "index", name: bench.name, color: "--muted-foreground", cagr: bench.cagr_pct }]}
        />
        <details open={i.up} className="group">
          <summary className="tap-area w-fit cursor-pointer text-sm font-semibold underline-offset-4 hover:underline">{i.up ? `지금 보유하는 종목 ${i.shares.length}개` : `상승장이었다면 샀을 종목 ${i.shares.length}개`}</summary>
          <p className="mt-2 max-w-3xl text-xs/relaxed text-pretty text-muted-foreground">숫자는 RS({i.name} 안에서 몇 번째로 강한지, 99가 가장 강함)입니다. {date(i.decided)} 종가에 50일선과 200일선보다 높고 RS가 80 이상인 종목을 RS가 높은 순서로 골랐습니다. {monthDay(i.next)} 종가로 다시 고릅니다.</p>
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
      <SectionNav current="/strategy/trend" />
      <PageHeader
        title="지수 추세"
        description="코스피 200이나 코스닥 150이 상승장일 때만 그 지수에서 가장 강한 종목을 보유하는 방법입니다. 매월 마지막 거래일에 지수가 200일선보다 높으면 강한 종목을 최대 20개, 5%씩 보유하고, 낮으면 올웨더(미국 주식, 채권, 금, 원자재 ETF)로 바꿉니다."
        meta={`${date(as_of)} 종가 기준`}
      />
      <Section id="now" className="mt-0" title="지금 시장 상태">
        {indexes.some((i) => overdue(i, as_of)) && (
          <Alert className="mb-4"><IconAlertTriangle aria-hidden /><AlertTitle>판단할 날이 지났지만 새 시세가 들어오지 않아 아직 판단하지 못했습니다.</AlertTitle></Alert>
        )}
        <div className="grid gap-4 md:grid-cols-2">{indexes.map((i) => <TrendState key={i.key} index={i} />)}</div>
        <h3 className="mt-6 mb-2 text-sm font-semibold">하락장에 보유하는 올웨더의 구성</h3>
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
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed text-muted-foreground">
          <li>그때그때의 지수 구성 종목으로 계산했고, 나중에 상장폐지된 종목도 들어 있습니다.</li>
          <li>지수와 올웨더에는 배당이 들어 있지만 종목에는 없습니다. 그래서 이 방법의 수익률은 실제보다 조금 낮게 나왔습니다.</li>
          <li>거래세와 수수료를 뺀 수익률입니다. 올웨더는 미국 ETF를 원화로 바꿔 계산했습니다.</li>
          <li>시세 출처: KRX(FinanceData/marcap), 네이버 증권, Yahoo Finance</li>
        </ul>
      </Section>
    </>
  )
}
