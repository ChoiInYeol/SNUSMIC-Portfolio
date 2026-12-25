"use client"

import { cn } from "@workspace/ui/lib/utils"
import { memo, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react"

import { createMotion, type Motion, type Scene } from "@/components/reports/wall-motion"
import { Signed } from "@/components/signed"
import { date, times } from "@/lib/format"
import { nearest, placesOf, resultOf, RESULTS, step, UNPRICED, valueOf, type Basis, type Caption, type Group, type WallReport } from "@/lib/wall"

const HOLD = 240 // ms a finger rests before it reads squares instead of scrolling the page
const MARGIN = 8 // px between a square and its readout
const HEADER = 56 // px of the site's header that stays on top of the page

const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches
let swept = false // the light passes once per visit, not every time the page is opened
const resultName = (r: WallReport, basis: Basis) => {
  const look = resultOf(r, basis)
  return `${look === UNPRICED ? "" : basis === "peak" ? "최고 수익률 " : "현재 수익률 "}${RESULTS[look]!.label}`
}

/**
 * One group's squares as a piece of HTML. As React elements a thousand of them would be walked at every load, filter and
 * new order; here the browser parses them once, and names and dimming are written onto them.
 */
const Squares = memo(function Squares({ items, looks, lit, names, entry }: {
  items: number[]; looks: string; lit: Uint8Array | null; names: string[] | null; entry: boolean
}) {
  const own = useRef<HTMLDivElement>(null)
  const html = useMemo(() => ({
    __html: items.map((at, k) => `<i role="gridcell"${entry && k === 0 ? ' tabindex="0"' : ""} class="${RESULTS[Number(looks[at])]!.fill}"></i>`).join(""),
  }), [items, looks, entry])
  useLayoutEffect(() => {
    if (names) for (let k = 0, el = own.current!.firstElementChild; el; k++, el = el.nextElementSibling) el.setAttribute("aria-label", names[items[k]!]!)
  }, [html, items, names])
  useLayoutEffect(() => {
    for (let k = 0, el = own.current!.firstElementChild; el; k++, el = el.nextElementSibling) el.classList.toggle("verdict-dim", !!lit && !lit[items[k]!])
  }, [html, items, lit])
  return (
    <div
      ref={own} data-squares dangerouslySetInnerHTML={html}
      className="verdict-alive grid auto-rows-(--square) grid-cols-[repeat(auto-fill,var(--square))] gap-(--gap) group-data-moving/wall:opacity-0"
    />
  )
})

/**
 * The squares. One tab stop: arrows go to the next square, or up and down to the one seen there. A mouse reads what it
 * points at; a finger taps the nearest square, or rests a moment and then slides from one to the next.
 */
export function WallGrid({ groups, captions, counted, looks, lit, rows, basis, clubOf, selected, onSelect }: {
  groups: Group[]
  captions: Caption[]
  /** What the first number of a caption counts. */
  counted: string
  /** A digit per square: its place in RESULTS. */
  looks: string
  /** 1 for each square the filters keep; null when nothing is filtered. */
  lit: Uint8Array | null
  /** The reports behind the squares; null until the list has arrived. */
  rows: WallReport[] | null
  basis: Basis
  clubOf: (key: string) => string
  selected: number | null
  onSelect: (at: number | null) => void
}) {
  const grid = useRef<HTMLDivElement>(null), canvas = useRef<HTMLCanvasElement>(null)
  const stop = useRef<number | null>(null) // the square the Tab key reaches
  const lens = useRef<HTMLSpanElement>(null), marker = useRef<HTMLSpanElement>(null), readout = useRef<HTMLDivElement>(null)
  const scene = useRef<Scene | null>(null), motion = useRef<Motion | null>(null)
  const [at, setAt] = useState<{ square: number; touch: boolean } | null>(null)

  const names = useMemo(() => rows && rows.map((r) => `${r.name}, ${clubOf(r.club)} ${date(r.date)}, ${resultName(r, basis)}`), [rows, basis, clubOf])
  const may = lit ? (square: number) => lit[square] === 1 : undefined

  const boxes = () => [...grid.current!.querySelectorAll("[data-squares]")]
  function measure(): Scene {
    const frame = grid.current!.getBoundingClientRect(), style = getComputedStyle(grid.current!), stands = boxes()
    const size = parseFloat(style.getPropertyValue("--square")), gap = parseFloat(style.getPropertyValue("--gap"))
    const places = placesOf(groups, groups.map((_, n) => {
      const box = stands[n]!.getBoundingClientRect()
      return { left: box.left - frame.left, top: box.top - frame.top, width: box.width }
    }), size, gap, looks.length)
    return { ...places, looks, lit, size }
  }
  const squareOf = (target: EventTarget) => {
    const el = target as Element, n = boxes().indexOf(el.parentElement!)
    return n < 0 ? null : groups[n]!.items[[...el.parentElement!.children].indexOf(el)] ?? null
  }
  const elementOf = (square: number) => {
    const n = groups.findIndex((g) => g.items.includes(square))
    return boxes()[n]!.children[groups[n]!.items.indexOf(square)] as HTMLElement
  }
  /** Gives the grid's one tab stop to a square. */
  function hold(square: number) {
    grid.current!.querySelector("[role=gridcell][tabindex='0']")?.removeAttribute("tabindex")
    const el = elementOf(stop.current = square)
    el.tabIndex = 0
    return el
  }
  function focus(square: number) {
    const el = hold(square)
    el.focus({ preventScroll: true })
    el.scrollIntoView({ block: "nearest" })
  }

  // A new order, basis or filter: the squares travel from where they were, if the reader can see them.
  useLayoutEffect(() => {
    const before = scene.current, next = measure()
    scene.current = next
    motion.current ??= createMotion(canvas.current!)
    const open = (square: number) => !lit || lit[square] === 1
    const held = stop.current != null && open(stop.current) ? stop.current : groups.flatMap((g) => g.items).find(open)
    if (held !== undefined) hold(held)
    if (!before || still() || (before.looks === looks && before.lit === lit && before.x.every((x, i) => x === next.x[i] && before.y[i] === next.y[i]))) return
    const seen = grid.current!.getBoundingClientRect()
    if (seen.bottom > 0 && seen.top < innerHeight) motion.current.fly(before, next)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the functions above only read these
  }, [groups, looks, lit])

  useEffect(() => {
    let width = 0
    const observer = new ResizeObserver(([entry]) => {
      if (entry!.contentRect.width === width) return
      width = entry!.contentRect.width
      motion.current?.end()
      scene.current = null // measured again when it is needed
    })
    observer.observe(grid.current!)
    return () => { observer.disconnect(); motion.current?.end() }
  }, [])

  useEffect(() => {
    if (!rows || swept || still()) return
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry!.isIntersecting) return
      observer.disconnect()
      swept = true
      motion.current?.sweep(scene.current ??= measure())
    }, { rootMargin: "-25% 0px" })
    observer.observe(grid.current!)
    return () => observer.disconnect()
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, when the reports are here
  }, [rows])

  // The chosen square stays clear of its card; closing the card hands the keyboard back to the square.
  const opened = useRef<number | null>(null)
  useEffect(() => {
    if (selected != null) elementOf(selected).scrollIntoView({ block: "nearest", behavior: still() ? "auto" : "smooth" })
    else if (opened.current != null && document.activeElement === document.body) focus(opened.current)
    opened.current = selected
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when the selection changes
  }, [selected])

  // The lens, the selection's frame and the readout stand over the squares, so pointing never touches a thousand elements.
  useLayoutEffect(() => {
    const now = scene.current ??= measure()
    const put = (el: HTMLElement | null, square: number | null, out: number) => {
      if (!el || square == null) return
      el.style.transform = `translate(${now.x[square]! - out}px,${now.y[square]! - out}px)`
      el.style.width = el.style.height = `${now.size + 2 * out}px`
    }
    put(lens.current, at?.square ?? null, 3)
    put(marker.current, selected, 3)
    const el = readout.current
    if (!el || !at) return
    const x = now.x[at.square]! + now.size / 2 - el.offsetWidth / 2, y = now.y[at.square]!
    const above = y - el.offsetHeight - (at.touch ? 5 : 1) * MARGIN, room = grid.current!.getBoundingClientRect().top + above > HEADER
    el.style.transform = `translate(${Math.min(Math.max(x, 0), grid.current!.clientWidth - el.offsetWidth)}px,${room ? above : y + now.size + (at.touch ? 5 : 1) * MARGIN}px)`
    // eslint-disable-next-line react-hooks/exhaustive-deps -- measure() follows groups
  }, [at, selected, groups, rows])

  const find = (clientX: number, clientY: number, reach: number) => {
    const now = scene.current ??= measure(), frame = grid.current!.getBoundingClientRect()
    return nearest(now, now.size, clientX - frame.left, clientY - frame.top, reach, may)
  }

  // Touch listeners of our own: once a finger reads squares, the page under it must not scroll.
  const touch = useRef({ find, onSelect })
  useEffect(() => { touch.current = { find, onSelect } })
  useEffect(() => {
    const el = grid.current!
    let timer = 0, reading = false, x = 0, y = 0, found: number | null = null
    const read = (t: Touch) => {
      const next = touch.current.find(t.clientX, t.clientY, 60)
      if (next == null || next === found) return
      found = next
      setAt({ square: next, touch: true })
    }
    const down = (e: TouchEvent) => {
      clearTimeout(timer)
      const t = e.touches[0]!
      x = t.clientX; y = t.clientY; found = null
      if (e.touches.length === 1 && !(e.target as Element).closest("button")) timer = window.setTimeout(() => { reading = true; navigator.vibrate?.(8); read(t) }, HOLD)
    }
    const move = (e: TouchEvent) => {
      const t = e.touches[0]!
      if (reading) { e.preventDefault(); read(t) } else if (Math.hypot(t.clientX - x, t.clientY - y) > 8) clearTimeout(timer)
    }
    const up = (e: TouchEvent) => {
      clearTimeout(timer)
      if (!reading) return
      e.preventDefault()
      reading = false
      setAt(null)
      if (e.type === "touchend" && found != null) touch.current.onSelect(found)
    }
    const menu = (e: Event) => { if (reading) e.preventDefault() }
    el.addEventListener("touchstart", down, { passive: true })
    el.addEventListener("touchmove", move, { passive: false })
    el.addEventListener("touchend", up)
    el.addEventListener("touchcancel", up)
    el.addEventListener("contextmenu", menu)
    return () => {
      clearTimeout(timer)
      el.removeEventListener("touchstart", down)
      el.removeEventListener("touchmove", move)
      el.removeEventListener("touchend", up)
      el.removeEventListener("touchcancel", up)
      el.removeEventListener("contextmenu", menu)
    }
  }, [])

  function onPointerMove(e: React.PointerEvent) {
    if (e.pointerType === "touch" || motion.current?.flying()) return
    const now = scene.current ??= measure(), square = find(e.clientX, e.clientY, now.size)
    if (square !== (at?.square ?? null)) setAt(square == null ? null : { square, touch: false })
    if (still()) return
    const frame = grid.current!.getBoundingClientRect()
    motion.current?.lamp(now, { x: e.clientX - frame.left, y: e.clientY - frame.top })
  }

  function onClick(e: React.MouseEvent) {
    if ((e.target as Element).closest("button")) return
    // A screen reader's click has no position: it names the square itself.
    const square = e.detail === 0 ? squareOf(e.target) : find(e.clientX, e.clientY, matchMedia("(pointer: coarse)").matches ? 22 : 14)
    if (square == null) return
    focus(square) // the keys go on from here
    onSelect(square)
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Escape") return onSelect(null)
    if (e.altKey || e.ctrlKey || e.metaKey) return
    const head = (e.target as Element).closest<HTMLElement>("[role=rowheader]"), from = squareOf(e.target)
    let to: number | null = null
    if (head) {
      // From a group's best report, back into its squares or to the next group's best.
      const n = Number(head.dataset.group), way = { ArrowDown: 1, ArrowUp: -1 }[e.key]
      const button = way && grid.current!.querySelector<HTMLElement>(`[data-group="${n + way}"] button`)
      if (button) { e.preventDefault(); return button.focus() }
      if (e.key !== "ArrowRight") return
      to = groups[n]!.items.find((square) => !may || may(square)) ?? null
    } else if (from != null) {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); return onSelect(from) }
      const n = groups.findIndex((g) => g.items.includes(from))
      if (e.key === "ArrowLeft" && groups[n]!.items.find((square) => !may || may(square)) === from) {
        const button = grid.current!.querySelector<HTMLElement>(`[data-group="${n}"] button`)
        if (button) { e.preventDefault(); return button.focus() }
      }
      to = step(e.key, from, groups, scene.current ??= measure(), may)
    }
    if (to == null) { if (/^(Arrow|Home|End|Page)/.test(e.key)) e.preventDefault(); return }
    e.preventDefault()
    focus(to)
  }

  const shown = at && rows ? rows[at.square]! : null
  return (
    <div
      ref={grid} role="grid" aria-busy={!rows} data-open={selected == null ? undefined : ""}
      aria-label={`매수 리포트 ${looks.length.toLocaleString("ko-KR")}건과 그 수익률. 화살표 키로 옮기고 Enter 키로 엽니다.`}
      className="verdict-grid group/wall relative flex touch-pan-y flex-col gap-3.5 select-none [-webkit-touch-callout:none] md:gap-3"
      onPointerMove={onPointerMove} onPointerLeave={() => { setAt(null); motion.current?.lamp(scene.current!, null) }}
      onPointerEnter={() => { if (!motion.current?.flying()) scene.current = measure() }}
      onClick={onClick} onKeyDown={onKeyDown}
      onFocus={(e) => { const square = squareOf(e.target); if (square != null && e.target.matches(":focus-visible")) setAt({ square, touch: false }) }}
      onBlur={() => setAt(null)}
    >
      {groups.map((g, n) => (
        <div key={g.key} role="row" className="flex flex-col gap-1.5 md:grid md:grid-cols-[10.5rem_minmax(0,1fr)] md:gap-4">
          <Heading name={g.name} at={n} counted={counted} caption={captions[n]!} onSelect={onSelect} />
          <Squares items={g.items} looks={looks} lit={lit} names={names} entry={n === 0} />
        </div>
      ))}
      <canvas ref={canvas} aria-hidden width={0} height={0} className="pointer-events-none absolute top-0 left-0 z-1" />
      <span ref={marker} aria-hidden hidden={selected == null} className="pointer-events-none absolute top-0 left-0 z-2 rounded-[6px] ring-2 ring-foreground group-data-moving/wall:opacity-0" />
      <span ref={lens} aria-hidden hidden={!at} className={cn("pointer-events-none absolute top-0 left-0 z-3 rounded-[6px] ring-2 ring-foreground/90", at && RESULTS[Number(looks[at.square])]!.fill)} />
      <div ref={readout} aria-hidden hidden={!shown} className="pointer-events-none absolute top-0 left-0 z-4 w-max max-w-72 rounded-lg bg-popover px-3 py-2 text-xs shadow-lg ring-1 ring-foreground/15">
        {shown && <Readout report={shown} basis={basis} club={clubOf(shown.club)} />}
      </div>
    </div>
  )
}

