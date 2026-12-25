"use client"

import { IconPlayerPauseFilled, IconPlayerPlayFilled } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { SliderControl, SliderRoot, SliderThumb, SliderTrack } from "@workspace/ui/components/slider"
import { cn } from "@workspace/ui/lib/utils"
import { useEffect, useEffectEvent, useState } from "react"

import { StateSketch, type MarketState } from "@/components/lab/market-state"

const PACE = 1100 // ms a year while playing

/** The years as a slider on top of what happened in them: how much better or worse than the KOSPI the average of all combinations did. */
export function YearPicker({ years, gaps, at, onPick }: { years: number[]; gaps: number[]; at: number; onPick: (at: number) => void }) {
  const [playing, setPlaying] = useState(false), last = years.length - 1, most = Math.max(...gaps.map(Math.abs))
  const x = (i: number) => (i / last) * 100
  const step = useEffectEvent(() => { if (at >= last) setPlaying(false); else onPick(at + 1) })
  useEffect(() => {
    if (!playing) return
    const timer = setInterval(() => step(), PACE)
    return () => clearInterval(timer)
  }, [playing])
  const play = () => { if (!playing && at >= last) onPick(0); setPlaying(!playing) }
  return (
    <div className="flex items-center gap-2">
      <Button variant="outline" size="icon-lg" onClick={play} aria-label={playing ? "멈추기" : `${years[0]}년부터 차례로 보기`} title={playing ? "멈추기" : `${years[0]}년부터 차례로 보기`} className="mb-4 shrink-0">
        {playing ? <IconPlayerPauseFilled /> : <IconPlayerPlayFilled />}
      </Button>
      <SliderRoot value={at} min={0} max={last} largeStep={5} format={(i) => `${years[i]}년`} onValueChange={(i) => { setPlaying(false); onPick(i as number) }} className="w-full min-w-0">
        <SliderControl className="relative block cursor-pointer touch-none px-3 select-none">
          <SliderTrack className="relative h-12">
            <span aria-hidden className="absolute -inset-x-3 top-1/2 h-px bg-border" />
            {gaps.map((gap, i) => (
              <span
                key={years[i]} aria-hidden className={cn("absolute w-1.5 -translate-x-1/2 transition-opacity sm:w-2", gap > 0 ? "bottom-1/2 rounded-t-[3px] bg-up" : "top-1/2 rounded-b-[3px] bg-down", i !== at && "opacity-35")}
                style={{ left: `${x(i)}%`, height: `${(Math.abs(gap) / most) * 48}%` }}
              />
            ))}
            <SliderThumb aria-label="지도에서 볼 연도" className="group/thumb z-10 h-12 w-6 outline-none">
              <span className="absolute -inset-y-1 inset-x-0.5 rounded-md border-2 border-foreground group-focus-within/thumb:ring-3 group-focus-within/thumb:ring-ring/50" />
            </SliderThumb>
          </SliderTrack>
          <span aria-hidden className="relative mt-2 block h-3 text-[0.6875rem] leading-3 text-muted-foreground tabular-nums">
            {years.map((year, i) => (i === at || (year % 5 === 0 && Math.abs(i - at) > 1)) && <span key={year} className={cn("absolute -translate-x-1/2", i === at && "font-semibold text-foreground")} style={{ left: `${x(i)}%` }}>{year}</span>)}
          </span>
        </SliderControl>
      </SliderRoot>
    </div>
  )
}

/** The four states of the market, each with the way the KOSPI lies to its average drawn beside the name. */
export function StatePicker({ states, at, onPick }: { states: MarketState[]; at: number; onPick: (at: number) => void }) {
  return (
    <SegmentedControl value={states[at]!.key} onValueChange={(key) => { const next = states.findIndex((s) => s.key === key); if (next >= 0) onPick(next) }} aria-label="시장 상태" className="grid w-full grid-cols-2 sm:grid-cols-4">
      {states.map((s) => <SegmentedControlItem key={s.key} value={s.key} className="flex h-10 items-center justify-center gap-2 px-1.5"><StateSketch state={s.key} className="h-5 w-8" />{s.name}</SegmentedControlItem>)}
    </SegmentedControl>
  )
}
