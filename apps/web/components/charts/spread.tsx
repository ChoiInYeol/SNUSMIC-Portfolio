import { cn } from "@workspace/ui/lib/utils"

/** A range around zero: blue where it is behind, red where it is ahead, and a dot at its middle. `reach` is the end of the scale, one for all rows. */
export function Spread({ low, mid, high, reach, className }: { low: number; mid: number; high: number; reach: number; className?: string }) {
  const x = (value: number) => 50 + Math.max(-1, Math.min(1, value / reach)) * 50
  return (
    <span aria-hidden className={cn("relative block h-4 min-w-24", className)}>
      {low < 0 && <span className="absolute inset-y-1 rounded-l-[3px] bg-down/45" style={{ left: `${x(low)}%`, right: `${100 - x(Math.min(0, high))}%` }} />}
      {high > 0 && <span className="absolute inset-y-1 rounded-r-[3px] bg-up/45" style={{ left: `${x(Math.max(0, low))}%`, right: `${100 - x(high)}%` }} />}
      <span className="absolute inset-y-0 left-1/2 w-px bg-muted-foreground/60" />
      <span className="absolute top-1/2 size-2.5 -translate-1/2 rounded-full border-2 border-background bg-foreground" style={{ left: `${x(mid)}%` }} />
    </span>
  )
}

/** A difference as a bar from zero: red ahead, blue behind. One longer than the scale is cut, with a slit near its tip; `hollow` is for one that proves nothing yet. */
export function GapBar({ value, reach, hollow, className }: { value: number; reach: number; hollow?: boolean; className?: string }) {
  const ahead = value > 0, long = Math.abs(value) > reach, width = Math.min(1, Math.abs(value) / reach) * 50, any = Math.abs(value) >= 0.05
  return (
    <span aria-hidden className={cn("relative block h-3 min-w-20", className)}>
      {any && <span
        className={cn("absolute inset-y-0", ahead ? "left-1/2 rounded-r-[3px]" : "right-1/2 rounded-l-[3px]", hollow ? cn("border", ahead ? "border-up/60" : "border-down/60") : ahead ? "bg-up/70" : "bg-down/70")}
        style={{ width: `${width}%` }}
      />}
      {long && <span className={cn("absolute inset-y-0 w-1 -skew-x-12 bg-background", ahead ? "right-2" : "left-2")} />}
      <span className="absolute -inset-y-0.5 left-1/2 w-px bg-muted-foreground/60" />
    </span>
  )
}

/** The end of a scale that holds every value, as a round number. */
export const reachOf = (values: number[]) => { const most = Math.max(...values.map(Math.abs)); return [5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100].find((end) => end >= most) ?? most }
