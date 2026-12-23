import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

import { direction, pct } from "@/lib/format"

export type HeatColumn = { key: string; name: React.ReactNode; note?: string; /** Not tinted, and set apart from the tinted ones before it. */ plain?: boolean }
export type HeatLine = { key: string; name: React.ReactNode; values: (number | null)[]; strong?: boolean; /** Shown on a phone too, where only a few lines fit. */ phone?: boolean }

/** Red for a gain and blue for a loss, stronger with its size, full at 60%. */
export const tint = (value: number, full = 60) => ({ background: `color-mix(in oklch, var(${value > 0 ? "--up" : "--down"}) ${Math.round(Math.min(1, Math.abs(value) / full) * 34)}%, transparent)` })

/** Returns by year (and over a few longer spans), lines down and years across; on a narrow screen the years run down. `gap` is the last line: one of the lines less another. */
export function HeatTable({ caption, head, columns, lines, gap, digits = 1 }: {
  caption: string
  head: string
  columns: HeatColumn[]
  lines: HeatLine[]
  gap: { name: React.ReactNode; values: (number | null)[] }
  digits?: 0 | 1
}) {
  const text = (v: number | null) => pct(v == null ? v : Number(v.toFixed(digits)) || 0, digits) // -0.2 without decimals is 0, not -0
  const narrow = (line: HeatLine) => (line.phone ? "" : "max-sm:hidden")
  const edge = (i: number) => columns[i]!.plain && !columns[i - 1]?.plain
  const Gap = ({ value }: { value: number | null }) => (value == null ? null : <span className={cn("font-semibold", direction(value) === "down" ? "text-down" : "text-up")}>{text(value)}</span>)
  const value = (line: HeatLine, i: number, look: string) => {
    const v = line.values[i] ?? null
    return <TableCell key={`${line.key}-${i}`} className={cn("px-1.5 text-right", look)} style={v == null || columns[i]!.plain ? undefined : tint(v)}>{text(v)}</TableCell>
  }
  return (
    <>
      <div className="hidden overflow-hidden rounded-xl border lg:block">
        <Table>
          <TableCaption className="sr-only">{caption}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">{head}</TableHead>
              {columns.map((c, i) => <TableHead key={c.key} scope="col" className={cn("px-1.5 text-right", edge(i) && "border-l")}>{c.name}{c.note && <span className="block text-[0.7rem] font-normal text-muted-foreground">{c.note}</span>}</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {lines.map((line) => (
              <TableRow key={line.key} className="hover:bg-transparent">
                <th scope="row" className={cn("p-2 text-left whitespace-nowrap", line.strong ? "font-semibold" : "font-normal")}>{line.name}</th>
                {columns.map((_, i) => value(line, i, edge(i) ? "border-l" : ""))}
              </TableRow>
            ))}
            <TableRow className="border-t-2 hover:bg-transparent">
              <th scope="row" className="p-2 text-left font-medium break-keep">{gap.name} <span className="font-normal text-muted-foreground">(%p)</span></th>
              {columns.map((c, i) => <TableCell key={c.key} className={cn("px-1.5 text-right", edge(i) && "border-l")}><Gap value={gap.values[i] ?? null} /></TableCell>)}
            </TableRow>
          </TableBody>
        </Table>
      </div>
      <div className="overflow-hidden rounded-xl border lg:hidden">
        <Table>
          <TableCaption className="sr-only">{caption}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">{head}</TableHead>
              {lines.map((l) => <TableHead key={l.key} scope="col" className={cn("px-1.5 text-right break-keep whitespace-normal", narrow(l))}>{l.name}</TableHead>)}
              <TableHead scope="col" className="text-right">차이</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {columns.map((c, i) => (
              <TableRow key={c.key} className={cn("hover:bg-transparent", edge(i) && "border-t-2")}>
                <th scope="row" className="p-2 text-left font-normal">{c.name}{c.note && <span className="block text-[0.7rem] text-muted-foreground">{c.note}</span>}</th>
                {lines.map((l) => value(l, i, narrow(l)))}
                <TableCell className="text-right"><Gap value={gap.values[i] ?? null} />{gap.values[i] != null && "p"}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </>
  )
}
