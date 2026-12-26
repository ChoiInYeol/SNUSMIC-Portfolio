import type { Metadata } from "next"
import Link from "next/link"

import { Swatch } from "@/components/charts/time-chart"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { SectionNav } from "@/components/section-nav"
import { Signed } from "@/components/signed"
import { Account } from "@/components/strategy/account"
import { Explorer } from "@/components/strategy/explorer"
import { lookOf } from "@/components/strategy/lines"
import { Terms } from "@/components/strategy/terms"
import { navData, strategiesData, type FollowedStrategy } from "@/lib/data"
import { date, pct } from "@/lib/format"
import { aheadOf, byYear, leadByStart, pastOf } from "@/lib/performance"
import { fallsFrom, measure } from "@/lib/ranges"
import { holdsText } from "@/lib/sizing"
import { strategyPath } from "@/lib/strategies"

export const metadata: Metadata = {
  title: "두 전략 비교",
  description: "미국에서 수익률이 가장 높은 세 종목을 사는 전략과 듀얼 모멘텀 전략의 과거 수익률, 낙폭, 모의 계좌를 지수와 비교합니다.",
}

const { dates, costs } = navData, last = dates.length - 1
const lines = navData.lines.map((line) => ({ ...line, name: strategiesData.find((s) => s.key === line.key)?.short ?? line.name }))
const valuesOf = (key: string) => lines.find((l) => l.key === key)!.values

export default function StrategiesPage() {
  const whole = Object.fromEntries(lines.map((l) => [l.key, { ...measure(dates, l.values, 0, last)!, now: fallsFrom(l.values, 0).at(-1)! }]))
  const names = [...new Set(dates.map((day) => day.slice(0, 4)))]
  const years = lines.map(({ values, ...line }) => { const each = byYear(dates, values); return { ...line, years: names.map((year) => each[year]!), whole: whole[line.key]!.cagr!, mdd: whole[line.key]!.mdd } })
  const openings = Object.fromEntries(strategiesData.map((s) => [s.key, { index: s.index, made: s.evidence.made, ahead: aheadOf(leadByStart(dates, valuesOf(s.key), valuesOf(s.index))) }]))

  return (
    <>
      <SectionNav current="/strategy" />
      <PageHeader
        title="두 전략 비교"
        description="이 사이트는 성격이 다른 두 전략을 매일 계산해 함께 알립니다. 하나는 미국에서 수익률이 가장 높은 세 종목에 집중하고, 다른 하나는 지수가 오를 때만 스무 종목쯤에 나눠 투자합니다."
        meta={`${date(navData.as_of)} 종가 기준`}
      />

      <div className="grid gap-4 lg:grid-cols-2">{strategiesData.map((s) => <Summary key={s.key} strategy={s} />)}</div>

      <Section
        id="performance" title={`${names[0]}년부터의 백테스트`}
        description={`두 전략의 규칙은 ${date(strategiesData.map((s) => s.evidence.made).sort().at(-1))}까지 이 기간의 결과를 보고 정했습니다. 그래서 실제보다 좋게 나왔을 수 있고, 앞으로 쌓이는 기록으로만 확인할 수 있습니다.`}
      >
        <Explorer lines={lines.map(({ key, name, kind }) => ({ key, name, kind }))} whole={whole} span={[dates[0]!, dates[last]!]} openings={openings} years={{ names, rows: years }} />
      </Section>

      <Account />

      <Section id="method" title="계산 방법">
        <Terms rows={[
          ["비용", `팔 때 거래세 ${pct(costs.sell_tax_pct, 1, false)}, 사고팔 때마다 수수료 등 ${pct(costs.friction_pct, 1, false)}를 뺍니다. 양도소득세는 빼지 않았습니다.`],
          ["빠진 종목", "인수되거나 파산해 지금 거래되지 않는 미국 회사는 가격을 구할 수 없어 뺐습니다. 2020년에는 미국 후보 종목의 9%, 2025년에는 3%입니다. 그래서 실제보다 높게 나왔을 수 있습니다."],
          ["배당", "지수, 올웨더 ETF, 상위 3종목은 배당을 다시 투자했다고 보고 계산합니다. 듀얼 모멘텀이 산 종목의 배당은 넣지 않아 그만큼 낮게 나옵니다."],
          ["지수", "나스닥 100은 QQQ, S&P 500은 SPY, 코스피 200은 KODEX 200의 원화 수익률입니다."],
          ["시총 상위 10", "매월 말 시가총액이 가장 큰 10종목을 같은 비중으로 보유한 수익률입니다."],
          ["적립식", "1,000만원으로 시작해 매월 첫 거래일에 100만원을 넣고, 2년마다 매월 넣는 돈을 100만원씩 늘립니다."],
        ]} />
      </Section>
    </>
  )
}

/** One strategy in the figures that tell the two apart, in the same order on both cards. */
function Summary({ strategy: { key, name, what, rhythm, index, items } }: { strategy: FollowedStrategy }) {
  const own = pastOf(dates, valuesOf(key)), other = pastOf(dates, valuesOf(index)), beside = lines.find((l) => l.key === index)!.name
  const rows: [name: string, own: React.ReactNode, other: React.ReactNode][] = [
    ["2020~2023년 연평균", <Signed key="v" value={own.early} />, <Signed key="v" value={other.early} />],
    ["2024년부터 연평균", <Signed key="v" value={own.late} />, <Signed key="v" value={other.late} />],
    ["가장 크게 떨어진 폭", pct(own.mdd), pct(other.mdd)],
    ["하루에 10% 넘게 떨어진 날", `${own.crashes}일`, `${other.crashes}일`],
  ]
  return (
    <section aria-label={name} className="flex min-w-0 flex-col gap-4 rounded-xl border bg-card p-4 sm:p-5">
      <div className="flex flex-col gap-1.5">
        <h2 className="flex items-center gap-2 text-lg font-semibold tracking-tight"><Swatch {...lookOf({ key })} /><Link href={strategyPath(key)} className="tap-area underline-offset-4 hover:underline">{name}</Link></h2>
        <p className="text-sm/relaxed text-pretty text-muted-foreground">{what}</p>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        <dt className="text-muted-foreground">리밸런싱</dt><dd>{rhythm}</dd>
        <dt className="text-muted-foreground">현재 구성</dt><dd>{items.length <= 3 ? items.map((i) => i.name).join(", ") : holdsText(items)}</dd>
      </dl>
      <table className="mt-auto w-full text-sm tabular-nums">
        <caption className="sr-only">{name} 전략과 {beside}의 과거 성적</caption>
        <thead className="text-xs text-muted-foreground"><tr className="border-b [&>th]:pb-1.5 [&>th]:font-normal"><td /><th scope="col" className="text-right">이 전략</th><th scope="col" className="w-24 text-right">{beside}</th></tr></thead>
        <tbody>{rows.map(([label, mine, others]) => <tr key={label} className="border-b last:border-b-0 [&>*]:py-1.5"><th scope="row" className="text-left font-normal text-muted-foreground">{label}</th><td className="text-right font-semibold">{mine}</td><td className="text-right">{others}</td></tr>)}</tbody>
      </table>
      <p className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
        <Link href={strategyPath(key)} className="tap-area font-medium text-primary underline-offset-4 hover:underline">지금 살 종목과 규칙</Link>
        <Link href="/strategy/goal" className="tap-area font-medium text-primary underline-offset-4 hover:underline">목표 금액에 닿을 확률</Link>
      </p>
    </section>
  )
}
