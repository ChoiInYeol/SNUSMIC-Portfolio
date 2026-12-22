"use client"

import { IconMinus, IconPlus, IconRestore } from "@tabler/icons-react"
import { useEffect, useMemo, useRef, useState } from "react"
import { Button } from "@workspace/ui/components/button"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { cn } from "@workspace/ui/lib/utils"

import { Signed } from "@/components/signed"
import { num, pct } from "@/lib/format"
import type { Growth } from "@/lib/schemas"

type Node = Growth["nodes"][number]
type Era = "seen" | "later" | "old"
type View = { x: number; y: number; zoom: number }
type Offset = { x: number; y: number }
type Props = Pick<Growth, "nodes" | "bridges" | "families" | "axes" | "average"> & { windows: { value: Era; label: string }[] }

const WIDE = 1000, HIGH = 860
const WHOLE: View = { x: 0, y: 0, zoom: 1 }
const FULL_COLOR = 10 // percentage points from the average at which a dot is fully coloured
const TAGGED = 6      // families named on the drawing
const LABEL: Partial<Record<Node["kind"], string>> = { start: "신호 묶음", best: "앞 기간 1위" }

/** Trials are differences already; a setting is measured against the average of all settings. */
const standing = (n: Node, era: Era, average: Growth["average"]) => ("at" in n ? n[era] - average[era] : n[era])
const PLAIN = "color-mix(in oklab, var(--muted-foreground) 38%, var(--card))"
const color = (v: number) => `color-mix(in oklab, var(${v > 0 ? "--up" : "--down"}) ${Math.round(100 * Math.min(1, Math.abs(v) / FULL_COLOR))}%, ${PLAIN})`

type Tag = { node: number; text: string; size: number; strong: boolean; dx: number; dy: number; anchor: "start" | "middle" | "end" }

/** Each name goes above, below or beside its dot, wherever it covers the least. */
function placeTags(nodes: Node[], names: Pick<Tag, "node" | "text" | "size" | "strong">[]): Tag[] {
  type Box = { left: number; right: number; top: number; bottom: number }
  const put: Box[] = []
  const over = (a: Box, b: Box) => Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) * Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top))
  return names.map((name) => {
    const n = nodes[name.node]!, wide = [...name.text].reduce((sum, c) => sum + (/[\d\s,A-Z%]/.test(c) ? 0.55 : 0.95), 0) * name.size, away = n.r + 7
    const spots = [
      { dx: 0, dy: away + name.size * 0.8, anchor: "middle" as const }, { dx: 0, dy: -away, anchor: "middle" as const },
      { dx: away, dy: name.size * 0.35, anchor: "start" as const }, { dx: -away, dy: name.size * 0.35, anchor: "end" as const },
      ...([1, -1] as const).flatMap((side) => {
        const dy = side > 0 ? away + name.size * 0.8 : -away
        return [{ dx: n.r, dy, anchor: "end" as const }, { dx: -n.r, dy, anchor: "start" as const }]
      }),
    ].map((spot) => {
      const left = n.x + spot.dx - (spot.anchor === "middle" ? wide / 2 : spot.anchor === "end" ? wide : 0), base = n.y + spot.dy
      const box = { left, right: left + wide, top: base - name.size * 0.85, bottom: base + name.size * 0.2 }
      const covered = nodes.reduce((sum, m) => sum + over(box, { left: m.x - m.r, right: m.x + m.r, top: m.y - m.r, bottom: m.y + m.r }), 0) + put.reduce((sum, b) => sum + 3 * over(box, b), 0)
      const outside = Math.max(0, -box.left) + Math.max(0, box.right - WIDE) + Math.max(0, -box.top) + Math.max(0, box.bottom - HIGH)
      return { ...spot, box, cost: covered + 1000 * outside }
    })
    const best = spots.reduce((a, b) => (b.cost < a.cost ? b : a))
    put.push(best.box)
    return { ...name, dx: best.dx, dy: best.dy, anchor: best.anchor }
  })
}

