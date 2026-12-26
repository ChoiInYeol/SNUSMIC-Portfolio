import type { Metadata } from "next"

import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { SectionNav } from "@/components/section-nav"
import { Goal } from "@/components/strategy/goal"
import { oddsLines } from "@/lib/data"
import { date, pct } from "@/lib/format"
import { oddsOf, USUAL } from "@/lib/odds"

export const metadata: Metadata = {
  title: "목표 금액",
  description: "지금 가진 돈과 매월 저축하는 돈으로 목표 금액에 닿을 확률을 두 전략과 지수로 나눠 계산합니다.",
}

export default function GoalPage() {
  const { lines, from, to } = oddsLines, yearly = (key: string) => { const { months } = lines.find((l) => l.key === key)!; return pct((Math.exp((12 * months.reduce((sum, v) => sum + v, 0)) / months.length) - 1) * 100, 0, false) }
  return (
    <>
      <SectionNav current="/strategy/goal" />
      <PageHeader
        title="목표 금액에 닿을 확률"
        description="지금 가진 돈과 매월 저축할 돈을 넣으면, 두 전략과 지수로 투자했을 때 목표 금액에 닿을 확률과 남는 돈을 보여 줍니다."
        meta="입력한 금액은 이 기기에만 남고 어디로도 보내지 않습니다."
      />
      <Goal lines={lines} usual={oddsOf(lines, USUAL)} />
      <Section id="notes" title="계산 방법">
        <ul className="flex max-w-4xl list-disc flex-col gap-1.5 ps-4 text-sm/relaxed text-pretty text-muted-foreground">
          <li>{date(from)}부터 {date(to)}까지 {lines[0]!.months.length}개월의 원화 수익률에서 석 달씩 무작위로 뽑아 이어 붙이는 일을 10,000번 되풀이했습니다. 세금을 뺀 돈이 한 번이라도 목표 금액을 넘으면 닿은 것으로 셉니다.</li>
          <li>이 기간은 주식이 많이 오른 때입니다. 나스닥 100은 연 {yearly("NASDAQ100")}, 코스피는 연 {yearly("KOSPI")} 올랐습니다. 그만큼 오르지 않을 때는 &#39;그 절반만큼&#39;을 눌러 보세요.</li>
          <li>세금은 두 전략이 해마다 이익에서 250만원을 뺀 금액의 22%, 나스닥 100과 S&P 500 ETF는 팔 때 한 번 같은 세율로 뺐습니다. 듀얼 모멘텀이 산 국내 종목의 이익에는 실제로 세금이 없어 조금 낮게 나옵니다.</li>
          <li>지난 {Math.round(lines[0]!.months.length / 12)}년을 다시 섞은 것이라, 그동안 없던 큰 하락은 들어 있지 않습니다. 기간을 길게 잡을수록 믿기 어렵습니다.</li>
        </ul>
      </Section>
    </>
  )
}
