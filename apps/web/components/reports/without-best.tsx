import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"

import { Signed } from "@/components/signed"
import type { ClubScore } from "@/lib/club-scores"
import { times } from "@/lib/format"
import { stockPath } from "@/lib/links"

/** Each club's average return, and what is left of it without its best twentieth: how much hangs on a few calls. */
export function WithoutBest({ clubs }: { clubs: ClubScore[] }) {
  const rows = clubs.filter((c) => c.mean !== null && c.rest !== null).sort((a, b) => b.rest! - a.rest!)
  const low = Math.floor(Math.min(0, ...rows.map((c) => c.rest!)) / 10) * 10, high = Math.ceil(Math.max(...rows.map((c) => c.mean!)) / 10) * 10
  const x = (value: number) => `${((value - low) / (high - low)) * 100}%`
  return (
    <div className="flex flex-col gap-3">
      <ul aria-label="범례" className="flex gap-x-3 text-[0.6875rem] text-muted-foreground">
        <li className="flex items-center gap-1.5"><span aria-hidden className="size-2 rounded-full bg-chart-1" />평균 수익률</li>
        <li className="flex items-center gap-1.5"><span aria-hidden className="size-2 rounded-full border-[1.5px] border-chart-1" />상위 5% 제외</li>
      </ul>
      <ul className="flex flex-col divide-y rounded-xl border">
        {rows.map((c) => (
          <li key={c.key} className="grid grid-cols-[6rem_minmax(0,1fr)_7.25rem] items-center gap-x-3 px-3 text-xs md:grid-cols-[8rem_minmax(0,1fr)_9rem_19rem] md:gap-x-4">
            <span className="font-medium">{c.label}</span>
            <span aria-hidden className="relative h-10">
              <span className="absolute inset-y-0 w-px bg-foreground/30" style={{ left: x(0) }} />
              <span className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-chart-1/40" style={{ left: x(c.rest!), right: `calc(100% - ${x(c.mean!)})` }} />
              <Point at={x(c.mean!)} className="bg-chart-1" />
              <Point at={x(c.rest!)} className="border-2 border-chart-1 bg-background" />
            </span>
            <span className="text-right whitespace-nowrap"><span className="sr-only">평균 수익률 </span><Signed value={c.mean} /> <span aria-hidden className="text-muted-foreground">→</span><span className="sr-only">, 상위 5% 제외 </span> <Signed value={c.rest} className="font-semibold" /></span>
            <span className="col-span-3 -mt-1 truncate pb-2 text-muted-foreground md:col-span-1 md:mt-0 md:pb-0">
              {c.best.map((b, i) => <span key={b.id}>{i > 0 && ", "}<Link href={stockPath(b.ticker)} prefetch={false} className="underline-offset-4 hover:underline">{b.name}</Link> {times(b.return_pct!)}</span>)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

const Point = ({ at, className }: { at: string; className: string }) => <span className={cn("absolute top-1/2 size-2.5 -translate-1/2 rounded-full", className)} style={{ left: at }} />
