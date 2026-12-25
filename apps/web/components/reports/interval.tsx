import { cn } from "@workspace/ui/lib/utils"

import type { Span } from "@/lib/intervals"

export type Domain = [low: number, high: number]
const place = (value: number, [low, high]: Domain) => Math.min(100, Math.max(0, ((value - low) / (high - low)) * 100))
const INK = { plain: "bg-chart-1", up: "bg-up", down: "bg-down" }

/**
 * A value as a dot and the range it may truly lie in as a line. `mark` is the value to compare with; in a table its
 * line runs through every row; `tick` is one of the row's own. A hollow dot is a small sample, an arrow a value beyond
 * the scale. The numbers stand beside it as text.
 */
export function Interval({ span, domain, mark, tick, tone = "plain", hollow, className }: { span: Span | null; domain: Domain; mark?: number | null; tick?: number | null; tone?: keyof typeof INK; hollow?: boolean; className?: string }) {
  const beyond = span && (span.mid > domain[1] ? "[clip-path:polygon(0_0,100%_50%,0_100%)]" : span.mid < domain[0] ? "[clip-path:polygon(100%_0,0_50%,100%_100%)]" : null)
  return (
    <span aria-hidden className={cn("relative block h-full min-h-5 w-full", className)}>
      {mark != null && <span className="absolute inset-y-0 w-px bg-foreground/30" style={{ left: `${place(mark, domain)}%` }} />}
      {span?.range && <span className={cn("absolute top-1/2 h-0.5 -translate-y-1/2 rounded-full opacity-40", INK[tone])} style={{ left: `${place(span.range[0], domain)}%`, right: `${100 - place(span.range[1], domain)}%` }} />}
      {tick != null && <span className="absolute top-1/2 h-4 w-0.5 -translate-1/2 rounded-full bg-foreground/70" style={{ left: `${place(tick, domain)}%` }} />}
      {span && <span className={cn("absolute top-1/2 size-2 -translate-1/2", INK[tone], beyond || "rounded-full ring-2 ring-background", !beyond && hollow && "after:absolute after:inset-[2px] after:rounded-full after:bg-background")} style={{ left: `${place(span.mid, domain)}%` }} />}
    </span>
  )
}

/** The scale above a column of intervals, with the compared value named. */
export function Scale({ domain, ticks, format, mark, className }: { domain: Domain; ticks: number[]; format: (value: number) => string; mark?: { value: number; label: string }; className?: string }) {
  return (
    <span aria-hidden className={cn("relative block h-3.5 text-[0.625rem] font-normal text-muted-foreground tabular-nums", className)}>
      {ticks.map((t, i) => {
        const at = place(t, domain), room = mark ? Math.abs(at - place(mark.value, domain)) : 100 // an end leaves where the column is too narrow for both labels
        return <span key={t} className={cn("absolute", i === 0 ? "" : i === ticks.length - 1 ? "-translate-x-full" : "-translate-x-1/2", room < 45 ? "max-lg:hidden" : room < 65 && "max-md:hidden")} style={{ left: `${at}%` }}>{format(t)}</span>
      })}
      {mark && <span className="absolute -translate-x-1/2 font-medium whitespace-nowrap text-foreground" style={{ left: `${place(mark.value, domain)}%` }}>{mark.label}</span>}
    </span>
  )
}