/** A group's name, its count and its best report, which opens like a square. */
const Heading = memo(function Heading({ name, at, counted, caption: { part, whole, best }, onSelect }: {
  name: string; at: number; counted: string; caption: Caption; onSelect: (square: number) => void
}) {
  return (
    <div role="rowheader" data-group={at} className="flex min-w-0 items-baseline gap-x-2 text-xs md:min-h-8 md:flex-wrap md:content-start md:leading-4">
      <span className="min-w-0 truncate font-semibold md:flex-1">{name}</span>
      <span className="shrink-0 text-[0.6875rem] text-muted-foreground tabular-nums">
        <span className="sr-only">{counted} </span><span className={cn(part > 0 && "font-medium text-foreground")}>{part}</span><span aria-hidden> / </span><span className="sr-only">건, 전체 </span>{whole}<span className="sr-only">건</span>
      </span>
      {best && best.value > 0 && (
        <button type="button" tabIndex={-1} onClick={() => onSelect(best.at)} className="tap-area ms-auto min-w-0 truncate rounded-xs text-start text-[0.6875rem] text-muted-foreground outline-none hover:text-foreground focus-visible:text-foreground focus-visible:ring-2 focus-visible:ring-ring md:ms-0 md:w-full">
          최고 {best.name} <span className="tabular-nums">{times(best.value)}</span>
        </button>
      )}
    </div>
  )
})

/** Twice the price or more is told as a multiple, as the wall counts. */
const Gain = ({ of, value }: { of: Basis; value: number | null }) => <>{of === "now" ? "현재" : "2년 안 최고"} <b className="font-semibold text-foreground">{value != null && value >= 100 ? times(value) : <Signed value={value} />}</b></>

function Readout({ report, basis, club }: { report: WallReport; basis: Basis; club: string }) {
  const value = valueOf(report, basis), other = basis === "now" ? "peak" : "now"
  return (
    <>
      <p className="flex items-baseline justify-between gap-4">
        <span className="truncate font-semibold">{report.name}</span>
        <span className="shrink-0 text-muted-foreground tabular-nums">{value == null ? "시세 없음" : <Gain of={basis} value={value} />}</span>
      </p>
      <p className="mt-0.5 flex justify-between gap-4 text-[0.6875rem] text-muted-foreground tabular-nums">
        <span>{club} {date(report.date)}</span>
        {value != null && <span className="shrink-0"><Gain of={other} value={valueOf(report, other)} /></span>}
      </p>
    </>
  )
}