/** Every dot is tied to its own place and to its neighbours, so a pull runs through the tree and settles again. */
function useSprings(nodes: Node[], links: [number, number][]) {
  const [offsets, setOffsets] = useState<Offset[] | null>(null)
  const held = useRef<{ node: number; x: number; y: number } | null>(null)
  const frame = useRef(0)
  const state = useRef<{ at: Offset[]; speed: Offset[] } | null>(null)
  useEffect(() => () => cancelAnimationFrame(frame.current), [])

  function step() {
    const s = state.current!
    const push = nodes.map((_, k) => ({ x: -0.035 * s.at[k]!.x, y: -0.035 * s.at[k]!.y }))
    for (const [a, b] of links) {
      const dx = s.at[b]!.x - s.at[a]!.x, dy = s.at[b]!.y - s.at[a]!.y
      push[a]!.x += 0.09 * dx; push[a]!.y += 0.09 * dy
      push[b]!.x -= 0.09 * dx; push[b]!.y -= 0.09 * dy
    }
    let energy = 0
    s.at = s.at.map((p, k) => {
      if (held.current?.node === k) { s.speed[k] = { x: 0, y: 0 }; return { x: held.current.x, y: held.current.y } }
      const v = { x: 0.8 * (s.speed[k]!.x + push[k]!.x), y: 0.8 * (s.speed[k]!.y + push[k]!.y) }
      s.speed[k] = v
      energy = Math.max(energy, Math.abs(v.x) + Math.abs(v.y) + 0.05 * (Math.abs(p.x) + Math.abs(p.y)))
      return { x: p.x + v.x, y: p.y + v.y }
    })
    if (!held.current && energy < 0.05) { frame.current = 0; state.current = null; setOffsets(null); return }
    setOffsets(s.at)
    frame.current = requestAnimationFrame(step)
  }
  function pull(node: number, x: number, y: number) {
    held.current = { node, x, y }
    state.current ??= { at: nodes.map(() => ({ x: 0, y: 0 })), speed: nodes.map(() => ({ x: 0, y: 0 })) }
    if (!frame.current) frame.current = requestAnimationFrame(step)
  }
  function release() {
    held.current = null
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { cancelAnimationFrame(frame.current); frame.current = 0; state.current = null; setOffsets(null) }
  }
  return { offsets, pull, release }
}

