import { cn } from "@workspace/ui/lib/utils"

import { Swatch } from "@/components/charts/time-chart"
import { pct } from "@/lib/format"

import type { TimeSeries } from "./series"

export type RateRow = { key: string; name: string; cagr: number; mdd: number; strong?: boolean; /** Leaves a gap above, where another kind of row begins. */ apart?: boolean }
export type RateLine = Pick<TimeSeries, "color" | "dash"> & { key: string; name: string; cagr: number; mdd?: number }

/** Yearly growth as bars from zero, with a line through all of them for each index: a bar that ends before it is behind. */
export function RateBars({ title, caption, head, rows, lines }: { title?: string; caption: string; head: string; rows: RateRow[]; lines: RateLine[] }) {
  const all = [...rows, ...lines].map((r) => r.cagr), most = Math.ceil(Math.max(...all) / 5) * 5, least = Math.min(0, Math.floor(Math.min(...all) / 5) * 5)
  const x = (value: number) => ((value - least) / (most - least)) * 100
  return (
    <figure className="flex min-w-0 flex-col gap-2">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        {title && <span className="text-sm font-semibold">{title}</span>}
        <span className="flex flex-wrap gap-x-4 text-xs text-muted-foreground tabular-nums">
          {lines.map((l) => <span key={l.key} className="inline-flex items-center gap-1.5"><Swatch color={l.color} dash={l.dash} />{l.name} {pct(l.cagr)}</span>)}
        </span>
      </figcaption>
      <table className="w-full text-xs tabular-nums">
        <caption className="sr-only">{caption}</caption>
        <thead className="text-muted-foreground"><tr className="border-b [&>th]:pb-1.5 [&>th]:font-normal"><th scope="col" className="text-left">{head}</th><td /><th scope="col" className="text-right">CAGR</th><th scope="col" className="text-right">MDD</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className={cn("[&>*]:py-1.5", r.apart && "[&>*]:pt-4")}>
              <th scope="row" className={cn("w-px pe-3 text-left break-keep", r.strong ? "font-semibold" : "font-normal")}><span className="block w-max max-w-28 sm:max-w-none">{r.name}</span></th>
              <td>
                <span aria-hidden className="relative block h-2.5 min-w-12">
                  <span className={cn("absolute inset-y-0", r.cagr < 0 ? "rounded-l-[3px]" : "rounded-r-[3px]", r.strong ? "bg-chart-1" : "bg-chart-1/45")} style={{ left: `${x(Math.min(0, r.cagr))}%`, right: `${100 - x(Math.max(0, r.cagr))}%` }} />
                  {lines.map((l) => <span key={l.key} className="absolute -inset-y-2 border-l border-foreground/70" style={{ left: `${x(l.cagr)}%`, borderLeftStyle: l.dash ? "dashed" : "solid" }} />)}
                </span>
              </td>
              <td className={cn("w-14 ps-2 text-right", r.strong && "font-semibold")}>{pct(r.cagr)}</td>
              <td className="w-14 ps-2 text-right text-muted-foreground">{pct(r.mdd)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  )
}
