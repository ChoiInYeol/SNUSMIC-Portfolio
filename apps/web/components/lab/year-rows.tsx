"use client"

import { IconChevronDown } from "@tabler/icons-react"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { Fragment, useState } from "react"

import { tint } from "@/components/charts/heat-table"
import { heat } from "@/components/growth/shades"
import { Signed } from "@/components/signed"
import { pct } from "@/lib/format"
import type { Factory } from "@/lib/schemas"

import { StateSketch } from "./market-state"

export type Calendar = Pick<Factory, "years" | "index_years" | "states">
/** `choice` is what a line stands for where its name does not say it. */
export type YearLine = { key: string; name: string; choice?: string; note?: string; gap: number; count: string; extra?: string; years: (number | null)[]; states: (number | null)[] }
export type YearGroup = { key: string; name?: string; note?: string; lines: YearLine[] }
type Heads = { name: string; gap: string; count: string; extra?: string }

const NO_DATA = "자료 없음"
const INDEX_FULL = 40 // % of the KOSPI's own row

/**
 * Differences by year as strips of colour, one below the other. All rows are read together: pointing at a year puts its
 * numbers in every row, the KOSPI's own return first, since a difference means little without it.
 */
export function YearRows({ caption, heads, calendar: { years, index_years, states }, groups, full, withStates = false, detail }: {
  caption: string
  heads: Heads
  calendar: Calendar
  groups: YearGroup[]
  /** %p at which a cell has its full colour. */
  full: number
  /** Four more cells for the states of the market. */
  withStates?: boolean
  /** What opens below a line. */
  detail?: (key: string) => React.ReactNode
}) {
  const [at, setAt] = useState<number | null>(null), [open, setOpen] = useState<string | null>(null)
  const n = years.length, last = n + (withStates ? states.length : 0) - 1
  const nameOf = (i: number) => (i < n ? `${years[i]}년` : states[i - n]!.name)
  const valueOf = (line: Pick<YearLine, "years" | "states">, i: number) => (i < n ? line.years[i] : line.states[i - n]) ?? null
  const index: Pick<YearLine, "years" | "states"> = { years: index_years, states: states.map((s) => s.index) }

  /** The cell under the pointer; a finger that slides along keeps reading. */
  const read = (event: React.PointerEvent) => {
    const cell = document.elementFromPoint(event.clientX, event.clientY)?.closest<HTMLElement>("[data-at]")
    if (cell && event.currentTarget.contains(cell)) setAt(Number(cell.dataset.at))
    else if (event.pointerType === "mouse") setAt(null)
  }
  const pointing = { onPointerMove: read, onPointerDown: read, onPointerLeave: (event: React.PointerEvent) => { if (event.pointerType === "mouse") setAt(null) } }
  const keys = {
    role: "slider", tabIndex: 0, "aria-label": "모든 줄에서 볼 연도", "aria-valuemin": 0, "aria-valuemax": last, "aria-valuenow": at ?? last, "aria-valuetext": at === null ? "모든 해" : `${nameOf(at)}, 코스피 ${pct(valueOf(index, at))}`,
    onBlur: () => setAt(null),
    onKeyDown: (event: React.KeyboardEvent) => {
      const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key], next = event.key === "Home" ? 0 : event.key === "End" ? last : event.key === "Escape" ? null : step ? Math.min(last, Math.max(0, at === null ? last : at + step)) : undefined
      if (next === undefined) return
      event.preventDefault()
      setAt(next)
    },
  }

  const strip = (line: Pick<YearLine, "years">, scale: number) => (
    <span aria-hidden className="flex touch-pan-y gap-0.5">
      {years.map((year, i) => {
        const value = line.years[i]
        return <span key={year} data-at={i} className={cn("h-5 min-w-0 flex-1 rounded-[3px]", value == null && "border border-dashed", at === i && "outline-2 outline-offset-1 outline-foreground")} style={value == null ? undefined : { background: heat(value, scale) }} />
      })}
    </span>
  )
  const stateCells = (line: Pick<YearLine, "states">, scale: number, unit = "") => (
    <span aria-hidden className="flex touch-pan-y gap-0.5">
      {states.map((s, i) => {
        const value = line.states[i] ?? null
        return <span key={s.key} data-at={n + i} className={cn("grid h-5 min-w-0 flex-1 place-items-center rounded-[3px] text-[0.6875rem] tabular-nums", at === n + i && "outline-2 outline-offset-1 outline-foreground")} style={value === null ? undefined : tint(value, scale)}>{value === null ? "없음" : pct(value, 1).replace("%", unit)}</span>
      })}
    </span>
  )
  const stateNames = (own: boolean) => (
    <span className="flex gap-0.5">
      {states.map((s, i) => (
        <span key={s.key} data-at={n + i} title={s.note} className={cn("flex min-w-0 flex-1 flex-col items-center gap-1 text-center text-[0.6875rem] leading-tight font-normal text-balance whitespace-normal", at === n + i ? "text-foreground" : "text-muted-foreground")}>
          <StateSketch state={s.key} className="h-5 w-8" /><span className="flex-1">{s.name}</span>{own && <span className="text-foreground tabular-nums">연 {pct(s.index)}</span>}
        </span>
      ))}
    </span>
  )
  const axis = (
    <span className="relative flex h-4 gap-0.5 text-[0.6875rem] font-normal text-muted-foreground tabular-nums">
      {years.map((year, i) => <span key={year} data-at={i} className="relative min-w-0 flex-1">{(at !== null && at < n ? at === i : year % 5 === 0) && <span className={cn("absolute left-1/2 -translate-x-1/2", at === i && "font-semibold text-foreground")}>{year}</span>}</span>)}
    </span>
  )
  const spoken = (value: number | null | undefined, unit: string) => (value == null ? NO_DATA : `${pct(value)}${unit}`)
  const said = (line: Pick<YearLine, "years" | "states">, unit: string) => [...years.map((year, i) => `${year}년 ${spoken(line.years[i], unit)}`), ...(withStates ? states.map((s, i) => `${s.name} ${spoken(line.states[i], unit)}`) : [])].join(", ")
  const value = (line: YearLine) => { const v = at === null ? line.gap : valueOf(line, at); return v === null ? <span className="font-normal text-muted-foreground">{NO_DATA}</span> : <Signed value={v} points /> }
  // A function and not a component: one defined here would be new at every render, and its button would lose the focus.
  const name = (line: YearLine) => {
    const words = <span className="min-w-0"><span className="block text-sm font-medium">{line.name}</span>{line.choice && <span className="block text-xs/relaxed font-normal text-pretty">{line.choice}</span>}{line.note && <span className="block text-xs/relaxed font-normal text-pretty text-muted-foreground">{line.note}</span>}</span>
    if (!detail) return words
    return (
      <button type="button" aria-expanded={open === line.key} onClick={() => setOpen(open === line.key ? null : line.key)} className="flex w-full items-start gap-1.5 rounded-sm text-left outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <IconChevronDown aria-hidden className={cn("mt-0.5 size-4 shrink-0 text-muted-foreground transition-transform", open !== line.key && "-rotate-90")} />{words}
      </button>
    )
  }
  const columns = 4 + Number(!!heads.extra) + Number(withStates)

  return (
    <div {...pointing}>
      <div className="hidden overflow-hidden rounded-xl border lg:block">
        <Table className="table-fixed">
          <TableCaption className="sr-only">{caption}</TableCaption>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead scope="col" className="h-12">{heads.name}</TableHead>
              <TableHead scope="col" className="w-28 text-right leading-tight text-balance whitespace-normal">{at === null ? heads.gap : nameOf(at)}</TableHead>
              <TableHead scope="col" className="w-24 text-right leading-tight text-balance whitespace-normal">{heads.count}</TableHead>
              {heads.extra && <TableHead scope="col" className="w-36 text-right">{heads.extra}</TableHead>}
              <TableHead className={cn("ps-6", withStates ? "w-80" : "w-96")}>
                <span {...keys} className="block rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring">{axis}</span>
              </TableHead>
              {withStates && <TableHead className="w-68 py-2">{stateNames(false)}</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow className="hover:bg-transparent">
              <th scope="row" className="p-2 text-left font-normal text-muted-foreground">코스피 수익률</th>
              <TableCell className="text-right text-muted-foreground">{at !== null && pct(valueOf(index, at))}</TableCell>
              <TableCell />
              {heads.extra && <TableCell />}
              <TableCell className="ps-6"><span className="sr-only">{said(index, "")}</span>{strip(index, INDEX_FULL)}</TableCell>
              {withStates && <TableCell className="text-muted-foreground">{stateCells(index, INDEX_FULL)}</TableCell>}
            </TableRow>
            {groups.map((group) => (
              <Fragment key={group.key}>
                {group.name && <TableRow className="hover:bg-transparent"><th scope="colgroup" colSpan={columns} className="px-2 pt-6 pb-2 text-left text-sm font-semibold">{group.name}{group.note && " "}{group.note && <span className="ms-1 text-xs font-normal text-muted-foreground">{group.note}</span>}</th></TableRow>}
                {group.lines.map((line) => (
                  <Fragment key={line.key}>
                    <TableRow className={cn(open === line.key && "border-b-0")}>
                      <th scope="row" className="p-2 text-left whitespace-normal">{name(line)}</th>
                      <TableCell className="text-right text-sm font-semibold">{value(line)}</TableCell>
                      <TableCell className="text-right text-muted-foreground">{line.count}</TableCell>
                      {heads.extra && <TableCell className="text-right text-muted-foreground">{line.extra}</TableCell>}
                      <TableCell className="ps-6"><span className="sr-only">{said(line, "p")}</span>{strip(line, full)}</TableCell>
                      {withStates && <TableCell>{stateCells(line, full)}</TableCell>}
                    </TableRow>
                    {open === line.key && <TableRow className="bg-muted/50 hover:bg-muted/50"><TableCell colSpan={columns} className="px-7 pt-0 pb-5 whitespace-normal">{detail!(line.key)}</TableCell></TableRow>}
                  </Fragment>
                ))}
              </Fragment>
            ))}
          </TableBody>
        </Table>
      </div>

      <div className="flex flex-col gap-4 lg:hidden">
        <div className="flex flex-col gap-1">
          <p className="flex items-baseline justify-between text-xs text-muted-foreground"><span>코스피 수익률</span><span className="tabular-nums">{at !== null && `${nameOf(at)} ${pct(valueOf(index, at))}`}</span></p>
          {strip(index, INDEX_FULL)}
          <span {...keys} className="block rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring">{axis}</span>
          {withStates && <div className="mt-2">{stateNames(true)}</div>}
        </div>
        {groups.map((group) => (
          <section key={group.key} aria-label={group.name ?? caption}>
            {group.name && <h3 className="mt-2 mb-1 text-sm font-semibold">{group.name}</h3>}
            {group.note && <p className="mb-2 text-xs/relaxed text-muted-foreground">{group.note}</p>}
            <ul className="divide-y border-y">
              {group.lines.map((line) => (
                <li key={line.key} className="flex flex-col gap-2 py-3">
                  <div className="flex items-start justify-between gap-3">
                    {name(line)}
                    <span className="shrink-0 text-right"><span className="block text-sm font-semibold">{value(line)}</span><span className="block text-[0.6875rem] text-muted-foreground tabular-nums">{at === null ? line.count : nameOf(at)}</span></span>
                  </div>
                  <span className="sr-only">{said(line, "p")}</span>
                  {strip(line, full)}
                  {withStates && <span className="flex flex-col gap-0.5"><span aria-hidden className="flex gap-0.5">{states.map((s) => <span key={s.key} className="grid flex-1 place-items-center"><StateSketch state={s.key} className="h-4 w-7" /></span>)}</span>{stateCells(line, full, "%p")}</span>}
                  {open === line.key && detail!(line.key)}
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  )
}
