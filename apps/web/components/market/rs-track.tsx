import { cn } from "@workspace/ui/lib/utils"

/** RS on a 0–100 line: a hollow mark a month ago, a solid one now. The numbers are always printed beside it. */
export function RsTrack({ now, before, className }: { now: number | null; before: number | null; className?: string }) {
  return (
    <span aria-hidden className={cn("relative block h-3 w-28", className)}>
      <span className="absolute inset-x-0 top-1/2 h-px bg-border" />
      <span className="absolute inset-y-0.5 left-1/2 w-px bg-border" />
      {now != null && before != null && (
        <>
          <span className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-primary/40" style={{ left: `${Math.min(now, before)}%`, width: `${Math.abs(now - before)}%` }} />
          <span className="absolute top-1/2 size-2 -translate-1/2 rounded-full border border-muted-foreground bg-background" style={{ left: `${before}%` }} />
        </>
      )}
      {now != null && <span className="absolute top-1/2 size-2.5 -translate-1/2 rounded-full bg-primary" style={{ left: `${now}%` }} />}
    </span>
  )
}

/** Every share of an industry as a tick on the same 0–100 line, with the industry's median on top. */
export function RsSpread({ values, median, className }: { values: number[]; median: number; className?: string }) {
  return (
    <span aria-hidden className={cn("relative block h-4 w-full min-w-32", className)}>
      <span className="absolute inset-x-0 bottom-0 h-px bg-border" />
      <span className="absolute inset-y-0 left-1/2 w-px bg-border" />
      {values.map((v, i) => <span key={i} className="absolute top-1 bottom-0 w-0.5 -translate-x-1/2 bg-foreground/25" style={{ left: `${v}%` }} />)}
      <span className="absolute inset-y-0 w-1 -translate-x-1/2 rounded-full bg-primary" style={{ left: `${median}%` }} />
    </span>
  )
}
