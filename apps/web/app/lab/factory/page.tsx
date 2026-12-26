import type { Metadata } from "next"

import { HeatTable } from "@/components/charts/heat-table"
import { TimeChart, type TimeSeries } from "@/components/charts/time-chart"
import { fullOf } from "@/components/growth/shades"
import { CHOOSING, ChoiceMethods } from "@/components/lab/choice-methods"
import { StateDots } from "@/components/lab/state-dots"
import { StrategyFiles } from "@/components/lab/strategy-files"
import { used, YearlyPicks } from "@/components/lab/yearly-picks"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { SectionNav } from "@/components/section-nav"
import { factoryData, growthData } from "@/lib/data"
import { besideIndex, changesPerYear, spanText, worstYear } from "@/lib/factory"
import { date, num, pct, REPO_URL } from "@/lib/format"
import type { Factory } from "@/lib/schemas"

export const metadata: Metadata = {
  title: "알파 팩토리",
  description: "과거 성적이 좋았던 매매 조건을 해마다 골라 투자했다면 어땠을지 계산한 결과.",
}

const LOOKS: Record<string, Pick<TimeSeries, "color" | "dash" | "width">> = {
  five: { color: "--chart-3", width: 3 }, rule: { color: "--chart-1", width: 2 }, KOSPI: { color: "--foreground", width: 2 }, SP500: { color: "--muted-foreground", dash: "dashed", width: 1 },
}
const CHOSEN = "해마다 고른 조건" // one name for the first method, wherever it stands beside others
const LUCK = "해마다 차이가 들쭉날쭉해 우연일 수 있습니다.", NO_LUCK = "우연으로 보기 어려운 차이입니다."
const moved = (value: number) => `${pct(Math.abs(value), 1, false)} ${value < 0 ? "내렸" : "올랐"}`

