"use client"

import { IconChevronLeft, IconChevronRight } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { cn } from "@workspace/ui/lib/utils"

import { Sources, STANCE } from "@/components/report-cells"
import { Signed } from "@/components/signed"
import type { TargetLine } from "@/lib/calls"
import { date, pct, price } from "@/lib/format"
import type { Market, Report } from "@/lib/schemas"

import type { Trade } from "./trade"

/** Something that happened on a day of the chart. `from` and `to` are daily indices: a report's target runs to `to`. */
export type ShareEvent = { id: string; from: number; to: number } & (
  | { kind: "report"; report: Report & { club_label: string }; target: TargetLine | null }
  | { kind: "buy" | "sell"; trade: Trade; line: { from: number; entry: number; to: number; exit: number } }
)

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
      <Button variant="ghost" size="icon" aria-label="이전 표시" disabled={chosen === 0} onClick={() => onMark(events[chosen < 0 ? events.length - 1 : chosen - 1]!.id)}><IconChevronLeft /></Button>
      <div className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-3 gap-y-0.5 tabular-nums" aria-live="polite">
        <Words event={event} market={market} />
        {here.length > 1 && <span className="text-muted-foreground">외 {here.length - 1}건</span>}
      </div>
      <span className="shrink-0 text-muted-foreground tabular-nums">{at + 1}/{events.length}</span>
      <Button variant="ghost" size="icon" aria-label="다음 표시" disabled={chosen < 0 || chosen === events.length - 1} onClick={() => onMark(events[chosen + 1]!.id)}><IconChevronRight /></Button>
    </div>
  )
}

function Words({ event, market }: { event: ShareEvent; market: Market }) {
  if (event.kind === "report") {
    const r = event.report
    return (
      <>
        <span className="text-muted-foreground">{date(r.date)}</span>
        <span className="font-medium">{r.club_label} {STANCE[r.stance]}</span>
        {r.target != null && <span>목표가 {price(r.target, market)} <span className="text-muted-foreground">({pct(r.upside_pct)})</span></span>}
        {r.target_hit != null && <span className={r.target_hit ? "font-medium" : "text-muted-foreground"}>{r.target_hit ? `${r.days_to_target}일 만에 도달` : "미도달"}</span>}
        {r.return_pct != null && <span><span className="text-muted-foreground">발간 후 </span><Signed value={r.return_pct} /></span>}
        <Sources r={r} />
      </>
    )
  }
  const t = event.trade
  if (event.kind === "buy") {
    return (
      <>
        <span className="text-muted-foreground">{date(t.entry_date)}</span>
        <span className="font-medium">모델 매수 {price(t.entry_price, market)}</span>
        <span className="text-muted-foreground">{t.exit_date ? `${date(t.exit_date)} 매도` : "보유 중"}</span>
      </>
    )
  }
  return (
    <>
      <span className="text-muted-foreground">{date(t.exit_date)}</span>
      <span className="font-medium">모델 매도 {price(t.exit_price, market)}</span>
      <Signed value={t.return_pct} />
      {t.reason && <span className="text-muted-foreground">{t.reason}</span>}
    </>
  )
}
