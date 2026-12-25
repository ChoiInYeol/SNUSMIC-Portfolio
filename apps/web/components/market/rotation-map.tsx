"use client"

import { IconPlayerPauseFilled, IconPlayerPlayFilled } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { cn } from "@workspace/ui/lib/utils"
import { memo, useEffect, useMemo, useRef, useState } from "react"

import { STAGE_COLOR, STAGE_NAME, STAGE_TEXT } from "@/components/market/stage"
import { WeekSlider } from "@/components/market/week-slider"
import { date, num } from "@/lib/format"
import { between, pathOf, placeLabels, shortName, sizeOf, trail, xOf, yOf, type Point, type Side } from "@/lib/industry-map"
import { dayText, framesOf, MARKET_NAME, type Frame, type Move, type Rotation, type RotationRow } from "@/lib/rotation"
import type { Stage } from "@/lib/schemas"

const TRAIL = 8 // weeks behind the chosen industry
const PACE = 420 // ms a week while playing
const EASE = 90 // ms: how fast the dots close in on where they should be
const WIDE = { width: 556, height: 420, most: 18 }, NARROW = { width: 300, height: 340, most: 9 } // px of the plot at 640 and at 360, and names at most

const rsText = (f: NonNullable<Frame>) => `RS ${num(f.rs)}, 한 달 전 ${num(f.rs - f.change)}`
const place = ({ x, y }: Point) => `translate(${x.toFixed(2)}cqw, ${y.toFixed(2)}cqh)`
const stageAt = ({ x, y }: Point): Stage => (x >= xOf(50) ? (y < yOf(0) ? "주도" : "둔화") : y < yOf(0) ? "개선" : "부진")
const SIDE: Record<Side, string> = {
  right: "left-[calc(100%+4px)] top-1/2 -translate-y-1/2", left: "right-[calc(100%+4px)] top-1/2 -translate-y-1/2",
  top: "bottom-[calc(100%+4px)] left-1/2 -translate-x-1/2", bottom: "top-[calc(100%+4px)] left-1/2 -translate-x-1/2",
  "top-right": "bottom-[calc(85.5%+2px)] left-[calc(85.5%+2px)]", "bottom-right": "top-[calc(85.5%+2px)] left-[calc(85.5%+2px)]",
  "top-left": "bottom-[calc(85.5%+2px)] right-[calc(85.5%+2px)]", "bottom-left": "top-[calc(85.5%+2px)] right-[calc(85.5%+2px)]",
}

/** A comet's tail: each piece a little stronger and wider than the one before it. */
function Trail({ ways, color, live }: { ways: Point[][]; color: string; live?: boolean }) {
  return (
    <g data-trail={live || undefined}>
      {ways.map((way, i) => (
        <path key={i} d={pathOf(way)} fill="none" stroke={`color-mix(in oklab, ${color} ${Math.round(((i + 1) / ways.length) * 80)}%, var(--card))`}
          strokeWidth={1 + (2 * (i + 1)) / ways.length} strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
      ))}
    </g>
  )
}

type Track = { row: RotationRow; frames: Frame[]; points: (Point | null)[]; d: number; small: number }

/**
 * The industries. While they move nothing here is rendered again: the frame loop shifts the bare outer boxes, which cost
 * next to nothing to restyle, and paints a disc anew only when it changes its quadrant.
 */
