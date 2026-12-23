"use client"

import { IconCheck, IconPhotoDown, IconTable } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { Toggle } from "@workspace/ui/components/toggle"
import { cn } from "@workspace/ui/lib/utils"
import { useEffect, useState } from "react"

import { Signed } from "@/components/signed"
import { date, pct } from "@/lib/format"
import { fallsFrom, periodEnds } from "@/lib/ranges"

import { isChange, textOf, valueOn } from "./series"
import type { PlotProps } from "./time-chart"

type Drawn = Pick<PlotProps, "label" | "series" | "format" | "scale" | "falls" | "timeline">

export const PLOT_HEIGHT = "h-72 sm:h-80"

/** The chart's numbers at the end of each year, quarter or month in view, newest first. */
export function ChartTable({ label, series, format, scale, falls, timeline: { dates, view }, className }: Drawn & { className?: string }) {
  const days = periodEnds(dates, view.from, view.to).reverse()
  const fallen = falls ? series.map((s) => (s.pane ? null : fallsFrom(s.values, view.from))) : null
  return (
    <div tabIndex={0} role="region" aria-label={`${label} 표`} className={cn("overflow-y-auto rounded-lg border outline-none focus-visible:ring-2 focus-visible:ring-ring", PLOT_HEIGHT, className)}>
      <Table>
        <TableCaption className="sr-only">{label}</TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead scope="col">날짜</TableHead>
            {series.map((s) => <TableHead key={s.key} scope="col" className="text-right">{s.label}</TableHead>)}
          </TableRow>
        </TableHeader>
        <TableBody>
          {days.map((day) => (
            <TableRow key={day}>
              <th scope="row" className="p-2 text-left font-normal whitespace-nowrap text-muted-foreground tabular-nums">{date(dates[day])}</th>
              {series.map((s, i) => {
                const value = valueOn(s, day, view.from, scale)
                return (
                  <TableCell key={s.key} className="text-right">
                    {value == null ? "–" : isChange(s, scale) ? <Signed value={value} /> : textOf(s, value, format)}
                    {fallen?.[i] && <span className="block text-[0.7rem] text-muted-foreground">고점 대비 {pct(fallen[i][day])}</span>}
                  </TableCell>
                )
              })}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

const DONE = { copied: "그림을 복사했습니다.", saved: "그림을 저장했습니다.", shared: "", failed: "그림을 만들지 못했습니다." } as const

/** A table instead of the drawing, and a picture of it for a messenger: the share sheet on a phone, the clipboard elsewhere. */
export function ChartTools({ asTable, onTable, ...drawn }: Drawn & { asTable: boolean; onTable: (on: boolean) => void }) {
  const [done, setDone] = useState<keyof typeof DONE | null>(null)
  useEffect(() => {
    if (!done) return
    const timer = setTimeout(() => setDone(null), 2500)
    return () => clearTimeout(timer)
  }, [done])

  async function send() {
    const plot = drawn.timeline.chart.current?.picture()
    if (plot) setDone(await import("./chart-picture").then((m) => m.sendPicture(plot, drawn)).catch(() => "failed" as const))
  }

  return (
    <div className="flex items-center gap-0.5">
      <Toggle size="sm" pressed={asTable} onPressedChange={onTable} aria-label="표로 보기" title="표로 보기" className="text-muted-foreground aria-pressed:text-foreground"><IconTable aria-hidden className="size-4" /></Toggle>
      <Button size="icon-sm" variant="ghost" disabled={asTable} onClick={send} aria-label="그림으로 내보내기" title="그림으로 내보내기" className="text-muted-foreground">
        {done && done !== "failed" ? <IconCheck aria-hidden className="size-4" /> : <IconPhotoDown aria-hidden className="size-4" />}
      </Button>
      <span role="status" className="sr-only">{done && DONE[done]}</span>
    </div>
  )
}
