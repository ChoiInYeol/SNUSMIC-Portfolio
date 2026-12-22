import type { Metadata } from "next"
import Link from "next/link"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { KpiList } from "@/components/kpi"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { GrowthChart } from "@/components/trend/growth-chart"
import { reportedTickers, trendData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import type { TrendIndex } from "@/lib/schemas"
import { monthDay, stateWord } from "@/lib/trend"

export const metadata: Metadata = {
  title: "지수 추세 전략",
  description: "추세장에는 지수 구성종목 중 RS 상위, 하락장에는 올웨더를 보유하는 전략의 백테스트.",
}

function IndexSection({ index: i }: { index: TrendIndex }) {
  const { test } = i
  const row = (key: string) => test.rows.find((r) => r.key === key)!
  const rule = row("rule"), bench = row("index")
  return (
    <Section id={i.key} title={i.name} description={`${date(test.start)}부터 ${date(test.end)}까지의 백테스트입니다. 지금은 ${stateWord(i.up)}입니다.`}>
      <div className="flex flex-col gap-6">
        <KpiList
          items={[
            { label: "CAGR", value: <Signed value={rule.cagr_pct} />, detail: `지수 ${pct(bench.cagr_pct)}` },
            { label: "MDD", value: pct(rule.mdd_pct), detail: `지수 ${pct(bench.mdd_pct)}` },
            { label: "초과수익 95% 구간", value: `${pct(rule.low, 0)}p ~ ${pct(rule.high, 0)}p`, detail: rule.low > 0 ? "0보다 큼" : "0을 포함해 입증 전" },
            { label: "주식 보유 기간", value: pct(test.invested_pct, 0, false), detail: `전환 ${num(test.switches)}회` },
          ]}
        />
        <GrowthChart name={i.name} dates={test.dates} on={test.on} curves={test.curves} />
        <div className="grid gap-6 lg:grid-cols-2 [&>*]:min-w-0">
          <div className="flex flex-col gap-2">
            <h3 className="text-sm font-semibold">무엇이 수익을 냈나</h3>
            <div className="rounded-xl border">
              <Table>
                <TableCaption className="sr-only">{i.name}: 전략 구성 요소를 바꾼 결과</TableCaption>
                <TableHeader>
                  <TableRow>
                    <TableHead scope="col">보유 방식</TableHead>
                    <TableHead scope="col" className="text-right">CAGR</TableHead>
                    <TableHead scope="col" className="text-right">MDD</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {test.rows.map((r) => (
                    <TableRow key={r.key} className={r.key === "index" ? "border-t-2" : undefined}>
                      <th scope="row" className={r.key === "rule" ? "p-2 text-left font-semibold break-keep" : "p-2 text-left font-normal break-keep"}>{r.name}</th>
                      <TableCell className={r.key === "rule" ? "text-right font-semibold" : "text-right"}>{pct(r.cagr_pct)}</TableCell>
                      <TableCell className="text-right">{pct(r.mdd_pct)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
            <p className="text-xs/relaxed break-keep text-muted-foreground">
              이평선, 종목 수, RS 하한, 판단 주기를 바꾼 {num(test.sweep.tried)}가지 중 {num(test.sweep.beat)}가지가 지수를 넘었습니다. CAGR 중앙값은 {pct(test.sweep.median_pct)}입니다. 기간 후반의 초과수익은 연 {pct(test.late_gap)}p입니다.
            </p>
          </div>
          <div className="flex flex-col gap-2">
            <h3 className="text-sm font-semibold">연도별 수익률</h3>
            <div className="max-h-88 overflow-y-auto rounded-xl border">
              <Table>
                <TableCaption className="sr-only">{i.name}: 전략, 지수, 올웨더의 연도별 수익률</TableCaption>
                <TableHeader className="sticky top-0 bg-background">
                  <TableRow>
                    <TableHead scope="col">연도</TableHead>
                    <TableHead scope="col" className="text-right">전략</TableHead>
                    <TableHead scope="col" className="text-right">지수</TableHead>
                    <TableHead scope="col" className="text-right">올웨더</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {[...test.years].reverse().map((y) => (
                    <TableRow key={y.year}>
                      <th scope="row" className="p-2 text-left font-normal tabular-nums">{y.year}</th>
                      <TableCell className="text-right"><Signed value={y.rule} digits={0} className={y.rule > y.index ? "font-semibold" : undefined} /></TableCell>
                      <TableCell className="text-right"><Signed value={y.index} digits={0} /></TableCell>
                      <TableCell className="text-right"><Signed value={y.parked} digits={0} /></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </div>
        </div>
        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">{i.up ? "보유 종목" : "추세장이었다면 샀을 종목"}</h3>
          <p className="text-xs text-muted-foreground">{date(i.decided)} 종가 기준이며 숫자는 {i.name} 안에서의 RS입니다. {monthDay(i.next)} 종가로 다시 고릅니다.</p>
          <ul className="grid grid-cols-2 gap-x-6 border-t text-sm sm:grid-cols-3 lg:grid-cols-4">
            {i.shares.map((s) => (
              <li key={s.ticker} className="flex items-baseline justify-between gap-2 border-b py-1.5">
                <span className="min-w-0 truncate"><StockName name={s.name} ticker={s.ticker} linked={reportedTickers.has(s.ticker)} /></span>
                <span className="font-semibold tabular-nums">{s.rs}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Section>
  )
}

export default function TrendPage() {
  const { indexes, parked, as_of } = trendData
  return (
    <>
      <nav aria-label="경로" className="mb-3 text-xs text-muted-foreground">
        <Link href="/strategy" className="tap-area underline-offset-4 hover:underline">전략</Link> / 지수 추세 전략
      </nav>
      <PageHeader
        title="지수 추세 전략"
        description="매월 마지막 거래일에 지수가 200일선 위면 구성종목 중 RS 80 이상이고 50일선과 200일선 위에 있는 상위 20종목을 5%씩 보유합니다. 아래면 올웨더를 보유합니다."
        meta={`${date(as_of)} 종가 기준. 올웨더: ${parked.map((p) => `${p.name} ${pct(p.weight_pct, p.weight_pct % 1 ? 1 : 0, false)}`).join(", ")}`}
      />
      {indexes.map((i) => <IndexSection key={i.key} index={i} />)}
      <Section id="notes" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed break-keep text-muted-foreground">
          <li>당시 지수 구성종목으로 계산했고 상장폐지된 종목도 포함합니다. 구성종목은 분기 말 기준입니다.</li>
          <li>개별 종목의 배당은 제외했고, 지수와 올웨더에는 분배금 재투자를 반영했습니다. 전략 수익률이 조금 낮게 나옵니다.</li>
          <li>거래세, 수수료, 슬리피지를 반영했습니다. 올웨더는 원화로 환산한 미국 ETF(SPY, TLT, IEF, GLD, DBC)입니다.</li>
          <li>자료 출처: KRX, 네이버 증권, FinanceData/marcap, Yahoo Finance</li>
        </ul>
      </Section>
    </>
  )
}
