import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { DotKey, Dots, toneOf, type Look } from "@/components/charts/dots"
import { pct } from "@/lib/format"

export type EffectColumn = { name: string; look: Look }
export type EffectRow = { group: string; name: string; values: number[]; /** What the values are averages of. */ all?: number[] }

const bare = (value: number) => pct(value).replace("%", "")

export const EffectKey = ({ columns }: { columns: EffectColumn[] }) => (
  <span className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">{columns.map((c) => <DotKey key={c.name} look={c.look}>{c.name}</DotKey>)}</span>
)

/** What one condition added or took away in each period, as marks on one scale. The bar is coloured when every period (and list) agrees. */
export function EffectTable({ caption, columns, rows, ends }: { caption: string; columns: EffectColumn[]; rows: EffectRow[]; ends: [number, number] }) {
  return (
    <div className="overflow-hidden rounded-xl border">
      <Table>
        <TableCaption className="sr-only">{caption}</TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead scope="col">조건</TableHead>
            <TableHead scope="col" className="w-2/5" aria-label="기간별 차이" />
            {columns.map((c) => <TableHead key={c.name} scope="col" className="hidden text-right sm:table-cell">{c.name}</TableHead>)}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => (
            <TableRow key={`${r.group}-${r.name}`}>
              <th scope="row" className="p-2 text-left font-normal break-keep">
                <span className="text-muted-foreground">{r.group}</span> <span className="font-medium">{r.name}</span>
                <span aria-hidden className="block text-[0.7rem] text-muted-foreground tabular-nums sm:hidden">{r.values.map(bare).join(" / ")}</span>
              </th>
              <TableCell>
                <Dots dots={r.values.map((value, i) => ({ value, look: columns[i]!.look }))} all={r.all} tone={toneOf(r.all ?? r.values)} ends={ends} />
                <span className="sr-only sm:hidden">{r.values.map((value, i) => `${columns[i]!.name} ${pct(value)}p`).join(", ")}</span>
              </TableCell>
              {r.values.map((value, i) => <TableCell key={columns[i]!.name} className="hidden text-right sm:table-cell">{bare(value)}</TableCell>)}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
