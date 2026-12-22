import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { pct } from "@/lib/format"

export type Result = { cagr_pct: number; mdd_pct: number }

/** Red for a result above the index of its column, stronger with the gap, full at 20%p. */
const tint = (gap: number) => `color-mix(in oklch, var(--up) ${Math.round(Math.min(1, gap / 20) * 30)}%, transparent)`

/** Rules down, markets across: CAGR with MDD under it, and the index in the last row. */
export function ResultTable({ caption, markets, rows }: {
  caption: string
  markets: { label: string; index: string; result: Result }[]
  rows: { name: string; note?: string; results: (Result | undefined)[] }[]
}) {
  return (
    <div className="overflow-hidden rounded-xl border">
      <Table>
        <TableCaption className="sr-only">{caption}</TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead scope="col">규칙</TableHead>
            {markets.map((m) => <TableHead key={m.label} scope="col" className="text-right">{m.label}</TableHead>)}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={row.name}>
              <th scope="row" className="p-2 text-left font-medium break-keep">
                {row.name}
                {row.note && <span className="hidden text-[0.7rem] font-normal text-muted-foreground sm:block">{row.note}</span>}
              </th>
              {markets.map((m, i) => {
                const r = row.results[i]
                const gap = r ? r.cagr_pct - m.result.cagr_pct : 0
                return (
                  <TableCell key={m.label} className="text-right align-top" style={gap > 0 ? { background: tint(gap) } : undefined}>
                    {r ? (
                      <>
                        <span className={gap > 0 ? "block text-sm font-semibold" : "block text-sm text-muted-foreground"}>{pct(r.cagr_pct)}</span>
                        <span className="block text-[0.7rem] text-muted-foreground">{pct(r.mdd_pct)}</span>
                      </>
                    ) : "–"}
                  </TableCell>
                )
              })}
            </TableRow>
          ))}
          <TableRow className="border-t-2">
            <th scope="row" className="p-2 text-left font-medium">지수</th>
            {markets.map((m) => (
              <TableCell key={m.label} className="text-right align-top">
                <span className="block text-sm">{pct(m.result.cagr_pct)}</span>
                <span className="block text-[0.7rem] text-muted-foreground"><span className="hidden sm:inline">{m.index}, </span>{pct(m.result.mdd_pct)}</span>
              </TableCell>
            ))}
          </TableRow>
        </TableBody>
      </Table>
    </div>
  )
}
