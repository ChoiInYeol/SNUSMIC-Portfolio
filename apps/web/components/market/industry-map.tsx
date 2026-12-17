"use client"

import { cn } from "@workspace/ui/lib/utils"
import { useMemo, useRef, useState } from "react"

import { STAGE_FILL, STAGE_TEXT } from "@/components/market/stage"
import { num } from "@/lib/format"
import { changeLimit, placeLabels, spots, xOf, type Label, type Spot } from "@/lib/industry-map"
import { STAGES, type Industry, type Stage } from "@/lib/schemas"

const signed = (v: number) => `${v > 0 ? "+" : v < 0 ? "-" : ""}${num(Math.abs(v))}`
const CORNER: Record<Stage, string> = {
  주도: "top-2.5 right-3 text-right", 둔화: "bottom-2.5 right-3 text-right", 개선: "top-2.5 left-3", 부진: "bottom-2.5 left-3",
}
const SMALL = 0.72 // bubble scale below sm

function LabelText({ label, spot, scale, strong, className }: { label: Label; spot: Spot; scale: number; strong: boolean; className: string }) {
  const r = (spot.d * scale) / 2 + spot.pad + 4
  const shift = {
    right: `translate(${r}px, -50%)`, left: `translate(calc(-100% - ${r}px), -50%)`,
    top: `translate(-50%, calc(-100% - ${r}px))`, bottom: `translate(-50%, ${r}px)`,
  }[label.side]
  return (
    <span aria-hidden className={cn("pointer-events-none absolute z-10 text-[0.7rem] leading-none whitespace-nowrap", strong ? "font-semibold text-foreground" : "text-muted-foreground", className)}
      style={{ left: `${spot.x}%`, top: `${spot.y}%`, transform: shift }}>
      {label.text}
    </span>
  )
}

/**
 * The market as a map: right is strong now, up is stronger than a month ago, the bubble is the number of shares.
 * Positions are percentages and labels are placed for two plot sizes, so it renders on the server and text never
 * scales. One tab stop: arrow keys move from the strongest industry to the weakest.
 */
