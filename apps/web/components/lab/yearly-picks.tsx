import { cn } from "@workspace/ui/lib/utils"

import { tint } from "@/components/charts/heat-table"
import { spanText, stretches } from "@/lib/factory"
import { pct } from "@/lib/format"
import type { Factory } from "@/lib/schemas"

export const used = (value: string) => !value.endsWith("안 함")

/** What was chosen for each year: the signals as bars over the years they were used, the other conditions in words, and how each year went. */
export function YearlyPicks({ picks, notes }: { picks: Factory["picks"]; notes: Map<string, string> }) {
  const years = picks.map((p) => p.year), conditions = picks[0]!.setting.map(({ name, signal }, i) => ({ name, signal, parts: stretches(years, picks.map((p) => p.setting[i]!.value)) }))
  const signals = conditions.filter((c) => c.signal), rules = conditions.filter((c) => !c.signal), idle = picks.filter((p) => p.out.months > 0)
  const grid = { gridTemplateColumns: `repeat(${years.length}, minmax(0, 1fr))` }, line = "grid gap-x-6 gap-y-1.5 lg:grid-cols-[17rem_minmax(0,1fr)] lg:items-center"
  return (
    <div className="flex flex-col gap-3 text-xs">
      <div aria-hidden className={line}>
        <span className="max-lg:hidden" />
        <span className="grid gap-x-0.5 text-center text-muted-foreground tabular-nums" style={grid}>{years.map((y) => <span key={y}><span className="sm:hidden">{`'${String(y).slice(2)}`}</span><span className="max-sm:hidden">{y}</span></span>)}</span>
      </div>
      <dl className="flex flex-col gap-3">
        {signals.map((c) => (
          <div key={c.name} className={line}>
            <dt><span className="block text-sm font-medium">{c.name}</span><span className="text-pretty text-muted-foreground">{notes.get(c.name)}</span></dt>
            <dd>
              <span className="sr-only">{c.parts.some((p) => used(p.value)) ? c.parts.filter((p) => used(p.value)).map(spanText).join(", ") : "고른 해 없음"}</span>
              <span aria-hidden className="grid gap-x-0.5" style={grid}>
                {c.parts.map((p) => <span key={p.from} className={cn("h-3.5 rounded-[4px]", used(p.value) ? "bg-chart-3" : "bg-muted")} style={{ gridColumn: `${p.from - years[0]! + 1} / span ${p.to - p.from + 1}` }} />)}
              </span>
            </dd>
          </div>
        ))}
        <div className={cn(line, "border-t pt-3")}>
          <dt className="text-sm font-medium">그해 코스피와의 차이 (%p)</dt>
          <dd>
            <span className="sr-only">{picks.map((p) => `${p.year}년 ${pct(p.gap)}p`).join(", ")}</span>
            <span aria-hidden className="grid gap-x-0.5 text-center text-[0.6875rem] tabular-nums" style={grid}>
              {picks.map((p) => <span key={p.year} className="rounded-[4px] py-1" style={tint(p.gap, 40)}><span className="sm:hidden">{pct(p.gap, 0).replace("%", "")}</span><span className="max-sm:hidden">{pct(p.gap).replace("%", "")}</span></span>)}
            </span>
          </dd>
        </div>
        {idle.length > 0 && (
          <div className={line}>
            <dt><span className="block text-sm font-medium">주식을 보유하지 않은 달 수</span><span className="text-muted-foreground">아래 숫자는 그동안의 코스피 수익률(%)입니다.</span></dt>
            <dd>
              <span className="sr-only">{idle.map((p) => `${p.year}년 ${p.out.months}개월, 그동안 코스피 ${pct(p.out.index)}`).join(". ")}</span>
              <span aria-hidden className="grid gap-x-0.5 text-center text-[0.6875rem] tabular-nums" style={grid}>
                {picks.map((p) => <span key={p.year}>{p.out.months ? <><b className="block font-semibold">{p.out.months}<span className="max-sm:hidden">개월</span></b><span className="text-muted-foreground"><span className="sm:hidden">{pct(p.out.index, 0).replace("%", "")}</span><span className="max-sm:hidden">{pct(p.out.index).replace("%", "")}</span></span></> : <span className="text-muted-foreground">0</span>}</span>)}
              </span>
            </dd>
          </div>
        )}
      </dl>
      <details>
        <summary className="tap-area w-fit cursor-pointer text-sm font-medium underline-offset-4 hover:underline">매매 조건은 어떻게 바뀌었나</summary>
        <dl className="mt-3 grid gap-x-6 gap-y-1 text-xs/relaxed lg:grid-cols-[17rem_minmax(0,1fr)] lg:gap-y-3">
          {rules.map((c) => (
            <div key={c.name} className="contents">
              <dt className="max-lg:mt-2"><span className="block font-medium">{c.name}</span><span className="text-pretty text-muted-foreground">{notes.get(c.name)}</span></dt>
              <dd><ul className="flex flex-wrap gap-x-3">{c.parts.map((p) => <li key={p.from}><span className="text-muted-foreground">{spanText(p)}</span> {p.value}</li>)}</ul></dd>
            </div>
          ))}
        </dl>
      </details>
    </div>
  )
}
