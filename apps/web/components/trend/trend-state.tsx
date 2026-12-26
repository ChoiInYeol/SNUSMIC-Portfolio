import { GapChart } from "@/components/trend/gap-chart"
import type { TrendIndex } from "@/lib/schemas"
import { monthDay, stateWord } from "@/lib/trend"

import { GapNow, NextDecision } from "./gap-now"

/** One index: what the last month end decided, how far it stands from its 200-day average now, and when it is decided again. */
export function TrendState({ index: i }: { index: TrendIndex }) {
  return (
    <article className="flex min-w-0 flex-col gap-4 rounded-xl border bg-card p-5" aria-labelledby={`trend-${i.key}`}>
      <div className="flex items-start justify-between gap-4">
        <div className="flex flex-col gap-0.5">
          <h3 id={`trend-${i.key}`} className="text-sm text-muted-foreground">{i.name}</h3>
          <p className={i.up ? "text-3xl font-bold tracking-tight text-up" : "text-3xl font-bold tracking-tight text-down"}>{stateWord(i.up)}</p>
          <p className="text-xs text-muted-foreground">{monthDay(i.decided)} 종가 기준</p>
        </div>
        <GapNow index={{ key: i.key, gap: i.gap, as_of: i.as_of }} />
      </div>
      <GapChart name={i.name} dates={i.chart.dates} gap={i.chart.gap} />
      <dl className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 border-t pt-3 text-xs [&_dd]:inline [&_dd]:font-medium [&_dt]:me-1.5 [&_dt]:inline [&_dt]:text-muted-foreground">
        <div><dt>지금 보유</dt><dd>{i.up ? `강한 종목 ${i.shares.length}개` : "올웨더"}</dd></div>
        <div><dt>다음 리밸런싱일</dt><dd><NextDecision day={i.next} /></dd></div>
      </dl>
    </article>
  )
}
