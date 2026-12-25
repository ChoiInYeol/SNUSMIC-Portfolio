import type { Metadata } from "next"

import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Account } from "@/components/strategy/account"
import { Explorer } from "@/components/strategy/explorer"
import { LiveRecord } from "@/components/strategy/live-record"
import { Now } from "@/components/strategy/now"
import { SectionNav } from "@/components/section-nav"
import { ideasData, navData, NEXT_SESSION, placeOf } from "@/lib/data"
import { date, pct } from "@/lib/format"
import { aheadOf, byYear, leadByStart } from "@/lib/performance"
import { fallsFrom, measure } from "@/lib/ranges"
import { STRATEGY } from "@/lib/sizing"

export const metadata: Metadata = {
  title: "전략",
  description: "듀얼 모멘텀 전략의 보유 종목과 수량, 매수 대기 종목, 과거 백테스트와 공개 후 수익률.",
}

export default function StrategyPage() {
  const { items, waiting, trend, decision, as_of, usdkrw, evidence, record, track, indices } = ideasData, { dates, lines, costs } = navData, last = dates.length - 1
  // A fund is known by what it holds, which is also why it is here: its code leads.
  const placed = (i: (typeof items)[number]) => { const place = placeOf(i.market, i.ticker, i.name); return { ...i, ...place, rs: i.rs, name: place.name === i.reason ? i.ticker : place.name } }
  const own = lines[0]!, index = lines.find((l) => l.key === "KOSPI")!
  const whole = Object.fromEntries(lines.map((l) => [l.key, { ...measure(dates, l.values, 0, last)!, now: fallsFrom(l.values, 0).at(-1)! }]))
  const names = [...new Set(dates.map((day) => day.slice(0, 4)))]
  const years = lines.map(({ values, ...line }) => { const each = byYear(dates, values); return { ...line, years: names.map((year) => each[year]!), whole: whole[line.key]!.cagr!, mdd: whole[line.key]!.mdd } })

  return (
    <>
      <SectionNav current="/strategy" />
      <PageHeader
        title={STRATEGY.name}
        description="S&P 500, 나스닥 100, 코스피 200, 코스닥 150 종목과 대학 투자학회가 추천한 종목 가운데 최근 1년 동안 가장 많이 오른 20종목을 보유합니다. 지수가 100일선보다 낮은 나라의 종목은 사지 않고, 남는 돈은 미국 주식, 채권, 금, 원자재 ETF에 나눠 담습니다(올웨더)."
        meta={<>{date(as_of)} 종가 기준. <a href="#rules" className="tap-area underline underline-offset-4">규칙 전체 보기</a></>}
      />
      <Now trend={trend} markets={trend.markets.map((m) => ({ ...m, close: indices[m.index][1].close }))} decision={decision} items={items.map(placed)} waiting={waiting.map(placed)} asOf={as_of} next={NEXT_SESSION} usdkrw={usdkrw} />

      <Section
        id="performance" title={`${names[0]}년부터의 백테스트`}
        description={`규칙은 ${date(evidence.made)}에 과거 결과를 보고 정했습니다. 그래서 이 수익률은 계산일 뿐이고, 아래의 공개 후 수익률만 근거가 됩니다.${evidence.low > 0 ? "" : " 앞으로도 코스피를 이긴다고 볼 만큼 차이가 크지는 않습니다."}`}
      >
        <Explorer
          lines={lines.map(({ key, name, kind }) => ({ key, name, kind }))} whole={whole} span={[dates[0]!, dates[last]!]} made={evidence.made}
          opening={{ index: index.key, ahead: aheadOf(leadByStart(dates, own.values, index.values)) }} years={{ names, rows: years }}
        />
      </Section>

      <Section id="record" title="공개 후 수익률" description={`${record.since ? `${date(record.since)} 저녁부터 ` : ""}판단할 때마다 다음 거래일 시가에 사고팔았다고 보고, 비용을 빼고 원화로 계산합니다.`}>
        <LiveRecord track={track} record={record} />
      </Section>

      <Account />

      <Section id="rules" title="규칙">
        <Terms rows={STRATEGY.steps} />
      </Section>

      <Section id="method" title="계산 방법">
        <Terms rows={[
          ["비용", `팔 때 거래세 ${pct(costs.sell_tax_pct, 1, false)}, 사고팔 때마다 수수료 등 ${pct(costs.friction_pct, 1, false)}를 뺍니다.`],
          ["빠진 종목", "인수되거나 파산해 지금 거래되지 않는 미국 회사는 가격을 구할 수 없어 뺐습니다. 2020년에는 미국 후보 종목의 9%, 2025년에는 3%입니다. 그래서 실제보다 높게 나왔을 수 있습니다."],
          ["배당", "지수와 올웨더 ETF는 배당을 다시 투자했다고 보고 계산합니다. 전략이 산 개별 종목의 배당은 넣지 않아 그만큼 낮게 나옵니다."],
          ["지수", "나스닥 100은 QQQ, S&P 500은 SPY, 코스피 200은 KODEX 200의 원화 수익률입니다."],
          ["시총 상위 10", "매월 말 시가총액이 가장 큰 10종목을 같은 비중으로 보유한 수익률입니다."],
          ["적립식", "1,000만원으로 시작해 매월 첫 거래일에 100만원을 넣고, 2년마다 매월 넣는 돈을 100만원씩 늘립니다."],
        ]} />
      </Section>
    </>
  )
}

/** Names and what they mean, side by side where there is room. */
const Terms = ({ rows }: { rows: readonly (readonly [name: string, text: string])[] }) => (
  <dl className="grid max-w-4xl gap-x-8 gap-y-3 text-sm/relaxed sm:grid-cols-[6.5rem_1fr]">
    {rows.map(([name, text]) => <div key={name} className="contents"><dt className="font-medium">{name}</dt><dd className="text-pretty text-muted-foreground max-sm:-mt-2.5">{text}</dd></div>)}
  </dl>
)
