import { endsOf } from "@/components/charts/dots"
import { pct } from "@/lib/format"
import type { Growth } from "@/lib/schemas"

import type { Period } from "./periods-chart"

/** All combinations ranked on the period they were picked on, in ten equal groups: a staircase there, flat ground before and after. */
export function Deciles({ groups, periods }: { groups: Growth["deciles"]; periods: Period[] }) {
  const [least, most] = endsOf(groups.flatMap((g) => [g.old, g.seen, g.later])), high = most - least
  return (
    <div className="grid gap-x-8 gap-y-6 sm:grid-cols-3">
      {periods.map((p) => (
        <figure key={p.key} className="flex min-w-0 flex-col gap-2">
          <figcaption className="text-xs"><span className="font-semibold">{p.role}</span> <span className="text-muted-foreground tabular-nums">{p.span}</span></figcaption>
          <ol className="relative flex h-24 gap-0.5 sm:h-32" aria-label={`${p.role}, 성적순 열 묶음의 연 초과수익`}>
            <li aria-hidden className="absolute inset-x-0 border-t border-foreground/50" style={{ top: `${(most / high) * 100}%` }} />
            {groups.map((g, i) => {
              const v = g[p.key], end = i === 0 || i === groups.length - 1
              const near = groups.slice(i ? -3 : 0, i ? undefined : 3).map((other) => other[p.key]) // the bars its label runs over
              return (
                <li key={i} className="relative flex-1" title={`${i + 1}번째 묶음 ${pct(v)}p`}>
                  <span className="sr-only">{i + 1}번째 {pct(v)}p</span>
                  <span aria-hidden className={v > 0 ? "absolute inset-x-0 rounded-t-[3px] bg-up/70" : "absolute inset-x-0 rounded-b-[3px] bg-down/70"} style={{ top: `${((most - Math.max(0, v)) / high) * 100}%`, height: `${(Math.abs(v) / high) * 100}%` }} />
                  {end && <span aria-hidden className={i ? "absolute right-0 text-[0.65rem] whitespace-nowrap tabular-nums" : "absolute left-0 text-[0.65rem] whitespace-nowrap tabular-nums"} style={v > 0 ? { bottom: `${((Math.max(...near) - least) / high) * 100}%` } : { top: `${((most - Math.min(...near)) / high) * 100}%` }}>{pct(v)}p</span>}
                </li>
              )
            })}
          </ol>
          <p aria-hidden className="flex justify-between border-t pt-1 text-[0.65rem] text-muted-foreground"><span>하위 10%</span><span>상위 10%</span></p>
        </figure>
      ))}
    </div>
  )
}