export default function FactoryPage() {
  const d = factoryData, way = (key: Factory["methods"][number]["key"]) => d.methods.find((m) => m.key === key)!
  const five = way("five"), rule = way("rule"), none = way("mix"), index = way("KOSPI"), abroad = way("SP500")
  const first = d.years[0]!, last = d.years.at(-1)!, choosing = d.methods.filter((m) => CHOOSING.includes(m.key)), better = choosing.filter((m) => m.cagr > none.cagr)
  const names: Record<string, string> = { five: CHOSEN, SP500: `${abroad.name} (원화)` }, late = d.strategies.some((s) => s.made && s.name === rule.name)
  const answer = `연 ${pct(Math.abs(five.gap), 1, false)}p는 ${!five.sure ? "우연히 생길 수 있는 차이라, 과거 성적으로 고르는 것이 도움이 된다고 보기는 어렵습니다" : five.gap > 0 ? "우연으로 보기 어려운 차이라, 과거 성적으로 고르는 것이 도움이 됐습니다" : "우연으로 보기 어려운 차이라, 과거 성적으로 고른 것이 오히려 손해였습니다"}.`
  const worst = worstYear(d.years, five.years), missing = d.strategies.some((s) => s.years.includes(null))
  const out = d.picks.find((p) => p.year === worst?.year)?.out // shares the choice did not hold while the KOSPI rose are part of the reason
  const returns = (gaps: number[]) => gaps.map((gap, i) => d.index_years[i]! + gap)

  // Two years weigh so much that the ones before them are told alone as well: ahead for long, then behind in every year since.
  const { until } = d, later = d.years.filter((year) => year > until.year), since = spanText({ from: later[0] ?? last, to: last })
  const turned = until.gap > 0 && later.length > 0 && later.every((year) => five.years[d.years.indexOf(year)]! < 0)
  const times = (key: string, at: number) => `${num(d.curves.lines.find((l) => l.key === key)!.values.at(at)! / 100, 2)}배`, turn = d.curves.dates.filter((day) => Number(day.slice(0, 4)) <= until.year).length - 1

  const ahead = d.states.map((state, i) => ({ state, of: d.strategies.filter((s) => s.states[i] !== null).length, n: d.strategies.filter((s) => (s.states[i] ?? 0) > 0).length, until: until.files[i]! })).sort((a, b) => b.n / b.of - a.n / a.of)
  const best = ahead[0]!, poorest = ahead.at(-1)!, shaky = later.length ? [best, poorest].filter((a) => Math.abs(a.until.ahead / a.until.of - a.n / a.of) >= 0.25) : []
  const signals = d.picks[0]!.setting.filter((c) => c.signal).map((c) => c.name).filter((name) => d.picks.every((p) => used(p.setting.find((c) => c.name === name)!.value)))

  return (
    <>
      <SectionNav current="/lab/factory" />
      <PageHeader
        title="알파 팩토리"
        description={`과거 성적이 좋았던 방법을 고르면 앞으로도 좋을지 계산했습니다. ${first}년부터 해마다 그 전 ${d.learn_years}년 성적이 가장 좋았던 매매 조건을 골라 1년씩 투자했다면 수익률은 연 ${pct(five.cagr, 1, false)}, 코스피보다 ${besideIndex(five.gap, "연 ", ["높았습니다", "낮았습니다", "높지도 낮지도 않았습니다"])}. ${turned ? `${until.year}년까지는 연 ${pct(until.gap, 1, false)}p 높았지만 ${since}에는 코스피보다 낮았습니다. ` : ""}${answer}`}
        meta={`${date(d.as_of)}까지의 시세로 계산`}
      />

      <Section id="course" className="mt-0" title="해마다 조건을 다시 고른 결과">
        <div className="flex flex-col gap-8">
          <div className="grid gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_21rem]">
            <div className="flex flex-col gap-5 lg:order-last">
              <div className="flex flex-col gap-1">
                <p className="text-xs text-muted-foreground">{first}~{last}년 {CHOSEN}, 코스피보다</p>
                <p className={five.gap > 0 ? "text-3xl font-bold tracking-tight text-up tabular-nums" : "text-3xl font-bold tracking-tight text-down tabular-nums"}>{besideIndex(five.gap)}</p>
                <p className="text-xs/relaxed text-muted-foreground">{five.sure ? NO_LUCK : LUCK}</p>
              </div>
              <table className="w-full text-xs tabular-nums [&_td]:py-1.5 [&_td]:text-right [&_th]:py-1.5 [&_th]:font-normal [&_tr]:border-b">
                <caption className="sr-only">{CHOSEN}과 코스피의 성과</caption>
                <thead className="text-muted-foreground"><tr><td /><th scope="col" className="text-right">고른 조건</th><th scope="col" className="ps-3 text-right">코스피</th></tr></thead>
                <tbody>
                  <tr><th scope="row" className="text-left text-muted-foreground">연평균 수익률(CAGR)</th><td className="font-medium">{pct(five.cagr)}</td><td>{pct(index.cagr)}</td></tr>
                  <tr><th scope="row" className="text-left text-muted-foreground">최대 낙폭(MDD, 월말 기준)</th><td className="font-medium">{pct(five.mdd)}</td><td>{pct(index.mdd)}</td></tr>
                  <tr><th scope="row" className="text-left text-muted-foreground">코스피보다 높았던 해</th><td colSpan={2} className="font-medium">{d.years.length}년 중 {five.ahead}년</td></tr>
                  <tr><th scope="row" className="pe-3 text-left text-muted-foreground">고르지 않고 모든 조합에 나눠 투자했을 때보다</th><td colSpan={2} className="font-medium whitespace-nowrap">{besideIndex(d.choice.gap)}</td></tr>
                </tbody>
              </table>
              <div className="flex flex-col gap-2 text-xs/relaxed text-pretty text-muted-foreground">
                {turned && <p><b className="font-medium text-foreground">{until.year}년까지는 코스피보다 연 {pct(until.gap, 1, false)}p 높았습니다.</b> 그러나 그래프에서 회색으로 칠한 {since}에 고른 조건은 {times("five", turn)}에서 {times("five", -1)}가 됐고, 코스피는 {times("KOSPI", turn)}에서 {times("KOSPI", -1)}가 됐습니다.</p>}
                {worst && <p><b className="font-medium text-foreground">코스피에 가장 크게 뒤진 해는 {worst.year}년입니다.</b> 코스피는 {moved(d.index_years[d.years.indexOf(worst.year)]!)}고, 고른 조건은 {moved(d.index_years[d.years.indexOf(worst.year)]! + worst.gap)}습니다.{out && out.index > 0 && ` 그해 ${out.months}개월은 주식을 보유하지 않았고, 그동안 코스피는 ${moved(out.index)}습니다.`}</p>}
                {late && <p>이 사이트가 따르는 두 전략 중 &#39;{rule.name}&#39;은 이 기간의 성적을 본 뒤에 만들어 실제보다 좋게 나왔을 수 있습니다.</p>}
              </div>
            </div>
            <TimeChart
              label="처음에 넣은 돈이 몇 배가 됐는지" dates={d.curves.dates} format="times" scale="log"
              shade={turned ? { on: d.curves.dates.map((_, i) => Number(i > turn)), label: since, color: "--foreground" } : undefined}
              series={d.curves.lines.map((l) => ({ key: l.key, label: names[l.key] ?? l.name, ...LOOKS[l.key]!, values: l.values.map((v) => v / 100) }))}
            />
          </div>
          <div>
            <h3 className="mb-3 text-sm font-semibold">연도별 수익률</h3>
            <HeatTable
              caption={`${CHOSEN}, ${rule.name}, 지수의 연도별 수익률`} head="연도" digits={0}
              columns={d.years.map((y) => ({ key: String(y), name: y }))}
              lines={[
                { key: "five", name: CHOSEN, values: returns(five.years), strong: true, phone: true }, { key: "rule", name: rule.name, values: returns(rule.years) },
                { key: "KOSPI", name: index.name, values: d.index_years, phone: true }, { key: "SP500", name: names.SP500!, values: returns(abroad.years) },
              ]}
              gap={{ name: "코스피와의 차이", values: five.years }}
            />
            <p className="mt-3 text-xs text-muted-foreground">{last}년은 {Number(d.as_of.slice(5, 7))}월 {Number(d.as_of.slice(8))}일까지입니다.</p>
          </div>
        </div>
      </Section>

      <Section
        id="methods" title="고르는 방법별 수익률"
        description={`모든 조합에 고르게 나눠 투자한 것보다 수익률이 높아야 고른 의미가 있습니다. 과거 성적을 보고 고르는 방법 ${choosing.length}가지 중 그보다 높았던 것은 ${better.length ? `${better.length}가지(${better.map((m) => m.name).join(", ")})` : "없었습니다"}${better.length ? "입니다" : ""}. 지금까지 조건을 바꿔 가며 약 ${num(Math.round(d.tried / 1e4))}만 번 계산했습니다. 이만큼 많이 해 보면 우연히 성적이 좋은 조합도 나옵니다.`}
      >
        <ChoiceMethods methods={d.methods} years={d.years} index={index} none={none} />
      </Section>

      <Section
        id="states" title="시장 상태별 성적"
        description={`코스피가 200일 평균 주가(200일선)보다 높은지, 그 선을 넘은 지 3개월이 지났는지에 따라 ${first}년부터의 달을 넷으로 나눴습니다. '${best.state.name}'에서는 전략 ${best.of}개 중 ${best.n}개가 코스피보다 수익률이 높았지만, '${poorest.state.name}'에서는 ${poorest.n ? `${poorest.of}개 중 ${poorest.n}개였습니다` : "하나도 없었습니다"}.${shaky.length ? ` 다만 ${since}(코스피 ${later.map((year) => pct(d.index_years[d.years.indexOf(year)]!)).join(", ")})을 빼면 ${shaky.map((a) => `'${a.state.name}'에서는 ${a.until.of}개 중 ${a.until.ahead}개`).join(", ")}입니다.` : ""}`}
      >
        <StateDots
          states={d.states} until={until}
          dots={[{ key: "five", name: CHOSEN, states: five.states, look: "chosen" }, ...d.strategies.map((s) => ({ key: s.key, name: s.name, states: s.states, look: s.name === rule.name ? "followed" as const : undefined }))]}
        />
      </Section>

      <Section
        id="picks" title="해마다 고른 신호와 조건"
        description={`${d.pool} 중에서 살 종목을 골랐습니다. 보라색은 그해에 사용한 신호입니다. 조건 ${d.picks[0]!.setting.length}가지 가운데 해마다 평균 ${num(changesPerYear(d.picks.map((p) => p.setting)), 1)}가지가 전해와 달라졌습니다.${signals.length ? ` ${d.picks.length}년 내내 고른 신호는 ${signals.join(", ")}입니다.` : ""}`}
      >
        <YearlyPicks picks={d.picks} notes={new Map(growthData.axes.map((a) => [a.name, a.note]))} />
      </Section>

      <Section
        id="files" title={`전략 ${d.strategies.length}개의 성적`}
        description={`널리 알려진 방법과 이 사이트가 만든 전략을 같은 방식으로 계산했습니다. 빨간 칸은 코스피보다 높았던 해, 파란 칸은 낮았던 해${missing ? ", 점선 칸은 종목 자료가 없는 해" : ""}입니다. 이름을 누르면 매매 방법과 시장 상태별 성적이 나옵니다.`}
      >
        <StrategyFiles strategies={d.strategies} calendar={{ years: d.years, index_years: d.index_years, states: d.states }} full={fullOf(d.strategies.flatMap((s) => s.years.flatMap((v) => v ?? [])))} source={`${REPO_URL}/blob/main/strategies`} />
      </Section>

      <Section id="notes" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed text-muted-foreground">
          <li>고를 수 있는 조건의 목록 자체는 이 기간의 시장을 본 뒤에 정했습니다. 그래서 고른 조건의 성적도 실제보다 좋게 나왔을 수 있습니다.</li>
          <li>인수되거나 파산해 지금 거래되지 않는 미국 회사는 가격을 구할 수 없어 뺐습니다. 이 때문에도 실제보다 좋게 나왔을 수 있습니다.</li>
          <li>코스피와 S&P 500에는 배당이 들어 있지만 전략이 산 종목에는 없습니다. 거래세와 수수료를 뺀 수익률이고, S&P 500은 원화로 바꿔 계산했습니다.</li>
        </ul>
      </Section>
    </>
  )
}
