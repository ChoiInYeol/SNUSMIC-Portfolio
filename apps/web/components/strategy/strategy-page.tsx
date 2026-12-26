import Link from "next/link"

import { KpiList } from "@/components/kpi"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { SectionNav } from "@/components/section-nav"
import { Signed } from "@/components/signed"
import { candidateOf, ideasData, navData, placeOf, strategyOf } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import { pastOf } from "@/lib/performance"
import { INSTRUMENTS } from "@/lib/prices/instruments"
import type { Purchase } from "@/lib/schemas"
import { strategyPath, type StrategyKey } from "@/lib/strategies"

import { LiveRecord } from "./live-record"
import { Now } from "./now"
import { Terms } from "./terms"

const LINK = "tap-area text-sm font-medium text-primary underline-offset-4 hover:underline"
const named = (p: Purchase) => ({ ...p, name: placeOf(p.market, p.ticker, p.name).name })

/** One followed strategy: what to do with it now, what it did, and its rules. Both have the same page. */
export function StrategyPage({ of }: { of: StrategyKey }) {
  const strategy = strategyOf(of), { key, name, what, market, as_of, next, trades, trend, items, signal, leaving, sold, waiting, rules, cautions, evidence, record } = strategy
  const lineOf = (line: string) => pastOf(navData.dates, navData.lines.find((l) => l.key === line)!.values), own = lineOf(key), index = lineOf(strategy.index), beside = INSTRUMENTS[strategy.index].name
  const first = navData.dates[0]!.slice(0, 4)
  return (
    <>
      <SectionNav current={strategyPath(of)} />
      <PageHeader title={name} description={what} meta={<>{date(as_of)} 종가 기준. <a href="#rules" className="tap-area underline underline-offset-4">규칙 전체 보기</a></>} />
      <Now strategy={{
        key, market, as_of, next, trades, trend, items: items.map(candidateOf), waiting: waiting.map(candidateOf), indices: ideasData.indices, usdkrw: ideasData.usdkrw,
        signal, leaving: leaving.map(named), sold: { ...sold, picks: sold.picks.map(named) }, published: record.since ?? as_of,
      }} />

      <Section
        id="past" title={`${first}년부터의 백테스트`} action={<Link href={`/strategy?of=${key}#performance`} className={LINK}>차트로 비교하기</Link>}
        description={`규칙은 ${date(evidence.made)}에 이 기간의 결과를 보고 정했으니 앞으로의 수익률은 이보다 낮을 수 있${evidence.low < 0 ? `고, ${beside}보다 앞선 폭은 우연일 수 있습니다` : "습니다"}. 비용을 뺀 원화 수익률입니다.`}
      >
        <KpiList items={[
          { label: "2020~2023년 연평균(CAGR)", value: <Signed value={own.early} />, detail: `${beside} ${pct(index.early)}` },
          { label: "2024년부터 연평균(CAGR)", value: <Signed value={own.late} />, detail: `${beside} ${pct(index.late)}` },
          { label: "가장 크게 떨어진 폭(MDD)", value: pct(own.mdd), detail: `${beside} ${pct(index.mdd)}. 지금은 최고점보다 ${pct(Math.abs(own.now), 1, false)} 낮음` },
          { label: "하루에 10% 넘게 떨어진 날", value: `${num(own.crashes)}일`, detail: `${beside} ${num(index.crashes)}일` },
        ]} />
      </Section>

      <Section id="record" title="공개 후 수익률" description={`${record.since ? `${date(record.since)} 종가부터 ` : ""}리밸런싱할 때마다 다음 거래일 시가에 사고팔았다고 보고, 비용을 빼고 원화로 계산합니다.`}>
        <LiveRecord strategy={strategy} />
      </Section>

      <Section id="rules" title="규칙">
        <Terms rows={rules} />
      </Section>

      <Section id="cautions" title="따라 하기 전에 알아 둘 점">
        <ul className="flex max-w-4xl list-disc flex-col gap-1.5 ps-4 text-sm/relaxed text-pretty text-muted-foreground">{cautions.map((text) => <li key={text}>{text}</li>)}</ul>
      </Section>
    </>
  )
}
