"use client"

import { useMemo } from "react"

import { date, pct } from "@/lib/format"

const HEIGHT = 56
/** A round number near `value` for the ends of the scale. */
const round = (value: number) => [5, 10, 15, 20, 30, 40, 50, 75, 100].find((step) => step >= value) ?? 100

/**
 * One column per first day: red where starting that day beat the index by now, blue where it did not, taller the wider the
 * gap. It is a slider, so the day can also be picked with a finger or the arrow keys.
 */
export function StartStrip({ dates, leads, from, onPick, unit, label }: {
  dates: string[]
  leads: (number | null)[]
  from: number
  onPick: (day: number) => void
  unit: "%p" | "%"
  label: string
}) {
  const last = dates.length - 1
  const { area, end, limit, over } = useMemo(() => {
    const known = leads.flatMap((v) => (v === null ? [] : [Math.abs(v)])).sort((a, b) => a - b)
    // Starts a year or two ago give wild yearly rates: a tenth of the days may run off the scale so that the others can be read.
    const limit = round(known[Math.floor(known.length * 0.9)] ?? 5), end = known.length
    const y = (v: number) => (HEIGHT / 2) * (1 - Math.max(-1, Math.min(1, v / limit)))
    return { limit, end, over: known.at(-1)! > limit, area: `M0 ${HEIGHT / 2}${leads.slice(0, end).map((v, i) => `L${i} ${y(v!).toFixed(1)}`).join("")}L${end - 1} ${HEIGHT / 2}Z` }
  }, [leads])
  const years = useMemo(() => dates.flatMap((day, i) => (i && day.slice(0, 4) !== dates[i - 1]!.slice(0, 4) ? [{ year: day.slice(0, 4), at: (i / last) * 100 }] : [])), [dates, last])
  const lead = leads[from], write = (v: number) => pct(Math.abs(v), 1, false).replace("%", unit)

  return (
    <div className="flex flex-col gap-1">
      <div className="relative" style={{ height: HEIGHT }}>
        <svg aria-hidden viewBox={`0 0 ${last} ${HEIGHT}`} preserveAspectRatio="none" className="absolute inset-0 size-full overflow-hidden rounded-md bg-muted/60">
          <clipPath id="ahead"><rect width={last} height={HEIGHT / 2} /></clipPath>
          <clipPath id="behind"><rect y={HEIGHT / 2} width={last} height={HEIGHT / 2} /></clipPath>
          <path d={area} clipPath="url(#ahead)" className="fill-up" />
          <path d={area} clipPath="url(#behind)" className="fill-down" />
          <rect width={from} height={HEIGHT} className="fill-background/65" />
          <line x1="0" x2={last} y1={HEIGHT / 2} y2={HEIGHT / 2} vectorEffect="non-scaling-stroke" className="stroke-muted-foreground/60" />
        </svg>
        <span aria-hidden className="pointer-events-none absolute top-0.5 right-0.5 text-[0.65rem] sm:right-1.5 text-muted-foreground tabular-nums">+{limit}{unit}{over && <span className="hidden sm:inline"> 이상</span>}</span>
        <span aria-hidden className="pointer-events-none absolute right-0.5 bottom-0.5 text-[0.65rem] sm:right-1.5 text-muted-foreground tabular-nums">-{limit}{unit}{over && <span className="hidden sm:inline"> 이하</span>}</span>
        {end < last && <span aria-hidden className="pointer-events-none absolute inset-y-0 border-l border-dashed border-muted-foreground/50" style={{ left: `${(end / last) * 100}%` }} />}
        {/* The thumb is 20px wide and a native slider keeps it inside the track: half of it is added on each side, so its middle sits on the day. */}
        <input
          type="range" min={0} max={last} step={1} value={from} onChange={(event) => onPick(Math.min(Number(event.target.value), last - 5))}
          aria-label={label} aria-valuetext={`${date(dates[from])}에 시작하면 ${lead == null ? "1년이 안 되어 계산하지 않음" : `지수보다 ${write(lead)} ${lead > 0 ? "높음" : "낮음"}`}`}
          className="absolute inset-y-0 -left-2.5 m-0 h-full w-[calc(100%+1.25rem)] cursor-ew-resize touch-pan-y appearance-none bg-transparent outline-none [&::-moz-range-thumb]:h-14 [&::-moz-range-thumb]:w-5 [&::-moz-range-thumb]:rounded-none [&::-moz-range-thumb]:border-0 [&::-moz-range-thumb]:bg-[linear-gradient(var(--foreground),var(--foreground))] [&::-moz-range-thumb]:bg-[length:2px_100%] [&::-moz-range-thumb]:bg-center [&::-moz-range-thumb]:bg-no-repeat [&::-webkit-slider-thumb]:h-14 [&::-webkit-slider-thumb]:w-5 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:bg-[linear-gradient(var(--foreground),var(--foreground))] [&::-webkit-slider-thumb]:bg-[length:2px_100%] [&::-webkit-slider-thumb]:bg-center [&::-webkit-slider-thumb]:bg-no-repeat focus-visible:rounded-md focus-visible:ring-2 focus-visible:ring-ring"
        />
        <span aria-hidden className="pointer-events-none absolute top-1/2 size-3 -translate-1/2 rounded-full border-2 border-background bg-foreground" style={{ left: `${(from / last) * 100}%` }} />
      </div>
      <div aria-hidden className="relative h-4 text-[0.65rem] text-muted-foreground tabular-nums">
        {years.map(({ year, at }) => <span key={year} className="absolute -translate-x-1/2" style={{ left: `${at}%` }}>{year}</span>)}
      </div>
    </div>
  )
}
