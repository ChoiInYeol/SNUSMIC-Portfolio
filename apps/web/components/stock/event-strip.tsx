"use client"

import { IconChevronLeft, IconChevronRight } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { cn } from "@workspace/ui/lib/utils"

import { Sources, STANCE } from "@/components/report-cells"
import { Signed } from "@/components/signed"
import type { TargetLine } from "@/lib/calls"
import { date, pct, price } from "@/lib/format"
import type { Market, Report } from "@/lib/schemas"

/** A report on its day of the chart. `from` and `to` are daily indices: its target runs to `to`. */
export type ShareEvent = { id: string; from: number; to: number; report: Report & { club_label: string }; target: TargetLine | null }

/** What one mark on the chart says: the one under the pointer, else the chosen one, else the latest. The arrows walk through them all. */
export function EventStrip({ events, here, mark, onMark, market }: {
  events: ShareEvent[]; here: ShareEvent[]; mark: string; onMark: (id: string) => void; market: Market
}) {
  const chosen = events.findIndex((e) => e.id === mark)
  const at = here[0] ? events.indexOf(here[0]) : chosen >= 0 ? chosen : events.length - 1
  const event = events[at]!
  const strong = chosen >= 0 && at === chosen
  return (
    <div className={cn("flex min-h-14 items-center gap-1 rounded-lg border px-1 py-1.5 text-xs transition-colors sm:min-h-10", strong && "border-highlight-foreground/40 bg-highlight/40")}>
      <Button variant="ghost" size="icon" aria-label="이전 리포트" disabled={chosen === 0} onClick={() => onMark(events[chosen < 0 ? events.length - 1 : chosen - 1]!.id)}><IconChevronLeft /></Button>
      <div className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-3 gap-y-0.5 tabular-nums" aria-live="polite">
        <Words report={event.report} market={market} />
        {here.length > 1 && <span className="text-muted-foreground">외 {here.length - 1}건</span>}
      </div>
      <span className="shrink-0 text-muted-foreground tabular-nums">{at + 1}/{events.length}</span>
      <Button variant="ghost" size="icon" aria-label="다음 리포트" disabled={chosen < 0 || chosen === events.length - 1} onClick={() => onMark(events[chosen + 1]!.id)}><IconChevronRight /></Button>
    </div>
  )
}

function Words({ report: r, market }: { report: ShareEvent["report"]; market: Market }) {
  return (
    <>
      <span className="text-muted-foreground">{date(r.date)}</span>
      <span className="font-medium">{r.club_label} {STANCE[r.stance]}</span>
      {r.target != null && <span>목표가 {price(r.target, market)} <span className="text-muted-foreground">({pct(r.upside_pct)})</span></span>}
      {r.target_hit != null && <span className={r.target_hit ? "font-medium" : "text-muted-foreground"}>{r.target_hit ? `${r.days_to_target}일 만에 목표가 도달` : "목표가 미도달"}</span>}
      {r.return_pct != null && <span><span className="text-muted-foreground">현재 수익률 </span><Signed value={r.return_pct} /></span>}
      <Sources r={r} />
    </>
  )
}
