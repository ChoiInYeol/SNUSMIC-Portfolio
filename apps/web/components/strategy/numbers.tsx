"use client"

import { Checkbox } from "@workspace/ui/components/checkbox"
import { cn } from "@workspace/ui/lib/utils"

import { Swatch } from "@/components/charts/time-chart"
import { date } from "@/lib/format"

import { lookOf, type Line } from "./lines"

export type Row = Line & { cells: React.ReactNode[] }

/** Every line's numbers for the days in view, and which lines are drawn. */
export function Numbers({ on, caption, columns, rows, shown, onShow, extra, note }: {
  /** The day the values are of. */
  on: string
  caption: string
  columns: React.ReactNode[]
  rows: Row[]
  shown: string[]
  onShow?: (key: string, on: boolean) => void
  /** A row that is not a line of its own, such as the money paid in. */
  extra?: { name: React.ReactNode; cells: React.ReactNode[] }
  /** What the columns mean. */
  note: string
}) {
  const cell = "py-1.5 ps-2 text-right whitespace-nowrap"
  return (
    <div className="flex flex-col gap-3">
      <table className="h-fit w-full text-xs tabular-nums">
        <caption className="sr-only">{caption}</caption>
        <thead className="text-muted-foreground">
          <tr className="border-b"><th scope="col" className="py-1.5 text-left font-normal">{date(on)}</th>{columns.map((name, i) => <th key={i} scope="col" className={cn(cell, "font-normal")}>{name}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => {
            const drawn = shown.includes(row.key)
            return (
              <tr key={row.key} className={cn(row.kind === "index" && rows[i - 1]?.kind === "strategy" && "border-t")}>
                <th scope="row" className="py-1.5 text-left font-normal">
                  <label className={cn("flex items-center gap-2", onShow && "cursor-pointer")}>
                    <Checkbox checked={drawn} disabled={!onShow} onCheckedChange={(next) => onShow?.(row.key, next === true)} className="size-3.5 disabled:cursor-default disabled:opacity-100" />
                    <Swatch {...lookOf(row)} />
                    <span className={cn(row.kind === "strategy" && "font-semibold")}>{row.name}</span>
                  </label>
                </th>
                {row.cells.map((value, j) => <td key={j} className={cell}>{value}</td>)}
              </tr>
            )
          })}
          {extra && <tr className="border-t text-muted-foreground"><th scope="row" className="py-1.5 text-left font-normal">{extra.name}</th>{extra.cells.map((value, i) => <td key={i} className={cell}>{value}</td>)}</tr>}
        </tbody>
      </table>
      <p className="text-xs/relaxed text-pretty text-muted-foreground">{note}</p>
    </div>
  )
}
