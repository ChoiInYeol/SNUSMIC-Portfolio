import { cn } from "@workspace/ui/lib/utils"

import type { Stock } from "@/lib/schemas"

const PERIODS = [["rs_12m", "12개월"], ["rs_6m", "6개월"], ["rs_3m", "3개월"], ["rs_1m", "1개월"]] as const
const FLOOR = 70 // the least a share should have to count as stronger than its market

/** The share's RS over 12, 6, 3 and 1 months, oldest first, as a short line and as numbers. */
export function RsPath({ s, className }: { s: Pick<Stock, (typeof PERIODS)[number][0]>; className?: string }) {
  const values = PERIODS.map(([key]) => s[key])
  const x = (i: number) => 3 + i * 14
  const y = (v: number) => 19 - (v / 100) * 16
  const points = values.flatMap((v, i) => (v == null ? [] : [[x(i), y(v)] as const]))
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <span className="sr-only">{PERIODS.map(([key, name]) => `${name} ${s[key] ?? "없음"}`).join(", ")}</span>
      <svg aria-hidden viewBox="0 0 48 22" className="h-5.5 w-12 shrink-0 overflow-visible">
        <line x1={0} x2={48} y1={y(FLOOR)} y2={y(FLOOR)} className="stroke-border" strokeDasharray="2 2" />
        <polyline points={points.map((p) => p.join(",")).join(" ")} fill="none" className="stroke-primary" strokeWidth={1.5} strokeLinejoin="round" />
        {points.map(([px, py], i) => <circle key={i} cx={px} cy={py} r={i === points.length - 1 ? 2.25 : 1.5} className="fill-primary" />)}
      </svg>
      <span aria-hidden className="grid grid-cols-4 text-xs tabular-nums text-muted-foreground">
        {values.map((v, i) => <span key={i} className={cn("w-[3ch] text-right", i === values.length - 1 && "text-foreground")}>{v ?? "–"}</span>)}
      </span>
    </span>
  )
}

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