export function FamilyGraph({ nodes, bridges, families, axes, average, windows }: Props) {
  const start = nodes.findIndex((n) => n.kind === "start")
  const [era, setEra] = useState<Era>("later")
  const [chosen, setChosen] = useState(start)
  const [over, setOver] = useState<number | null>(null)
  const [view, setView] = useState<View>(WHOLE)
  const svg = useRef<SVGSVGElement>(null)
  const grip = useRef<{ node: number | null; x: number; y: number; view: View; moved: boolean } | null>(null)
  const links = useMemo<[number, number][]>(() => [...nodes.flatMap((n, k): [number, number][] => (n.parent == null ? [] : [[k, n.parent]])), ...bridges.map(([a, b]): [number, number] => [a, b])], [nodes, bridges])
  const { offsets, pull, release } = useSprings(nodes, links)

  const children = useMemo(() => {
    const out: number[][] = nodes.map(() => [])
    nodes.forEach((n, k) => { if (n.parent != null) out[n.parent]!.push(k) })
    return out.map((own) => own.sort((a, b) => nodes[b]!.r - nodes[a]!.r))
  }, [nodes])

  const tags = useMemo(() => placeTags(nodes, [
    ...nodes.flatMap((n, k) => (LABEL[n.kind] ? [{ node: k, text: LABEL[n.kind]!, size: 20, strong: true }] : [])),
    ...families.slice(0, TAGGED).map((f) => ({ node: f.root, text: f.tags.slice(0, 2).join(", "), size: 17, strong: false })),
  ]), [nodes, families])

  const active = over ?? chosen
  // Up to the top of its family, and everything joined to it.
  const line = useMemo(() => {
    const out = new Set<number>()
    for (let k: number | null = active; k != null; k = nodes[k]!.parent) out.add(k)
    return out
  }, [active, nodes])
  const close = useMemo(() => new Set([...line, ...links.flatMap(([a, b]) => (a === active ? [b] : b === active ? [a] : []))]), [line, links, active])

  const at = (k: number) => ({ x: nodes[k]!.x + (offsets?.[k]?.x ?? 0), y: nodes[k]!.y + (offsets?.[k]?.y ?? 0) })
  const zoomBy = (by: number) => setView((v) => {
    const zoom = Math.min(5, Math.max(1, v.zoom * by))
    return clamp({ x: v.x + (WIDE / v.zoom - WIDE / zoom) / 2, y: v.y + (HIGH / v.zoom - HIGH / zoom) / 2, zoom })
  })

  function onPointerDown(e: React.PointerEvent<SVGSVGElement>) {
    const hit = (e.target as Element).getAttribute("data-node")
    if (hit == null && e.pointerType === "touch" && view.zoom === 1) return // let the page scroll
    grip.current = { node: hit == null ? null : Number(hit), x: e.clientX, y: e.clientY, view, moved: false }
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  function onPointerMove(e: React.PointerEvent<SVGSVGElement>) {
    const g = grip.current
    if (!g || (!g.moved && Math.hypot(e.clientX - g.x, e.clientY - g.y) < 4)) return
    g.moved = true
    const unit = WIDE / view.zoom / svg.current!.getBoundingClientRect().width
    const dx = (e.clientX - g.x) * unit, dy = (e.clientY - g.y) * unit
    if (g.node == null) setView(clamp({ ...g.view, x: g.view.x - dx, y: g.view.y - dy }))
    else pull(g.node, dx, dy)
  }
  function onPointerUp() {
    const g = grip.current
    if (g?.node != null) { if (g.moved) release(); else setChosen(g.node) }
    grip.current = null
  }
  function onKeyDown(e: React.KeyboardEvent) {
    if (!e.key.startsWith("Arrow")) return
    e.preventDefault()
    const parent = nodes[chosen]!.parent
    // The tops of the families stand beside each other.
    const beside = parent == null ? nodes.flatMap((n, k) => (n.parent == null ? [k] : [])) : children[parent]!
    const turn = (by: number) => beside[(beside.indexOf(chosen) + by + beside.length) % beside.length]
    const next = e.key === "ArrowUp" ? parent : e.key === "ArrowDown" ? children[chosen]![0] : turn(e.key === "ArrowRight" ? 1 : -1)
    if (next != null) { setOver(null); setChosen(next) }
  }

  return (
    <div className="grid overflow-hidden rounded-xl border bg-card lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="flex min-w-0 flex-col">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2">
          <SegmentedControl aria-label="색으로 볼 기간" value={era} onValueChange={(v) => v && setEra(v as Era)}>
            {windows.map((w) => <SegmentedControlItem key={w.value} value={w.value}>{w.label}</SegmentedControlItem>)}
          </SegmentedControl>
          <div className="flex gap-1">
            <Button variant="outline" size="icon" aria-label="확대" onClick={() => zoomBy(1.4)}><IconPlus /></Button>
            <Button variant="outline" size="icon" aria-label="축소" onClick={() => zoomBy(1 / 1.4)}><IconMinus /></Button>
            <Button variant="outline" size="icon" aria-label="처음 위치로" onClick={() => { setView(WHOLE); setChosen(start) }}><IconRestore /></Button>
          </div>
        </div>
        <svg
          ref={svg}
          viewBox={`${view.x} ${view.y} ${WIDE / view.zoom} ${HIGH / view.zoom}`}
          tabIndex={0}
          role="group"
          aria-label="전략 가계도. 위쪽 화살표는 더 나은 이웃, 아래쪽은 거기로 모이는 조합, 좌우는 옆 조합으로 이동합니다."
          className={cn("block w-full cursor-grab outline-none select-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset active:cursor-grabbing", view.zoom > 1 && "touch-none")}
          style={{ aspectRatio: `${WIDE} / ${HIGH}` }}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
          onKeyDown={onKeyDown}
        >
          {bridges.map(([a, b]) => {
            const from = at(a), to = at(b), lit = active === a || active === b
            return <line key={`${a}-${b}`} x1={from.x} y1={from.y} x2={to.x} y2={to.y} className={lit ? "stroke-foreground" : "stroke-muted-foreground/40"} strokeWidth={1.2} strokeDasharray="2 5" strokeLinecap="round" />
          })}
          {nodes.map((n, k) => {
            if (n.parent == null) return null
            const from = at(k), to = at(n.parent), lit = line.has(k)
            return <line key={k} x1={from.x} y1={from.y} x2={to.x} y2={to.y} className={cn("transition-[stroke]", lit ? "stroke-foreground" : "stroke-muted-foreground/35")} strokeWidth={lit ? 2.5 : 1 + n.r / 10} strokeLinecap="round" />
          })}
          {nodes.map((n, k) => {
            const p = at(k), full = color(standing(n, era, average)), marked = LABEL[n.kind] != null
            // Faded towards the card, not see-through: the lines behind stay hidden.
            const tone = over == null || close.has(k) ? full : `color-mix(in oklab, ${full} 25%, var(--card))`
            return (
              <circle
                key={k} data-node={k} cx={p.x} cy={p.y} r={n.r}
                fill={n.kind === "trial" ? "var(--card)" : tone}
                stroke={n.kind === "trial" ? tone : k === active || (marked && over == null) ? "var(--foreground)" : "var(--card)"}
                strokeWidth={k === active ? 3.5 : marked ? 2.5 : 2}
                className="transition-[fill,stroke]"
                onPointerEnter={(e) => { if (e.pointerType === "mouse" && !grip.current) setOver(k) }}
                onPointerLeave={() => setOver(null)}
              />
            )
          })}
          <g className="pointer-events-none fill-foreground stroke-card [paint-order:stroke]" strokeWidth={5} strokeLinejoin="round" opacity={over == null ? 1 : 0.35}>
            {tags.map((t) => {
              const p = at(t.node)
              return <text key={t.text} x={p.x + t.dx} y={p.y + t.dy} textAnchor={t.anchor} fontSize={t.size} className={t.strong ? "font-semibold max-sm:text-[34px]" : "max-sm:hidden"}>{t.text}</text>
            })}
          </g>
        </svg>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t px-3 py-2 text-xs text-muted-foreground">
          <span className="flex items-center gap-2">
            평균보다 낮음
            <span aria-hidden className="h-2 w-24 rounded-full" style={{ background: `linear-gradient(to right in oklab, var(--down), ${PLAIN}, var(--up))` }} />
            높음
          </span>
          <span>점 크기: 모이는 조합 수</span>
        </div>
      </div>
      <Facts node={nodes[active]!} parent={nodes[active]!.parent == null ? null : nodes[nodes[active]!.parent!]!} up={line.size - 1} family={families.find((f) => f.root === active)} axes={axes} average={average} windows={windows} />
    </div>
  )
}

function clamp(v: View): View {
  return { ...v, x: Math.min(WIDE - WIDE / v.zoom, Math.max(0, v.x)), y: Math.min(HIGH - HIGH / v.zoom, Math.max(0, v.y)) }
}

function Facts({ node, parent, up, family, axes, average, windows }: { node: Node; parent: Node | null; up: number; family?: Growth["families"][number] } & Pick<Props, "axes" | "average" | "windows">) {
  const own = "at" in node
  const changed = own && parent && "at" in parent ? axes.flatMap((a, i) => (node.at[i] === parent.at[i] ? [] : [{ name: a.name, from: a.values[node.at[i]!]!, to: a.values[parent.at[i]!]! }])) : []
  return (
    <div className="flex flex-col gap-4 border-t p-4 text-sm lg:max-h-[46rem] lg:overflow-y-auto lg:border-t-0 lg:border-l" aria-live="polite">
      <div>
        <h3 className="font-semibold break-keep">{!own ? node.name : LABEL[node.kind] ?? (family ? family.tags.slice(0, 2).join(", ") : "신호 조합")}</h3>
        <p className="mt-0.5 text-xs/relaxed break-keep text-muted-foreground">
          {!own ? "신호 묶음에 이 조건을 더했을 때의 차이입니다."
            : family ? `전체 조합의 ${pct(family.share, 0, false)}가 모이는 계열의 정점입니다. 특징은 ${family.tags.join(", ")}입니다.`
            : `조합 ${num(node.size)}개가 이곳으로 모입니다.`}
          {own && node.kind !== "start" && ` 신호 묶음과 조건 ${node.steps}개가 다르고, 초과수익의 상관은 ${node.alike.toFixed(2)}입니다.`}
        </p>
      </div>
      <dl className="grid grid-cols-[1fr_auto_auto] gap-x-4 gap-y-1.5">
        <dt className="text-xs text-muted-foreground">연 초과수익</dt><dd className="text-right text-xs text-muted-foreground">값</dd><dd className="text-right text-xs text-muted-foreground">{own ? "평균 대비" : ""}</dd>
        {windows.map((w) => (
          <div key={w.value} className="contents">
            <dt>{w.label}</dt>
            <dd className="text-right font-semibold"><Signed value={node[w.value]} />p</dd>
            <dd className="text-right">{own && <><Signed value={node[w.value] - average[w.value]} />p</>}</dd>
          </div>
        ))}
      </dl>
      {own ? (
        <>
          <div>
            <h4 className="mb-1 text-xs text-muted-foreground">더 나은 이웃</h4>
            {changed.length ? changed.map((c) => <p key={c.name} className="break-keep">{c.name}: {c.from} <span aria-label="에서">→</span> <span className="font-semibold">{c.to}</span></p>) : <p>없음. 이 계열의 정점입니다.</p>}
            {up > 1 && <p className="mt-1 text-xs text-muted-foreground">정점까지 {up}단계</p>}
          </div>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 border-t pt-3 text-xs">
            {axes.map((a, i) => <div key={a.name} className="contents"><dt className="text-muted-foreground">{a.name}</dt><dd className="text-right break-keep">{a.values[node.at[i]!]}</dd></div>)}
          </dl>
        </>
      ) : (
        <p className="border-t pt-3 text-xs/relaxed break-keep text-muted-foreground">t값 {node.t.toFixed(1)}. {node.kind === "version" ? "기준을 통과해 전략에 더했습니다." : "채택 기준을 통과하지 못했습니다."}</p>
      )}
    </div>
  )
}
