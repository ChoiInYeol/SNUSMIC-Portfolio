import type { Metadata } from "next"

import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Account } from "@/components/strategy/account"
import { Explorer } from "@/components/strategy/explorer"
import { LiveRecord } from "@/components/strategy/live-record"
import { Now } from "@/components/strategy/now"
import { Scoreboard } from "@/components/strategy/scoreboard"
import { StrategyNav } from "@/components/strategy/strategy-nav"
import { ideasData, navData, NEXT_SESSION, placeOf } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import { aheadOf, byYear, leadByStart } from "@/lib/performance"
import { fallsFrom, measure } from "@/lib/ranges"
import { STRATEGY } from "@/lib/sizing"

export const metadata: Metadata = {
  title: "전략",
  description: "리포트 듀얼 모멘텀 전략의 보유 종목과 수량, 백테스트, 공개 후 기록.",
}

export default function StrategyPage() {
  const { items, waiting, trend, decision, as_of, usdkrw, evidence, record, track } = ideasData, { dates, lines, costs } = navData, last = dates.length - 1
  // A fund is known by what it holds, which is also why it is here: its code leads.
  const placed = (i: (typeof items)[number]) => { const place = placeOf(i.market, i.ticker, i.name); return { ...i, ...place, rs: i.rs, name: place.name === i.reason ? i.ticker : place.name } }
  const own = lines[0]!, index = lines.find((l) => l.key === "KOSPI")!
  const whole = Object.fromEntries(lines.map((l) => [l.key, { ...measure(dates, l.values, 0, last)!, now: fallsFrom(l.values, 0).at(-1)! }]))
  const names = [...new Set(dates.map((day) => day.slice(0, 4)))]
  const years = lines.map(({ values, ...line }) => { const each = byYear(dates, values); return { ...line, years: names.map((year) => each[year]!), whole: whole[line.key]!.cagr!, mdd: whole[line.key]!.mdd } })

  return (
    <>
      <StrategyNav current="/strategy" />
      <PageHeader
        title={STRATEGY.name}
        description="코스피가 100일 평균보다 높으면 학회가 매수 의견을 낸 종목 가운데 가장 강한 20종목을, 낮으면 주식·채권·금·원자재에 나눠 담는 올웨더를 보유합니다."
        meta={`${date(as_of)} 종가 기준`}
      />
      <Now trend={trend} decision={decision} items={items.map(placed)} waiting={waiting.map(placed)} asOf={as_of} next={NEXT_SESSION} usdkrw={usdkrw} />

      <Section id="performance" title="백테스트 성과" description={`비용을 뺀 원화 기준입니다. 규칙은 ${date(evidence.made)}에 과거 결과를 보고 만들었으므로, 이 성과가 이어진다는 근거는 아닙니다.`}>
        <Explorer
          lines={lines.map(({ key, name, kind }) => ({ key, name, kind }))} whole={whole} span={[dates[0]!, dates[last]!]} made={evidence.made}
          opening={{ index: index.key, ahead: aheadOf(leadByStart(dates, own.values, index.values)) }} years={{ names, rows: years }}
        />
      </Section>

      <Section id="record" title="공개 후 기록" description={`${date(record.since)} 저녁부터의 판단대로 다음 거래일 시가에 매매한 모의 성과입니다. 비용을 반영하며, 앞으로의 근거는 이 기록뿐입니다.`}>
        <LiveRecord track={track} record={record} />
      </Section>

      <Account />

      <Section id="scores" title="다른 규칙과 비교" description="같은 생각을 더 단순하게 쓴 규칙들을 각자의 지수와 비교합니다.">
        <Scoreboard />
      </Section>

      <Section id="method" title="규칙과 비용">
        <dl className="grid max-w-4xl gap-x-8 gap-y-3 text-sm/relaxed sm:grid-cols-[8rem_1fr] [&_dd]:text-muted-foreground [&_dt]:font-medium">
          <dt>규칙</dt><dd className="max-sm:-mt-2">{STRATEGY.rule}</dd>
          <dt>매도</dt><dd className="max-sm:-mt-2">{STRATEGY.exit}</dd>
          <dt>적립식</dt><dd className="max-sm:-mt-2">1,000만원으로 시작해 매월 첫 거래일에 100만원을 넣고, 2년마다 월 납입액을 100만원씩 늘립니다.</dd>
          <dt>지수</dt><dd className="max-sm:-mt-2">배당을 재투자한 코스피, QQQ, SPY, KODEX 200입니다. 시총 상위 10은 매월 말 시가총액 상위 10종목을 같은 비중으로 보유합니다.</dd>
          <dt>비용</dt><dd className="max-sm:-mt-2">매도 거래세 {pct(costs.sell_tax_pct, 2, false)}, 매매 수수료와 슬리피지 {pct(costs.friction_pct, 2, false)}. 현금 이자는 연 {num(costs.cash_yield_pct)}%입니다.</dd>
        </dl>
      </Section>
    </>
  )
}