export function IndustryMap({ industries, held, selected, onSelect }: {
  industries: Industry[] // strongest first
  held: Set<string>
  selected: string
  onSelect: (name: string) => void
}) {
  const buttons = useRef<(HTMLButtonElement | null)[]>([])
  const [hover, setHover] = useState<string | null>(null)
  const limit = changeLimit(industries)
  const { all, wide, narrow } = useMemo(() => {
    const placed = spots(industries, limit, held)
    const first = new Set([...held, selected])
    return { all: placed, wide: placeLabels(placed, first, 700, 470), narrow: placeLabels(placed, first, 330, 400, SMALL) }
  }, [industries, held, selected, limit])
  const at = new Map(all.map((s) => [s.item.name, s]))
  const tip = hover ? at.get(hover) : undefined
  const move = (to: number) => {
    const i = Math.max(0, Math.min(industries.length - 1, to))
    onSelect(industries[i]!.name)
    buttons.current[i]?.focus()
  }

  return (
    <figure className="flex min-w-0 flex-col gap-2">
      <div className="relative h-[25rem] overflow-hidden rounded-xl border bg-card sm:h-[29.5rem]" role="group"
        aria-label={`업종 ${industries.length}개의 지도. 오른쪽일수록 지금 강하고 위쪽일수록 한 달 전보다 강해진 업종입니다. 화살표로 강한 순서대로 이동합니다`}>
        <div aria-hidden className="absolute top-0 right-0 h-1/2 bg-accent/50" style={{ left: `${xOf(50)}%` }} />
        <div aria-hidden className="absolute inset-x-0 top-1/2 h-px bg-border" />
        <div aria-hidden className="absolute inset-y-0 w-px bg-border" style={{ left: `${xOf(50)}%` }} />
        {STAGES.map((s) => (
          <p key={s} aria-hidden className={cn("absolute flex flex-col gap-0.5 text-[0.7rem] leading-tight text-muted-foreground", CORNER[s])}>
            <span className="text-sm leading-tight font-semibold text-foreground">{s}</span>
            {STAGE_TEXT[s]}
          </p>
        ))}
        {all.map((s, i) => {
          const on = s.item.name === selected
          return (
            <button
              key={`${s.item.market}-${s.item.name}`}
              ref={(el) => { buttons.current[i] = el }}
              type="button"
              tabIndex={on ? 0 : -1}
              aria-pressed={on}
              aria-label={`${s.item.name}, ${s.item.stage}, RS ${num(s.item.rs)}, 한 달 새 ${signed(s.change)}, ${s.item.stocks}종목${held.has(s.item.name) ? ", 모델 포트폴리오 보유" : ""}`}
              onClick={() => onSelect(s.item.name)}
              onPointerEnter={(e) => { if (e.pointerType === "mouse") setHover(s.item.name) }}
              onPointerLeave={() => setHover(null)}
              onKeyDown={(e) => {
                const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]
                if (!step) return
                e.preventDefault()
                move(i + step)
              }}
              // The button is the hit target (at least 24px); the mark inside it is the data. Small bubbles stay on top.
              className="group absolute grid size-[max(1.5rem,calc(var(--d)*0.72))] -translate-1/2 place-items-center rounded-full outline-none sm:size-[max(1.5rem,var(--d))]"
              style={{ left: `${s.x}%`, top: `${s.y}%`, zIndex: on ? 9 : 8 - Math.min(7, Math.floor(s.d / 6)), "--d": `${s.d}px` } as React.CSSProperties}
            >
              <span className={cn(
                "block size-[calc(var(--d)*0.72)] rounded-full ring-1 ring-card transition-transform duration-150 group-hover:scale-110 group-focus-visible:ring-4 group-focus-visible:ring-ring motion-reduce:transition-none sm:size-(--d)",
                STAGE_FILL[s.item.stage],
                held.has(s.item.name) && "outline-[1.5px] outline-offset-2 outline-foreground/70",
                on && "ring-3 ring-foreground",
              )} />
            </button>
          )
        })}
        {wide.map((l) => <LabelText key={l.name} label={l} spot={at.get(l.name)!} scale={1} strong={l.name === selected || held.has(l.name)} className="hidden sm:block" />)}
        {narrow.map((l) => <LabelText key={l.name} label={l} spot={at.get(l.name)!} scale={SMALL} strong={l.name === selected || held.has(l.name)} className="sm:hidden" />)}
        {tip && (
          <div aria-hidden className={cn("pointer-events-none absolute z-20 flex flex-col gap-0.5 rounded-lg border bg-popover px-2.5 py-1.5 text-xs whitespace-nowrap shadow-md", tip.x > 60 && "-translate-x-full", tip.y > 75 && "-translate-y-full")}
            style={{ left: `calc(${tip.x}% + ${(tip.x > 60 ? -1 : 1) * (tip.d / 2 + 8)}px)`, top: `${tip.y}%` }}>
            <span className="font-semibold">{tip.item.name}</span>
            <span className="text-muted-foreground tabular-nums">RS {num(tip.item.rs)}, 한 달 새 {signed(tip.change)}, {tip.item.stocks}종목</span>
          </div>
        )}
      </div>
      <figcaption className="flex flex-wrap justify-between gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>가로는 업종 RS(종목들의 중앙값, 0~100), 세로는 한 달 전과의 차이(±{limit}), 크기는 종목 수.</span>
        {held.size > 0 && (
          <span className="inline-flex items-center gap-2 ps-0.5">
            <span aria-hidden className="size-2 rounded-full bg-primary outline-[1.5px] outline-offset-2 outline-foreground/70" />모델 포트폴리오가 담은 업종
          </span>
        )}
      </figcaption>
    </figure>
  )
}
