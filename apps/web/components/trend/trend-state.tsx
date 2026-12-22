import { GapChart } from "@/components/trend/gap-chart"
import { date, pct } from "@/lib/format"
import type { TrendIndex } from "@/lib/schemas"
import { monthDay, stateWord } from "@/lib/trend"

/** One index: trending up or not as of the last month end, and how far it stands from its 200-day average now. */
export function TrendState({ index: i, action }: { index: TrendIndex; action?: React.ReactNode }) {
  return (
    <article className="flex flex-col gap-4 rounded-xl border bg-card p-5" aria-labelledby={`trend-${i.key}`}>
      <div className="flex items-start justify-between gap-4">
        <div className="flex flex-col gap-0.5">
          <h3 id={`trend-${i.key}`} className="text-sm text-muted-foreground">{i.name}</h3>
          <p className={i.up ? "text-3xl font-bold tracking-tight text-up" : "text-3xl font-bold tracking-tight text-down"}>{stateWord(i.up)}</p>
        </div>
        <dl className="flex flex-col items-end gap-0.5 text-right">
          <dt className="text-xs text-muted-foreground">200일선 대비</dt>
          <dd className={i.gap > 0 ? "text-xl font-semibold tabular-nums text-up" : "text-xl font-semibold tabular-nums text-down"}>{pct(i.gap)}</dd>
        </dl>
      </div>
      <GapChart name={i.name} dates={i.chart.dates} gap={i.chart.gap} />
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-t pt-3 text-xs text-muted-foreground">
        <p>{date(i.decided)} 종가로 판단, 다음 판단 {monthDay(i.next)}</p>
        {action}
      </div>
    </article>
  )
}