const Dots = memo(function Dots({ tracks, week, last, moving, fade, labels, own, tab, held, hover, onHover, onSelect }: {
  tracks: Track[]
  week: number
  last: number
  moving: boolean
  fade: boolean
  labels: { wide: Map<string, Side>; narrow: Map<string, Side> } | null
  own: string | null
  tab: string
  held: Set<string>
  hover: string | null
  onHover: (name: string | null) => void
  onSelect: (name: string | null) => void
}) {
  return tracks.map(({ row, frames, points, d, small }) => {
    const { name } = row, on = name === own, f = frames[week], side = (points[week]?.x ?? 0) > 60 ? "left" : "right"
    const label = (where: Side, className?: string) => (
      <span key={where + className} className={cn("pointer-events-none absolute text-[0.7rem] leading-[14px] whitespace-nowrap [text-shadow:0_0_3px_var(--card),0_0_3px_var(--card)]", SIDE[where], on ? "font-semibold text-foreground" : "text-muted-foreground", fade && !on && "animate-in fade-in duration-300", className)}>
        {shortName(name)}{on && !moving && week < last && f && ` ${num(f.rs)}`}
      </span>
    )
    const wide = labels?.wide.get(name), narrow = labels?.narrow.get(name)
    return (
      <div key={name} data-place style={{ transform: place(points[last]!) }} className={cn("absolute top-0 left-0", moving && "will-change-transform", on || hover === name ? "z-20" : d < 20 ? "z-10" : "z-0")}>
        <button
          type="button" data-dot style={{ "--d": `${d}px`, "--small": `${small}px` } as React.CSSProperties}
          tabIndex={name === tab ? 0 : -1} aria-pressed={on}
          aria-label={f ? `${name}, ${STAGE_NAME[f.stage]}, ${rsText(f)}, ${row.stocks}종목${held.has(name) ? ", 전략이 보유한 종목 있음" : ""}` : name}
          onClick={() => onSelect(on ? null : name)}
          onPointerEnter={(e) => { if (e.pointerType === "mouse") onHover(name) }}
          onPointerLeave={() => onHover(null)}
          // The button is what is pressed (at least 24px); the disc inside it is the data. Small discs stay on top.
          className="group grid size-[max(1.5rem,var(--small))] -translate-1/2 place-items-center rounded-full outline-none sm:size-[max(1.5rem,var(--d))]"
        >
          <span data-disc style={{ background: STAGE_COLOR[row.stage] }} className={cn(
            "relative grid size-(--small) place-items-center rounded-full ring-1 ring-card group-hover:ring-2 group-hover:ring-foreground/60 outline-offset-3 outline-ring group-focus-visible:outline-2 sm:size-(--d)",
            on && "ring-2 ring-foreground group-hover:ring-foreground",
          )}>
            {held.has(name) && <span className="size-1.5 rounded-full bg-card ended:hidden" />}
            {hover === name ? (
              <span className={cn("pointer-events-none absolute flex items-center gap-1.5 rounded-md border bg-popover px-2 py-1.5 text-xs leading-none whitespace-nowrap text-popover-foreground shadow-md", SIDE[side])}>
                <span className="font-semibold">{name}</span>{f && !moving && <span className="text-muted-foreground tabular-nums">{rsText(f)}</span>}
              </span>
            ) : labels ? (
              <>{wide && label(wide, "hidden sm:block")}{narrow && label(narrow, "sm:hidden")}{on && !wide && label(side, "hidden sm:block")}{on && !narrow && label(side, "sm:hidden")}</>
            ) : on && label(side)}
          </span>
        </button>
      </div>
    )
  })
})

/**
 * Industries going round over a year: further right is stronger, further up is stronger than a month before. The server
 * draws today at any size, since places are shares of the plot. React says which week to show and a frame loop takes the
 * dots there. One tab stop: left and right walk by RS, up and down by its change.
 */
