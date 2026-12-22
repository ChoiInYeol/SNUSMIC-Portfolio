"use client"

import { IconMinus, IconPlus, IconRestore } from "@tabler/icons-react"
import { useMemo, useRef, useState } from "react"
import { Button } from "@workspace/ui/components/button"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { cn } from "@workspace/ui/lib/utils"

import { Signed } from "@/components/signed"
import { num } from "@/lib/format"
import type { Growth } from "@/lib/schemas"

type Node = Growth["nodes"][number]
type Window = "seen" | "later" | "old"
type View = { x: number; y: number; size: number }

const WHOLE: View = { x: 0, y: 0, size: 1000 }
const FULL_COLOR = 12 // percentage points from the average at which a dot is fully coloured
const FOLLOW = 0.72   // how much of a pull each further neighbour feels
const LABEL: Partial<Record<Node["kind"], string>> = { start: "신호 묶음", best: "앞 기간 1위" }

const radius = (n: Node) => (n.kind === "start" ? 13 : n.kind === "best" || n.kind === "version" ? 10 : n.kind === "trial" ? 4.5 : "size" in n ? 4 + 1.15 * Math.log10(n.size) : 4)
/** Trials are differences already; a setting is measured against the average of all settings. */
const standing = (n: Node, window: Window, average: Growth["average"]) => ("at" in n ? n[window] - average[window] : n[window])
const color = (v: number) => `color-mix(in oklch, var(${v > 0 ? "--up" : "--down"}) ${Math.round(100 * Math.min(1, Math.abs(v) / FULL_COLOR))}%, var(--muted-foreground))`

