"use client"

import { besideIndex } from "@/lib/factory"
import { pct } from "@/lib/format"
import type { Factory } from "@/lib/schemas"

import { StateSketch } from "./market-state"
import { YearRows, type Calendar, type YearLine } from "./year-rows"

type Strategy = Factory["strategies"][number]

/** Every strategy file beside the KOSPI. Those made after their results had been seen stand apart: such numbers flatter. */
export function StrategyFiles({ strategies, calendar, full, source }: { strategies: Strategy[]; calendar: Calendar; full: number; source: string }) {
  const line = (s: Strategy): YearLine => ({ key: s.key, name: s.name, note: s.pool, gap: s.gap, count: `${s.of}년 중 ${s.ahead}년`, extra: s.worst.gap < 0 ? `${s.worst.year}년 ${pct(s.worst.gap)}p` : "없음", years: s.years, states: s.states })
  const known = strategies.filter((s) => !s.made), made = strategies.filter((s) => s.made)
  return (
    <YearRows
      caption="전략별 코스피와의 차이" calendar={calendar} full={full} heads={{ name: "전략", gap: "코스피와의 차이(연)", count: "코스피보다 높았던 해", extra: "가장 크게 뒤진 해" }}
      groups={[
        { key: "known", name: `널리 알려진 방법과 이 사이트의 기존 전략 ${known.length}개`, lines: known.map(line) },
        { key: "made", name: `과거 성적을 본 뒤에 만든 전략 ${made.length}개`, note: "성적을 보고 만들었기 때문에 실제보다 좋게 나왔을 수 있습니다.", lines: made.map(line) },
      ].filter((g) => g.lines.length > 0)}
      detail={(key) => <Story s={strategies.find((s) => s.key === key)!} calendar={calendar} source={source} />}
    />
  )
}

/** What a reader asks next about one of them: how it works, where it comes from, and in which market it did well. */
function Story({ s, calendar: { states }, source }: { s: Strategy; calendar: Calendar; source: string }) {
  return (
    <div className="grid gap-x-10 gap-y-4 text-xs/relaxed lg:grid-cols-2">
      <div className="flex flex-col gap-2">
        <p className="text-sm/relaxed text-pretty">{s.idea}</p>
        <p className="text-pretty text-muted-foreground">{s.made ? s.source : `출처: ${s.source}`}. 연평균 수익률은 {pct(s.cagr, 1, false)}이고, 코스피와의 차이는 {s.sure ? "우연으로 보기 어렵습니다" : "우연일 수 있습니다"}.</p>
        <a href={`${source}/${s.key}.toml`} className="tap-area w-fit underline underline-offset-4">전략 파일 보기</a>
      </div>
      <dl className="flex flex-col divide-y">
        {states.map((state, i) => {
          const gap = s.states[i] ?? null
          return <div key={state.key} className="flex items-center gap-3 py-1.5"><dt className="flex min-w-0 flex-1 items-center gap-3"><StateSketch state={state.key} className="h-5 w-8" />{state.name}</dt><dd className="shrink-0 font-medium tabular-nums">{gap === null ? "자료 없음" : `코스피보다 ${besideIndex(gap)}`}</dd></div>
        })}
      </dl>
    </div>
  )
}
