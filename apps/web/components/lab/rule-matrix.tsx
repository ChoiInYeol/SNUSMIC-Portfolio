"use client"

import { Table, TableBody, TableCaption, TableCell, TableFooter, TableHeader, TableRow, TableHead } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { Fragment } from "react"

import { tint } from "@/components/charts/heat-table"
import { SortHead } from "@/components/sort-head"
import { direction, pct } from "@/lib/format"
import { useOrder } from "@/lib/query"


type Result = { cagr_pct: number; mdd_pct: number }
export type RuleMarket = { key: string; name: string; index: string; result: Result; /** The first year of its results. */ since: string; /** Said under the name when its numbers are too good. */ warning?: string }
export type RuleGroup = { name: string; note: string; rows: { name: string; note: string; results: (Result | undefined)[] }[] }

const FULL = 20 // %p at which a cell is fully tinted

/** The names stand beside the numbers where there is room; on a phone the text above the table gives their order. */
const Growth = ({ of: r }: { of: Result }) => (
  <>
    <span className="block text-[0.7rem] text-muted-foreground"><span className="max-md:sr-only">CAGR </span>{pct(r.cagr_pct)}</span>
    <span className="block text-[0.7rem] text-muted-foreground"><span className="max-md:sr-only">MDD </span>{pct(r.mdd_pct)}</span>
  </>
)

/** Rules down, markets across: how far each ended above or below that market's index, with its growth and deepest fall. */
export function RuleMatrix({ caption, markets, groups }: { caption: string; markets: RuleMarket[]; groups: RuleGroup[] }) {
  const { key: sort, turned, press, pick } = useOrder("sort", ["none", ...markets.map((m) => m.key)], "none"), by = markets.findIndex((m) => m.key === sort)
  const lead = (row: RuleGroup["rows"][number], i: number) => { const r = row.results[i]; return r && r.cagr_pct - markets[i]!.result.cagr_pct }
  const rows = groups.flatMap((g) => g.rows)
  const shown = by < 0 ? groups : [{ name: "", note: "", rows: [...rows].sort((a, b) => ((lead(b, by) ?? -Infinity) - (lead(a, by) ?? -Infinity)) * (turned && lead(a, by) != null && lead(b, by) != null ? -1 : 1)) }]
  return (
    <>
      <div className="overflow-hidden rounded-xl border">
        <Table>
          <TableCaption className="sr-only">{caption}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col" className="h-auto py-2 align-top">매매법</TableHead>
              {markets.map((m, i) => (
                <SortHead key={m.key} label={m.name} desc={by === i ? !turned : null} onSort={() => (by === i && turned ? pick("none") : press(m.key))} className="h-auto px-1.5 py-2 align-top whitespace-normal sm:px-2 md:w-[14%]">
                  {[`${m.since}년부터`, m.warning].map((line) => line && <span key={line} className="block text-[0.65rem] font-normal text-muted-foreground">{line}</span>)}
                </SortHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((group) => (
              <Fragment key={group.name}>
                {group.name && (
                  <TableRow className="hover:bg-transparent">
                    <th scope="colgroup" colSpan={markets.length + 1} className="px-2 pt-4 pb-2 text-left text-xs font-semibold">{group.name}<span className="mt-0.5 block font-normal text-pretty text-muted-foreground">{group.note}</span></th>
                  </TableRow>
                )}
                {group.rows.map((row) => (
                  <TableRow key={row.name} className="hover:bg-transparent">
                    <th scope="row" className="p-2 text-left align-top font-medium">
                      {row.name}
                      <span className="hidden max-w-80 text-[0.7rem] font-normal text-pretty text-muted-foreground md:block">{row.note}</span>
                    </th>
                    {markets.map((m, i) => {
                      const r = row.results[i], gap = lead(row, i)
                      if (!r || gap == null) return <TableCell key={m.key} className="px-1.5 text-right align-top text-muted-foreground sm:px-2"><span aria-hidden>–</span><span className="sr-only">계산하지 않음</span></TableCell>
                      return (
                        <TableCell key={m.key} className="px-1.5 text-right align-top sm:px-2" style={m.warning ? undefined : tint(gap, FULL)}>
                          <span className={cn("block sm:text-sm", m.warning ? "text-muted-foreground" : cn("font-semibold", direction(gap) === "up" ? "text-up" : "text-down"))}><span className="sr-only">지수보다 연 </span>{pct(gap)}p</span>
                          <Growth of={r} />
                        </TableCell>
                      )
                    })}
                  </TableRow>
                ))}
              </Fragment>
            ))}
          </TableBody>
          <TableFooter className="bg-transparent font-normal">
            <TableRow className="hover:bg-transparent">
              <th scope="row" className="p-2 text-left align-top font-medium">지수를 그대로 보유</th>
              {markets.map((m) => <TableCell key={m.key} className="px-1.5 text-right align-top whitespace-normal sm:px-2">{m.index}<Growth of={m.result} /></TableCell>)}
            </TableRow>
          </TableFooter>
        </Table>
      </div>
      <details className="mt-3 text-xs/relaxed text-muted-foreground md:hidden">
        <summary className="tap-area w-fit cursor-pointer underline-offset-4 hover:text-foreground hover:underline">매매법 설명</summary>
        <dl className="mt-2 grid gap-y-3">
          {rows.map((row) => <div key={row.name}><dt className="font-medium text-foreground">{row.name}</dt><dd>{row.note}</dd></div>)}
        </dl>
      </details>
    </>
  )
}
