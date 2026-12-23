"use client"

import { Table, TableBody, TableCaption, TableCell, TableFooter, TableHeader, TableRow, TableHead } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { Fragment } from "react"

import { tint } from "@/components/charts/heat-table"
import { SortHead } from "@/components/sort-head"
import { direction, pct } from "@/lib/format"
import { useQueryState } from "@/lib/query"

import { following } from "./order"

type Result = { cagr_pct: number; mdd_pct: number }
export type RuleMarket = { key: string; name: string; index: string; result: Result; /** Settings tried, and how many of them beat the index. */ tried: number; beat: number; /** Why its numbers are too good, when they are. */ warning?: string }
export type RuleGroup = { name: string; note: string; rows: { name: string; note?: string; results: (Result | undefined)[] }[] }

const FULL = 20 // %p at which a cell is fully tinted

/** Rules down, markets across: how far each ended above or below that market's index, with its growth and deepest fall. */
export function RuleMatrix({ caption, markets, groups }: { caption: string; markets: RuleMarket[]; groups: RuleGroup[] }) {
  const [sort, setSort] = useQueryState("sort", "none"), by = markets.findIndex((m) => m.key === sort.replace("-", ""))
  const lead = (row: RuleGroup["rows"][number], i: number) => { const r = row.results[i]; return r && r.cagr_pct - markets[i]!.result.cagr_pct }
  const shown = by < 0 ? groups : [{ name: "", note: "", rows: groups.flatMap((g) => g.rows).sort((a, b) => ((lead(b, by) ?? -Infinity) - (lead(a, by) ?? -Infinity)) * (sort.startsWith("-") && lead(a, by) != null && lead(b, by) != null ? -1 : 1)) }]
  return (
    <div className="overflow-hidden rounded-xl border">
      <Table>
        <TableCaption className="sr-only">{caption}</TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead scope="col">규칙</TableHead>
            {markets.map((m, i) => (
              <SortHead key={m.key} label={m.name} desc={by === i ? !sort.startsWith("-") : null} onSort={() => setSort(following(sort, m.key))} className="px-1.5 break-keep whitespace-normal sm:px-2 md:w-[14%]">
                {m.warning && <span className="block pb-1 text-[0.7rem] font-normal text-muted-foreground">{m.warning}</span>}
              </SortHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {shown.map((group) => (
            <Fragment key={group.name}>
              {group.name && (
                <TableRow className="hover:bg-transparent">
                  <th scope="colgroup" colSpan={markets.length + 1} className="px-2 pt-4 pb-2 text-left text-xs font-semibold break-keep">{group.name} <span className="font-normal text-muted-foreground">{group.note}</span></th>
                </TableRow>
              )}
              {group.rows.map((row) => (
                <TableRow key={row.name} className="hover:bg-transparent">
                  <th scope="row" className="p-2 text-left align-top font-medium break-keep">
                    {row.name}
                    {row.note && <span className="hidden max-w-80 text-[0.7rem] font-normal text-muted-foreground md:block">{row.note}</span>}
                  </th>
                  {markets.map((m, i) => {
                    const r = row.results[i], gap = lead(row, i)
                    if (!r || gap == null) return <TableCell key={m.key} className="px-1.5 text-right align-top text-muted-foreground sm:px-2">–</TableCell>
                    return (
                      <TableCell key={m.key} className="px-1.5 text-right align-top sm:px-2" style={m.warning ? undefined : tint(gap, FULL)}>
                        <span className={cn("block text-sm", m.warning ? "text-muted-foreground" : cn("font-semibold", direction(gap) === "up" ? "text-up" : "text-down"))}>{pct(gap)}<span className="max-sm:hidden">p</span></span>
                        <span className="block text-[0.7rem] text-muted-foreground"><span className="sr-only">CAGR </span>{pct(r.cagr_pct)}</span>
                        <span className="block text-[0.7rem] text-muted-foreground"><span className="sr-only">MDD </span>{pct(r.mdd_pct)}</span>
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
            <th scope="row" className="p-2 text-left align-top font-medium">지수</th>
            {markets.map((m) => (
              <TableCell key={m.key} className="px-1.5 text-right align-top sm:px-2">
                <span className="block text-sm"><span className="sr-only">CAGR </span>{pct(m.result.cagr_pct)}</span>
                <span className="block text-[0.7rem] text-muted-foreground"><span className="sr-only">MDD </span>{pct(m.result.mdd_pct)}</span>
                <span className="block text-[0.7rem] break-keep whitespace-normal text-muted-foreground">{m.index}</span>
              </TableCell>
            ))}
          </TableRow>
          <TableRow className="border-t hover:bg-transparent">
            <th scope="row" className="p-2 text-left align-top font-medium break-keep">지수를 넘은 교체 설정</th>
            {markets.map((m) => (
              <TableCell key={m.key} className="px-1.5 text-right align-top sm:px-2">
                {m.beat}<span className="text-muted-foreground">/{m.tried}</span>
                <span aria-hidden className="mt-1 ml-auto block h-1 max-w-24 rounded-full bg-muted"><span className="block h-full rounded-full bg-muted-foreground/60" style={{ width: `${(m.beat / m.tried) * 100}%` }} /></span>
              </TableCell>
            ))}
          </TableRow>
        </TableFooter>
      </Table>
    </div>
  )
}
