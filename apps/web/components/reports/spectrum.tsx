import { cn } from "@workspace/ui/lib/utils"

import { flat, Swatch } from "@/components/reports/swatch"
import { num, pct } from "@/lib/format"
import { doubledShare, lostShare } from "@/lib/club-scores"
import { RESULTS, UNPRICED } from "@/lib/wall"

/** What became of a set of reports, best first, in the wall's colours. */
export function Strip({ results, className }: { results: number[]; className?: string }) {
  const shown = RESULTS.map((r, i) => ({ ...r, n: results[i]! })).slice(0, UNPRICED).reverse().filter((r) => r.n > 0)
  return (
    <span role="img" aria-label={shown.map((r) => `${r.label} ${num(r.n)}건`).join(", ")} className={cn("flex h-3.5 gap-0.5 overflow-hidden rounded-[4px]", className)}>
      {shown.map((r) => <span key={r.key} title={`${r.label} ${num(r.n)}건`} style={{ ...flat(r.fill), flex: `${r.n} 0 2px` }} />)}
    </span>
  )
}

/** The strip with its two ends in numbers. Both line up from row to row. */
export function Spectrum({ results, className }: { results: number[]; className?: string }) {
  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <Strip results={results} />
      <span className="flex justify-between text-[0.6875rem] text-muted-foreground tabular-nums">
        <span>2배 이상 {pct(doubledShare(results), 0, false)}</span><span>손실 {pct(lostShare(results), 0, false)}</span>
      </span>
    </div>
  )
}

/** The names of the colours, with the counts of `results` if given. `label` says what they stand for; with counts the figure's own title does. */
export function SpectrumLegend({ label, results, className }: { label: string; results?: number[]; className?: string }) {
  return (
    <ul aria-label={label} className={cn("flex flex-wrap gap-x-4 gap-y-1 text-[0.6875rem] text-muted-foreground tabular-nums", className)}>
      {!results && <li aria-hidden className="font-medium text-foreground">{label}</li>}
      {RESULTS.map((r, look) => ({ ...r, look, n: results?.[look] })).slice(0, UNPRICED).reverse().filter((r) => r.n !== 0).map((r) => (
        <li key={r.key} className="flex items-center gap-1.5"><Swatch look={r.look} />{r.label}{r.n !== undefined && <b className="font-medium text-foreground">{num(r.n)}건</b>}</li>
      ))}
    </ul>
  )
}
