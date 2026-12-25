"use client"

import { SliderControl, SliderRoot, SliderThumb, SliderTrack } from "@workspace/ui/components/slider"
import { cn } from "@workspace/ui/lib/utils"

import { date } from "@/lib/format"

const QUARTERS = new Set(["01", "04", "07", "10"])

/** The year as a slider: its track is the market itself, every share weighted equally, so a week is found by what happened. */
export function WeekSlider({ dates, index, week, playing, onSeek }: { dates: string[]; index: number[]; week: number; playing: boolean; onSeek: (week: number) => void }) {
  const last = dates.length - 1, low = Math.min(...index), high = Math.max(...index)
  const x = (i: number) => (i / last) * 100, y = (v: number) => 34 - ((v - low) / (high - low || 1)) * 30
  const line = index.map((v, i) => `${x(i).toFixed(2)},${y(v).toFixed(2)}`).join(" ")
  const months = dates.flatMap((day, i) => (i > 0 && day.slice(5, 7) !== dates[i - 1]!.slice(5, 7) && QUARTERS.has(day.slice(5, 7)) ? [{ i, text: `${Number(day.slice(5, 7))}월` }] : []))
  const part = (className: string) => (
    <svg viewBox="0 0 100 36" preserveAspectRatio="none" className={cn("absolute inset-0 size-full", className)}>
      <polygon points={`0,36 ${line} 100,36`} fill="currentColor" fillOpacity="0.12" />
      <polyline points={line} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
    </svg>
  )
  return (
    <SliderRoot value={week} min={0} max={last} largeStep={4} format={(i) => date(dates[i])} onValueChange={(i) => onSeek(i as number)} className="w-full min-w-0">
      <SliderControl className="relative block h-13 cursor-pointer touch-none px-2 select-none">
        <SliderTrack className="relative h-9">
          <span aria-hidden>
            {part("text-chart-muted")}
            <span className={cn("absolute inset-0 bg-background", playing && "transition-[clip-path] duration-[420ms] ease-linear")} style={{ clipPath: `inset(0 ${100 - x(week)}% 0 0)` }}>{part("text-primary")}</span>
          </span>
          <SliderThumb aria-label="지도에서 볼 날짜" className={cn("group/thumb z-10 h-9 w-6 outline-none", playing && "transition-[inset-inline-start,inset-inline-end] duration-[420ms] ease-linear")}>
            <span className="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-foreground" />
            <span className="absolute bottom-0 left-1/2 size-3.5 -translate-x-1/2 translate-y-1/2 rounded-full border-2 border-background bg-foreground group-focus-within/thumb:ring-3 group-focus-within/thumb:ring-ring" />
          </SliderThumb>
        </SliderTrack>
        <span aria-hidden className="relative mt-2 block h-3 text-[0.65rem] leading-3 text-muted-foreground">
          {months.map(({ i, text }) => <span key={i} className="absolute -translate-x-1/2" style={{ left: `${x(i)}%` }}>{text}</span>)}
        </span>
      </SliderControl>
    </SliderRoot>
  )
}