export function RotationMap({ year, moves, since, held, selected, onSelect }: {
  year: Rotation
  moves: Move[] // drawn as trails from the frame `since`, as long as no industry is chosen
  since: number
  held: Set<string>
  selected: string | null
  onSelect: (name: string | null) => void
}) {
  const last = year.dates.length - 1
  const tracks = useMemo(() => year.rows.map((row): Track => {
    const frames = framesOf(row, year.dates.length)
    return { row, frames, points: frames.map((f) => f && { x: xOf(f.rs), y: yOf(f.change) }), d: sizeOf(row.stocks), small: sizeOf(row.stocks, true) }
  }), [year])

  const [week, setWeek] = useState(last)
  const [rest, setRest] = useState(last) // the week the dots last stood still at
  const [playing, setPlaying] = useState(false)
  const [moving, setMoving] = useState(false)
  const [touched, setTouched] = useState(false)
  const [hover, setHover] = useState<string | null>(null)
  const plot = useRef<HTMLDivElement>(null)
  const goal = useRef(last) // the moment to show, in weeks; between two of them while playing
  const drawn = useRef<Point[] | null>(null)
  const own = tracks.find((t) => t.row.name === selected) ?? null
  const past = week < last, still = moving ? rest : week // what React draws of the dots; the frame loop has them while they move

  useEffect(() => {
    if (!moving) return
    const dots = [...plot.current!.querySelectorAll<HTMLElement>("[data-place]")], discs = [...plot.current!.querySelectorAll<HTMLElement>("[data-disc]")], tail = [...plot.current!.querySelectorAll("[data-trail] path")]
    const from = (drawn.current ??= tracks.map((t) => ({ ...t.points[last]! })))
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches
    const filled: string[] = []
    let then = performance.now(), waited = 0
    let frame = requestAnimationFrame(function step(now) {
      const passed = Math.min(64, now - then)
      then = now
      // Without motion a year is a slide show: whole weeks, half as fast.
      if (playing && calm) { if ((waited += passed) >= 2 * PACE) { waited = 0; goal.current = Math.min(last, goal.current + 1) } }
      else if (playing) goal.current = Math.min(last, goal.current + passed / PACE)
      const near = calm ? 1 : 1 - Math.exp(-passed / EASE), to = tracks.map((t) => between(t.points, goal.current))
      const settled = !playing && to.every((p, i) => !p || Math.max(Math.abs(p.x - from[i]!.x), Math.abs(p.y - from[i]!.y)) < 0.05)
      to.forEach((p, i) => {
        const at = from[i]!, dot = dots[i]!, fill = STAGE_COLOR[stageAt(at)]
        dot.style.visibility = p ? "" : "hidden"
        if (!p) return
        at.x += (p.x - at.x) * (settled ? 1 : near)
        at.y += (p.y - at.y) * (settled ? 1 : near)
        dot.style.transform = place(at)
        if (filled[i] !== fill) discs[i]!.style.background = filled[i] = fill
      })
      if (own) trail(own.points, goal.current, TRAIL, from[tracks.indexOf(own)]).forEach((way, i) => tail[i]?.setAttribute("d", pathOf(way)))
      if (settled) { setRest(goal.current); return setMoving(false) }
      if (playing) {
        setWeek(Math.floor(goal.current))
        if (goal.current >= last) setPlaying(false)
      }
      frame = requestAnimationFrame(step)
    })
    return () => cancelAnimationFrame(frame)
  }, [moving, playing, tracks, own, last])

  const seek = (to: number) => { goal.current = to; setWeek(to); setPlaying(false); setMoving(true); setTouched(true) }
  const play = () => {
    if (playing) return seek(week)
    if (goal.current >= last) { goal.current = 0; setWeek(0) }
    setPlaying(true)
    setMoving(true)
    setTouched(true)
  }

  const trails = useMemo(() => {
    if (own) return [{ name: own.row.name, live: true, color: "var(--foreground)", ways: trail(own.points, still, TRAIL) }]
    if (past || moving) return []
    return moves.flatMap(({ name, to }) => {
      const points = tracks.find((t) => t.row.name === name)?.points // straight from there to here: thirty winding ways would hide the dots
      return points ? [{ name, live: false, color: STAGE_COLOR[to], ways: trail([points[since]!, points[last]!], 1, 1) }] : []
    })
  }, [own, past, moving, still, moves, since, tracks, last])

  const labels = useMemo(() => {
    if (moving) return null
    const told = new Set(trails.map((t) => t.name)), ways = trails.flatMap((t) => t.ways)
    const dots = (size: "d" | "small") => tracks.flatMap(({ row, frames, points, [size]: d }) => {
      const f = frames[week], p = points[week]
      if (!f || !p) return []
      const weight = (told.has(row.name) ? 1e3 : 0) + Math.abs(f.rs - 50) + Math.abs(f.change) + 3 * Math.sqrt(row.stocks) + (f.stage === "주도" ? 15 : 0)
      return [{ ...p, d, weight, name: row.name, text: `${shortName(row.name)}${row === own?.row && past ? " 99" : ""}` }]
    })
    return { wide: placeLabels(dots("d"), { ...WIDE, ways }), narrow: placeLabels(dots("small"), { ...NARROW, ways }) }
  }, [moving, week, past, tracks, trails, own])

  const now = tracks.flatMap((t) => (t.frames[week] ? [{ name: t.row.name, ...t.frames[week] }] : []))
  const focus = own ?? tracks[0]!, first = now.reduce<(typeof now)[number] | null>((best, f) => (best && best.rs >= f.rs ? best : f), null)
  const walk = (event: React.KeyboardEvent) => {
    if (event.key === "Escape") return onSelect(null)
    const step = ({ ArrowRight: ["rs", 1], ArrowLeft: ["rs", -1], ArrowUp: ["change", 1], ArrowDown: ["change", -1] } as Record<string, ["rs" | "change", number]>)[event.key]
    if (!step) return
    event.preventDefault()
    const order = [...now].sort((a, b) => a[step[0]] - b[step[0]]), next = order[order.findIndex((f) => f.name === focus.row.name) + step[1]]
    if (!next) return
    onSelect(next.name)
    plot.current?.querySelectorAll<HTMLElement>("[data-dot]")[tracks.findIndex((t) => t.row.name === next.name)]?.focus()
  }
  const corner = (stage: Stage, end: boolean) => (
    <p className={cn("flex items-baseline gap-1.5 text-xs text-muted-foreground", end && "flex-row-reverse text-end")}>
      <span className="text-sm font-semibold text-foreground">{STAGE_NAME[stage]}</span><span className="tabular-nums">{now.filter((f) => f.stage === stage).length}개</span><span className="max-sm:sr-only">{STAGE_TEXT[stage]}</span>
    </p>
  )

  return (
    <figure className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-col gap-2 rounded-xl border bg-card p-3 sm:p-4">
        <div className="flex justify-between gap-2">{corner("개선", false)}{corner("주도", true)}</div>
        <div ref={plot} role="group" onKeyDown={walk}
          aria-label={`${date(year.dates[week])} 업종 ${now.length}개의 지도. 오른쪽일수록 강한 업종, 위쪽일수록 한 달 사이 강해진 업종입니다. 화살표 키로 업종을 옮겨 다닙니다.`}
          className="relative h-[340px] [container-type:size] sm:h-[420px]">
          <div aria-hidden className="absolute inset-0 grid grid-cols-2 grid-rows-2 gap-0.5 overflow-hidden rounded-lg">
            <span className="bg-muted/50" /><span className="bg-accent/70" /><span className="bg-muted/50" /><span className="bg-muted/50" />
          </div>
          {past && <p aria-hidden className="absolute inset-0 grid place-items-center text-4xl font-bold tracking-tight text-foreground/10 tabular-nums sm:text-6xl">{date(year.dates[week])}</p>}
          <svg aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible">
            {trails.map(({ name, ...t }) => <Trail key={name} {...t} />)}
          </svg>
          <Dots tracks={tracks} week={still} last={last} moving={moving} fade={touched} labels={labels} own={own?.row.name ?? null} tab={focus.row.name} held={held} hover={hover} onHover={setHover} onSelect={onSelect} />
        </div>
        <div className="flex justify-between gap-2">{corner("부진", false)}{corner("둔화", true)}</div>
      </div>

      <div className="grid grid-cols-[auto_minmax(0,1fr)] items-center gap-x-3 gap-y-2 sm:grid-cols-[auto_13rem_minmax(0,1fr)]">
        <Button variant="outline" size="icon-lg" onClick={play} aria-label={playing ? "멈추기" : past ? "이어서 움직이기" : "지난 1년의 움직임 보기"}>
          {playing ? <IconPlayerPauseFilled /> : <IconPlayerPlayFilled />}
        </Button>
        <div aria-live={playing ? "off" : "polite"} className="flex min-w-0 flex-col gap-0.5">
          <p className="flex items-baseline gap-2 text-sm font-semibold tabular-nums">
            {date(year.dates[week])}
            {past ? <button type="button" onClick={() => seek(last)} className="tap-area text-xs font-medium text-primary underline-offset-4 hover:underline">현재로</button> : <span className="text-xs font-normal text-muted-foreground">현재</span>}
          </p>
          {first && <p className="truncate text-xs text-muted-foreground">가장 강한 업종 {first.name}</p>}
        </div>
        <div className="col-span-2 sm:col-span-1"><WeekSlider dates={year.dates} index={year.index} week={week} playing={playing} onSeek={seek} /></div>
      </div>
      <figcaption className="flex flex-wrap gap-x-4 gap-y-1 text-xs/relaxed text-pretty text-muted-foreground">
        <span>
          오른쪽일수록 강한 업종, 위쪽일수록 한 달 사이 강해진 업종입니다. 원이 클수록 종목이 많{own ? `고, 꼬리는 ${TRAIL}주 동안 움직인 길입니다` : trails.length > 0 ? `고, 꼬리는 ${dayText(year.dates[since]!)}부터 움직인 길입니다` : "습니다"}. 날짜를 고르는 그래프는 {MARKET_NAME[year.market]} 종목의 평균 주가입니다.
        </span>
        {held.size > 0 && <span className="inline-flex items-center gap-1.5 ended:hidden"><span aria-hidden className="grid size-3 place-items-center rounded-full bg-primary"><span className="size-1 rounded-full bg-card" /></span>전략이 보유한 종목이 있는 업종</span>}
      </figcaption>
    </figure>
  )
}
