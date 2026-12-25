import type { Report } from "@/lib/schemas"

type Call = Pick<Report, "upside_pct" | "return_pct" | "peak_pct">

/** One scale for every call on the page: 0 is the price on the day each report came out. */
export function callScale(calls: Call[]) {
  const values = calls.flatMap((c) => [c.upside_pct, c.return_pct, c.peak_pct]).filter((v) => v != null)
  const low = Math.min(0, ...values), high = Math.max(10, ...values)
  const pad = (high - low) * 0.03
  return (value: number) => ((value - low + pad) / (high - low + 2 * pad)) * 100
}

/** How far the share went after a call: a bar to its peak, a tick at the target, a dot where it is now. */
export function CallTrack({ call, at }: { call: Call; at: (value: number) => number }) {
  const zero = at(0)
  const span = (value: number) => ({ left: `${Math.min(zero, at(value))}%`, width: `${Math.abs(at(value) - zero)}%` })
  return (
    <span aria-hidden className="relative block h-5 w-full min-w-40">
      <span className="absolute inset-x-0 top-1/2 h-px bg-border" />
      <span className="absolute inset-y-0.5 w-px bg-muted-foreground/50" style={{ left: `${zero}%` }} />
      {call.peak_pct != null && <span className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-chart-muted/60" style={span(call.peak_pct)} />}
      {call.upside_pct != null && <span className="absolute inset-y-0 w-0.5 -translate-x-1/2 bg-foreground" style={{ left: `${at(call.upside_pct)}%` }} />}
      {call.return_pct != null && (
        <span className={`absolute top-1/2 size-2.5 -translate-1/2 rounded-full ring-2 ring-background ${call.return_pct < 0 ? "bg-down" : "bg-up"}`} style={{ left: `${at(call.return_pct)}%` }} />
      )}
    </span>
  )
}

export function CallLegend() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      <li className="inline-flex items-center gap-1.5"><span aria-hidden className="h-3 w-px bg-muted-foreground/50" />발간일 주가</li>
      <li className="inline-flex items-center gap-1.5"><span aria-hidden className="h-3.5 w-0.5 bg-foreground" />목표가</li>
      <li className="inline-flex items-center gap-1.5"><span aria-hidden className="h-1.5 w-5 rounded-full bg-chart-muted/60" />발간 후 2년 안 최고가</li>
      <li className="inline-flex items-center gap-1.5">
        <span aria-hidden className="inline-flex gap-0.5"><span className="size-2.5 rounded-full bg-up" /><span className="size-2.5 rounded-full bg-down" /></span>현재가 (상승, 하락)
      </li>
    </ul>
  )
}