export function FamilyGraph({ nodes, near, axes, average, windows }: { nodes: Growth["nodes"]; near: Growth["near"]; axes: Growth["axes"]; average: Growth["average"]; windows: { value: Window; label: string }[] }) {
  const start = nodes.findIndex((n) => n.kind === "start")
  const [window, setWindow] = useState<Window>("later")
  const [chosen, setChosen] = useState(start)
  const [over, setOver] = useState<number | null>(null)
  const [view, setView] = useState<View>(WHOLE)
  const [pull, setPull] = useState<{ node: number; dx: number; dy: number } | null>(null)
  const svg = useRef<SVGSVGElement>(null)
  const grip = useRef<{ node: number | null; x: number; y: number; view: View; moved: boolean } | null>(null)

  const children = useMemo(() => {
    const out: number[][] = nodes.map(() => [])
    nodes.forEach((n, k) => { if (n.parent != null) out[n.parent]!.push(k) })
    const weight = (k: number) => { const n = nodes[k]!; return "at" in n ? n.size : 0 }
    return out.map((own) => own.sort((a, b) => weight(b) - weight(a)))
  }, [nodes])

  const active = over ?? chosen
  const line = useMemo(() => {
    const out = new Set<number>()
    for (let k: number | null = active; k != null; k = nodes[k]!.parent) out.add(k)
    return out
  }, [active, nodes])

  // A dragged dot takes its neighbours along, less with every step between them.
  const shift = useMemo(() => {
    if (!pull) return null
    const out = new Map([[pull.node, 1]]), queue = [pull.node]
    for (let k = queue.shift(); k != null; k = queue.shift()) {
      const force = out.get(k)! * FOLLOW, parent = nodes[k]!.parent
      if (force < 0.03) continue
      for (const next of parent == null ? children[k]! : [parent, ...children[k]!]) if (!out.has(next)) { out.set(next, force); queue.push(next) }
    }
    return out
  }, [pull, nodes, children])
  const at = (k: number) => {
    const n = nodes[k]!, force = shift?.get(k) ?? 0
    return { x: n.x + force * (pull?.dx ?? 0), y: n.y + force * (pull?.dy ?? 0) }
  }

  const zoom = (by: number) => setView((v) => {
    const size = Math.min(1000, Math.max(150, v.size * by))
    return clamp({ x: v.x + (v.size - size) / 2, y: v.y + (v.size - size) / 2, size })
  })
  const scale = () => view.size / (svg.current?.getBoundingClientRect().width ?? 1000)

  function onPointerDown(e: React.PointerEvent<SVGSVGElement>) {
    const hit = (e.target as Element).getAttribute("data-node")
    if (hit == null && e.pointerType === "touch" && view.size === 1000) return // let the page scroll
    grip.current = { node: hit == null ? null : Number(hit), x: e.clientX, y: e.clientY, view, moved: false }
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  function onPointerMove(e: React.PointerEvent<SVGSVGElement>) {
    const g = grip.current
    if (!g) return
    const dx = (e.clientX - g.x) * scale(), dy = (e.clientY - g.y) * scale()
    if (!g.moved && Math.hypot(e.clientX - g.x, e.clientY - g.y) < 4) return
    g.moved = true
    if (g.node == null) setView(clamp({ ...g.view, x: g.view.x - dx, y: g.view.y - dy }))
    else setPull({ node: g.node, dx, dy })
  }
  function onPointerUp() {
    const g = grip.current
    if (g?.node != null && !g.moved) setChosen(g.node)
    grip.current = null
    setPull(null)
  }
  function onKeyDown(e: React.KeyboardEvent) {
    const parent = nodes[chosen]!.parent
    const beside = parent == null ? [] : children[parent]!
    const next = e.key === "ArrowUp" ? parent
      : e.key === "ArrowDown" ? children[chosen]![0]
      : e.key === "ArrowRight" ? beside[(beside.indexOf(chosen) + 1) % beside.length]
      : e.key === "ArrowLeft" ? beside[(beside.indexOf(chosen) - 1 + beside.length) % beside.length]
      : undefined
    if (!e.key.startsWith("Arrow")) return
    e.preventDefault()
    if (next != null) { setOver(null); setChosen(next) }
  }

  return (
    <div className="grid overflow-hidden rounded-xl border bg-card lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="relative">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2">
          <SegmentedControl aria-label="색으로 볼 기간" value={window} onValueChange={(v) => v && setWindow(v as Window)}>
            {windows.map((w) => <SegmentedControlItem key={w.value} value={w.value}>{w.label}</SegmentedControlItem>)}
          </SegmentedControl>
          <div className="flex gap-1">
            <Button variant="outline" size="icon" aria-label="확대" onClick={() => zoom(0.7)}><IconPlus /></Button>
            <Button variant="outline" size="icon" aria-label="축소" onClick={() => zoom(1 / 0.7)}><IconMinus /></Button>
            <Button variant="outline" size="icon" aria-label="처음 위치로" onClick={() => { setView(WHOLE); setChosen(start) }}><IconRestore /></Button>
          </div>
        </div>
        <svg
          ref={svg}
          viewBox={`${view.x} ${view.y} ${view.size} ${view.size}`}
          tabIndex={0}
          role="group"
          aria-label="전략 가계도. 위쪽 화살표는 더 나은 이웃, 아래쪽은 거기서 갈라진 전략, 좌우는 형제 전략으로 이동합니다."
          className={cn("block aspect-square max-h-[42rem] w-full cursor-grab outline-none select-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset active:cursor-grabbing", view.size < 1000 && "touch-none")}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
          onPointerLeave={() => setOver(null)}
          onKeyDown={onKeyDown}
        >
          {near.map(([a, b]) => {
            const from = at(a), to = at(b)
            return <line key={`${a}-${b}`} x1={from.x} y1={from.y} x2={to.x} y2={to.y} className={active === a || active === b ? "stroke-muted-foreground" : "stroke-border/60"} strokeWidth={0.8} />
          })}
          {nodes.map((n, k) => {
            if (n.parent == null) return null
            const a = at(k), b = at(n.parent), lit = line.has(k)
            return <line key={k} x1={a.x} y1={a.y} x2={b.x} y2={b.y} className={lit ? "stroke-foreground" : "stroke-muted-foreground/50"} strokeWidth={lit ? 2.5 : 1.2} strokeDasharray={"at" in n || lit ? undefined : "3 3"} />
          })}
          {nodes.map((n, k) => {
            const p = at(k), v = standing(n, window, average), tried = !("at" in n)
            return (
              <circle
                key={k} data-node={k} cx={p.x} cy={p.y} r={radius(n) + (k === active ? 3 : 0)}
                fill={tried && n.kind === "trial" ? "var(--card)" : color(v)}
                stroke={tried ? color(v) : line.has(k) || LABEL[n.kind] ? "var(--foreground)" : "var(--card)"}
                strokeWidth={LABEL[n.kind] ? 3 : tried ? 2 : 1.5}
                opacity={line.has(k) || LABEL[n.kind] || over == null ? 1 : 0.35}
                onPointerEnter={(e) => { if (e.pointerType === "mouse" && !grip.current) setOver(k) }}
                onPointerLeave={() => setOver(null)}
              />
            )
          })}
          {nodes.map((n, k) => {
            const text = LABEL[n.kind]
            if (!text) return null
            const p = at(k), size = 24 * (view.size / 1000), end = p.x > 700
            return <text key={k} x={p.x + (end ? -1 : 1) * (radius(n) + 8)} y={p.y + size / 3} textAnchor={end ? "end" : "start"} fontSize={size} className="pointer-events-none fill-foreground stroke-card font-semibold [paint-order:stroke] max-sm:[font-size:38px]" strokeWidth={5}>{text}</text>
          })}
        </svg>
      </div>
      <Facts node={nodes[active]!} parent={nodes[active]!.parent == null ? null : nodes[nodes[active]!.parent!]!} up={line.size - 1} axes={axes} average={average} windows={windows} />
    </div>
  )
}

function clamp(v: View): View {
  const edge = 1000 - v.size
  return { ...v, x: Math.min(edge, Math.max(0, v.x)), y: Math.min(edge, Math.max(0, v.y)) }
}

function Facts({ node, parent, up, axes, average, windows }: { node: Node; parent: Node | null; up: number; axes: Growth["axes"]; average: Growth["average"]; windows: { value: Window; label: string }[] }) {
  const own = "at" in node
  const changed = own && parent && "at" in parent ? axes.map((a, i) => ({ name: a.name, from: a.values[node.at[i]!]!, to: a.values[parent.at[i]!]!, same: node.at[i] === parent.at[i] })).filter((c) => !c.same) : []
  return (
    <div className="flex flex-col gap-4 border-t p-4 text-sm lg:max-h-[45rem] lg:overflow-y-auto lg:border-t-0 lg:border-l" aria-live="polite">
      <div>
        <h3 className="font-semibold break-keep">{own ? (LABEL[node.kind] ?? "신호 조합") : node.name}</h3>
        <p className="mt-0.5 text-xs/relaxed break-keep text-muted-foreground">
          {!own ? "신호 묶음에 이 조건을 더했을 때의 차이입니다."
            : node.kind === "start" ? `${num(node.size)}개 조합이 이쪽으로 모입니다.`
            : `신호 묶음과 조건 ${node.steps}개가 다르고, 초과수익의 상관은 ${node.alike.toFixed(2)}입니다.`}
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
            <h4 className="mb-1 text-xs text-muted-foreground">{changed.length ? "더 나은 이웃으로 가려면" : "더 나은 이웃"}</h4>
            {changed.length ? changed.map((c) => <p key={c.name} className="break-keep">{c.name}: {c.from}에서 <span className="font-semibold">{c.to}</span>로 변경</p>) : <p>없음. 이 계열의 정점입니다.</p>}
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
