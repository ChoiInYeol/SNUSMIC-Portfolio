import type { Metadata } from "next"

import { Combinations } from "@/components/growth/combinations"
import { Conditions } from "@/components/growth/conditions"
import { fullOf } from "@/components/growth/shades"
import { YearRows, type YearGroup, type YearLine } from "@/components/lab/year-rows"
import { used } from "@/components/lab/yearly-picks"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { SectionNav } from "@/components/section-nav"
import { distances, place, regions, turned, type Place } from "@/lib/closeness"
import { factoryData, growthData } from "@/lib/data"
import { besideIndex } from "@/lib/factory"
import { date, num, pct } from "@/lib/format"
import type { Growth } from "@/lib/schemas"

export const metadata: Metadata = {
  title: "신호 조합",
  description: "어떤 신호를 섞어 종목을 골라야 했는지, 그 조합이 해마다 코스피보다 나았는지 계산한 결과.",
}

type Effect = Growth["effects"][number]
const AVERAGE = "모든 값의 평균" // what a choice among more than two is measured against
const CHANGED: [string, string, string] = ["높았습니다", "낮았습니다", "달라지지 않았습니다"]
/** Said of a difference that one year made: without it less than half is left. */
const alone = (e: Effect) => (e.most.rest * Math.sign(e.gap) < Math.abs(e.gap) / 2 ? ` 다만 ${e.most.year}년 한 해를 빼면 차이는 연 ${pct(e.most.rest)}p입니다.` : "")

export default function GrowthPage() {
  const d = growthData, calendar = { years: d.years, index_years: d.index_years, states: d.states }
  const choices = d.combos.map((c) => c.at), far = distances(choices)
  const places = turned(place(far), d.combos.map((c) => c.gap), d.combos.map((c) => c.states[0]!)).map(([x, y]): Place => [Number(x.toFixed(2)), Number(y.toFixed(2))])

  const noteOf = (axis: string) => d.axes.find((a) => a.name === axis)!.note, largest = (list: Effect[]) => list.reduce((a, b) => (Math.abs(b.gap) > Math.abs(a.gap) ? b : a))
  const line = (e: Effect, name: string, note?: string): YearLine => ({ key: `${e.axis}-${e.value}`, name, note, gap: e.gap, count: `${d.years.length}년 중 ${e.helped}년`, years: e.years, states: e.states })
  const moved = (e: Effect) => e.years.reduce((sum, v) => sum + Math.abs(v), 0), byMoved = (a: Effect, b: Effect) => moved(b) - moved(a)

  const signals = d.effects.filter((e) => e.signal).sort((a, b) => b.gap - a.gap), helpful = signals.filter((e) => e.gap > 0), best = helpful[0], full = fullOf(signals.flatMap((e) => e.years))
  const others = d.effects.filter((e) => !e.signal).sort(byMoved), main = largest(others)
  const axesOf = (list: Effect[]) => [...new Set(list.map((e) => e.axis))], linesOf = (axis: string) => d.effects.filter((e) => e.axis === axis)
  const pairs = axesOf(others.filter((e) => e.against !== AVERAGE)), wide = axesOf(others.filter((e) => e.against === AVERAGE))
  const groups: YearGroup[] = [
    { key: "pairs", lines: pairs.flatMap((axis) => linesOf(axis).map((e, i) => ({ ...line(e, axis, i ? undefined : noteOf(axis)), choice: used(e.against) ? `'${e.against}' 대신 '${e.value}'` : undefined }))) },
    ...wide.map((axis) => ({ key: axis, name: axis, note: `${noteOf(axis)} 전체 조합의 평균과 비교했습니다.`, lines: linesOf(axis).map((e) => line(e, e.value)) })),
  ].filter((g) => g.lines.length > 0)
  const beside = main.against === AVERAGE ? `'${main.value}' 조건을 쓴 조합은 전체 조합의 평균보다` : used(main.against) ? `'${main.value}' 조건을 쓴 조합은 '${main.against}'인 조합보다` : "이 조건을 쓴 조합은 쓰지 않은 조합보다"

  return (
    <>
      <SectionNav current="/strategy/growth" />
      <PageHeader
        title="신호 조합"
        description={[
          `살 종목을 고를 때 어떤 신호를 섞어야 했는지, 그게 해마다 통했는지를 신호와 매매 조건의 조합 ${num(d.settings)}가지로 계산했습니다.`,
          `${d.years[0]}년부터 수익률을 높인 신호는 ${signals.length}가지 중 ${helpful.length ? `${helpful.length}가지(${helpful.map((e) => e.axis).join(", ")})입니다` : "하나도 없었습니다"}.`,
          best && `효과가 가장 컸던 '${best.axis}' 신호는 수익률을 연 ${pct(best.gap, 1, false)}p 높였고, ${d.years.length}년 중 ${best.helped}년 효과가 있었습니다.${best.sure ? "" : " 다만 이 정도 차이는 우연히도 생길 수 있습니다."}`,
        ].filter(Boolean).join(" ")}
        meta={`${d.pool} 중에서 골라 ${date(d.as_of)}까지의 시세로 계산`}
      />

      <Section id="map" className="mt-0" title="조합 지도" description="점 하나가 조합 하나입니다. 가까울수록 조건이 비슷하고, 선으로 이어진 두 조합은 조건 하나만 다릅니다. 빨간 점은 코스피보다 수익률이 높았던 조합, 파란 점은 낮았던 조합입니다.">
        <Combinations combos={d.combos} axes={d.axes} calendar={calendar} until={d.until} all={d.all} learned={factoryData.learn_years} places={places} parts={regions(choices, places).map(({ axis, value }) => ({ axis, value }))} />
      </Section>

      <Section
        id="signals" title="신호별 효과"
        description="그 신호를 쓴 조합의 평균 수익률이 쓰지 않은 조합보다 얼마나 높거나 낮았는지입니다. 빨간 칸은 도움이 된 해, 파란 칸은 손해가 된 해이고, 진할수록 차이가 큽니다. 칸을 가리키거나 누르면 그해의 값이 나옵니다."
      >
        <YearRows
          caption="신호별 수익률 변화" calendar={calendar} full={full} withStates heads={{ name: "신호", gap: "수익률 변화(연)", count: "수익률이 높아진 해" }}
          groups={[{ key: "signals", lines: signals.map((e) => line(e, e.axis, noteOf(e.axis))) }]}
        />
      </Section>

      <Section
        id="conditions" title="매매 조건별 효과"
        description={`신호 말고 매매 방법을 정하는 조건입니다. 수익률을 가장 크게 바꾼 조건은 '${main.axis}'입니다. ${beside} ${besideIndex(main.gap, "연 ", CHANGED)}.${alone(main)}`}
      >
        <Conditions groups={groups} first={2} calendar={calendar} full={full} />
      </Section>

      <Section id="notes" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed text-muted-foreground">
          <li>신호와 조건의 목록은 이 기간의 시장을 본 뒤에 정했습니다. 그래서 조합의 성적이 실제보다 좋게 나왔을 수 있습니다.</li>
          <li>인수되거나 파산해 지금 거래되지 않는 미국 회사는 가격을 구할 수 없어 뺐습니다. 이 때문에도 실제보다 좋게 나왔을 수 있습니다.</li>
          <li>코스피에는 배당이 들어 있지만 종목에는 없습니다. 거래세와 수수료를 뺀 수익률입니다.</li>
        </ul>
      </Section>
    </>
  )
}
