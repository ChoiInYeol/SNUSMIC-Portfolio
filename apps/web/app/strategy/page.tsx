import type { Metadata } from "next"
import Link from "next/link"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { Scoreboard } from "@/components/strategy/scoreboard"
import { WealthExplorer } from "@/components/strategy/wealth-explorer"
import { strategyData } from "@/lib/data"
import { date, num, pct, ratio } from "@/lib/format"

export const metadata: Metadata = {
  title: "전략",
  description: "지수 추세 전략과 학회 리포트 전략의 백테스트.",
}

const SCENARIO: Record<string, string> = {
  baseline: "기본",
  exclude_top_1: "수익 1위 종목 제외",
  exclude_top_3: "수익 상위 3종목 제외",
  exclude_top_5: "수익 상위 5종목 제외",
  delay_1: "매수 1거래일 지연",
  delay_3: "매수 3거래일 지연",
  delay_5: "매수 5거래일 지연",
}
const years = (p: { start: string; end: string }) => `${p.start.slice(0, 4)}~${p.end.slice(0, 4)}`

export default function StrategyPage() {
  const d = strategyData
  const { portfolio: book, wealth, robustness, costs } = d
  const benchmarks = Object.entries(wealth.benchmarks).map(([key, b]) => ({ key, label: b.label, values: b.values }))
  // Equal to two decimals: the one the model book follows comes first.
  const ranked = [...d.strategies].sort((a, b) => b.in_sample.sharpe - a.in_sample.sharpe || Number(b.key === d.headline) - Number(a.key === d.headline))
  const significant = d.strategies.filter((s) => s.deflated_significant).length

  return (
    <>
      <PageHeader
        title="전략"
        description="지수 추세 전략과 학회 매수 리포트로 운용하는 전략의 백테스트입니다."
        meta={<>{date(d.as_of)} 종가 기준. <Link href="/strategy/growth" className="tap-area underline underline-offset-4">리포트 전략 가계도</Link>, <Link href="/strategy/trend" className="tap-area underline underline-offset-4">지수 추세 전략</Link>, <Link href="/lab/factory" className="tap-area underline underline-offset-4">알파 팩토리</Link>, <Link href="/lab" className="tap-area underline underline-offset-4">실험과 과최적화 검사</Link></>}
      />

      <Section id="scores" className="mt-0" title="전략 비교">
        <Scoreboard />
      </Section>

      <Section id="top" title="리포트 추종 전략" description={`표본 내(${years(ranked[0]!.in_sample)}) 샤프 비율 순. 적립 대비는 최종 평가액 배수입니다.`}>
        <ol className="grid gap-3 md:grid-cols-2">
          {ranked.map((s) => (
            <li key={s.key} className="flex flex-col gap-3 rounded-xl border bg-card p-4">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="font-semibold tracking-tight">{s.name}</h3>
                {s.key === book.strategy && <Link href="/portfolio" className="tap-area text-xs text-muted-foreground underline-offset-2 hover:underline">모델 포트폴리오</Link>}
              </div>
              <p className="text-xs/relaxed break-keep text-muted-foreground">{s.rule}</p>
              <dl className="grid grid-cols-3 gap-2">
                <div className="flex flex-col gap-0.5">
                  <dt className="text-xs text-muted-foreground">CAGR</dt>
                  <dd className="text-lg font-semibold"><Signed value={s.full.cagr_pct} /></dd>
                </div>
                <div className="flex flex-col gap-0.5">
                  <dt className="text-xs text-muted-foreground">MDD</dt>
                  <dd className="text-lg font-semibold tabular-nums">{pct(s.full.mdd_pct)}</dd>
                </div>
                <div className="flex flex-col gap-0.5">
                  <dt className="text-xs text-muted-foreground">샤프 (표본 내 / 외)</dt>
                  <dd className="text-lg font-semibold tabular-nums">
                    {s.in_sample.sharpe.toFixed(2)}
                    <span className="text-sm font-normal text-muted-foreground"> / {s.out_of_sample.sharpe.toFixed(2)}</span>
                  </dd>
                </div>
              </dl>
              <dl className="mt-auto grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 border-t pt-3 text-xs">
                {benchmarks.map((b) => {
                  const vs = s.vs_dca[b.key]
                  return (
                    <div key={b.key} className="contents">
                      <dt className="text-muted-foreground">{b.label} 적립 대비</dt>
                      <dd className={vs != null && vs >= 1 ? "text-right font-semibold tabular-nums" : "text-right tabular-nums"}>{ratio(vs)}</dd>
                    </div>
                  )
                })}
              </dl>
            </li>
          ))}
        </ol>
      </Section>

      <Section
        id="wealth"
        title="적립식 비교"
        description="리포트 추종 전략과 지수에 같은 금액을 적립한 결과입니다. 1,000만원으로 시작해 매월 100만원, 2년마다 100만원씩 늘려 적립합니다. 지수는 배당 재투자 ETF(QQQ, SPY, KODEX 200)이며 모두 원화 기준입니다."
      >
        <WealthExplorer
          dates={wealth.dates}
          contributed={wealth.contributed}
          benchmarks={benchmarks}
          strategies={d.strategies.map((s) => ({ key: s.key, label: s.name, family: s.family, values: wealth.strategies[s.key] ?? [] }))}
          families={d.families}
          initial={ranked.map((s) => s.key)}
        />
      </Section>

      <Section id="yearly" title="연도별 수익률" description={`${d.yearly.years.at(-1)}년은 ${date(d.as_of)}까지입니다.`}>
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">전략별 연도별 수익률</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">전략</TableHead>
                {d.yearly.years.map((y) => <TableHead key={y} scope="col" className="text-right tabular-nums">{y}</TableHead>)}
              </TableRow>
            </TableHeader>
            <TableBody>
              {ranked.map((s) => (
                <TableRow key={s.key}>
                  <th scope="row" className="p-2 text-left font-medium whitespace-nowrap">{s.name}</th>
                  {d.yearly.years.map((y) => <TableCell key={y} className="text-right"><Signed value={d.yearly.returns[s.key]?.[String(y)]} /></TableCell>)}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section
        id="robustness"
        title="민감도"
        description={`모델 포트폴리오에서 수익 상위 종목을 빼거나 매수를 늦춘 결과입니다. 수익 상위 5종목이 전체 이익의 ${pct(robustness.top5_positive_pnl_share_pct, 1, false)}를 차지합니다.`}
      >
        <div className="max-w-2xl rounded-xl border">
          <Table>
            <TableCaption className="sr-only">모델 포트폴리오의 민감도</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">조건</TableHead>
                <TableHead scope="col" className="text-right">CAGR</TableHead>
                <TableHead scope="col" className="text-right">MDD</TableHead>
                <TableHead scope="col" className="text-right">샤프</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {robustness.scenarios.map((s) => (
                <TableRow key={s.id}>
                  <th scope="row" className="p-2 text-left font-medium">{SCENARIO[s.id] ?? s.id}</th>
                  <TableCell className="text-right"><Signed value={s.cagr_pct} /></TableCell>
                  <TableCell className="text-right tabular-nums">{pct(s.mdd_pct)}</TableCell>
                  <TableCell className="text-right tabular-nums">{s.sharpe.toFixed(2)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section id="method" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed break-keep text-muted-foreground">
          <li>매도 시 거래세 {pct(costs.sell_tax_pct, 2, false)}, 매매 시 수수료와 슬리피지 {pct(costs.friction_pct, 2, false)}를 반영했습니다. 현금 이자는 연 {num(costs.cash_yield_pct)}%입니다.</li>
          <li>여러 전략을 시험해 고른 결과라 샤프 비율이 실제보다 높을 수 있습니다. 이를 보정하면 통계적으로 유의한 전략은 {d.strategies.length}개 중 {significant}개입니다.</li>
          <li>표본 외({years(ranked[0]!.out_of_sample)}) 성적도 연구하면서 이미 확인한 값입니다.</li>
        </ul>
      </Section>
    </>
  )
}
