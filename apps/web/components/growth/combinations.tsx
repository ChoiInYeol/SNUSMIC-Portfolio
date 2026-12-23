"use client"

import { IconTable } from "@tabler/icons-react"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { Toggle } from "@workspace/ui/components/toggle"
import dynamic from "next/dynamic"
import { useEffect, useMemo, useRef, useState } from "react"

import { differ, distances, lineage, radii, type Place } from "@/lib/closeness"
import { num, pct } from "@/lib/format"
import { useQueryState } from "@/lib/query"

import { ComboPanel } from "./combo-panel"
import { ComboTable } from "./combo-table"
import { lead, meanOf, nameOf, type Axes, type Combo, type Period } from "./combos"
import type { MapLook, MapWords } from "./map-canvas"
import { FULL, GREY, shade } from "./shades"

const SCALE = [pct(-FULL, 0), pct(FULL, 0)].map((v) => `${v}p`), SHADES = `linear-gradient(to right, ${[-1, -0.5, -0.2, 0, 0.2, 0.5, 1].map((part) => shade(part * FULL)).join()})`
const ComboMap = dynamic(() => import("./combo-map"), { ssr: false })

/**
 * The combinations as a map and as lines over three periods, with one selection for both. On the map, nearness is what two
 * have in common; colour is how they did in the period chosen, the one after the choice unless the reader asks for another.
 */
export function Combinations({ combos, axes, average, periods, places, parts }: {
  combos: Combo[]
  axes: Axes
  average: Record<Period["key"], number>
  periods: Period[]
  places: Place[]
  /** The conditions that hold a part of the map together. */
  parts: { axis: number; value: number }[]
}) {
  const [picked, setPicked] = useState<number | null>(null), [over, setOver] = useState<number | null>(null), [asTable, setAsTable] = useState(false)
  const [asked, setTrait] = useQueryState("trait", "none"), [when, setWhen] = useQueryState("period", "later")
  const period = periods.find((p) => p.key === when) ?? periods.at(-1)!
  const [axis, value] = asked.split(".").map(Number) as [number, number], trait = asked === `${axis}.${value}` && combos.some((c) => c.at[axis] === value) ? asked : "none"

  const bundle = combos.findIndex((c) => c.kind === "start")
  const data = useMemo(() => { const far = distances(combos.map((c) => c.at)); return { places, far, radius: radii(far), tree: lineage(far, places, bundle) } }, [combos, places, bundle])
  const near = useMemo(() => data.far.map((row) => row.flatMap((d, i) => (d === 1 ? [i] : []))), [data])
  const words = useMemo((): MapWords => {
    const axisOf = (a: number, b: number) => differ(combos[a]!.at, combos[b]!.at)[0]!
    return {
      marks: combos.flatMap((c, i) => (c.kind === "setting" ? [] : [i])), name: (i) => nameOf(combos, i), value: lead, apart: (n) => `조건 ${n}개 차이`,
      change: (from, to) => { const i = axisOf(from, to); return `${axes[i]!.name} ${axes[i]!.values[combos[to]!.at[i]!]}` }, link: (a, b) => axes[axisOf(a, b)]!.name,
    }
  }, [combos, axes])
  const lit = useMemo(() => combos.map((c) => trait === "none" || c.at[axis] === value), [combos, trait, axis, value])
  const values = useMemo(() => combos.map((c) => c[period.key]), [combos, period])
  const signs = useMemo(() => (trait === "none" ? parts : [{ axis, value }]).map((part) => {
    const members = combos.flatMap((c, i) => (c.at[part.axis] === part.value ? [i] : []))
    return { key: `${part.axis}.${part.value}`, over: axes[part.axis]!.name, title: axes[part.axis]!.values[part.value]!, value: meanOf(members.map((i) => values[i]!)) ?? 0, members }
  }), [parts, combos, axes, values, trait, axis, value])
  // The one looked at is compared with the one picked, and that one with the bundle.
  const active = over ?? picked ?? bundle, base = over !== null && picked !== null && over !== picked ? picked : bundle
  const look = useMemo((): MapLook => ({ values, lit, signs, picked: picked ?? bundle, focus: over ?? picked, base }), [values, lit, signs, picked, over, bundle, base])
  const chosen = values.filter((_, i) => lit[i]), ahead = chosen.filter((v) => v > 0).length, relatives = near[picked ?? bundle]!
  const said = `${nameOf(combos, picked ?? bundle)}. ${period.role} ${lead(values[picked ?? bundle]!)}. 조건 하나만 다른 조합 ${relatives.length}개${relatives.length ? `, 평균 ${lead(meanOf(relatives.map((i) => values[i]!))!)}` : ""}.`

  // The map's script comes once the map is about to be seen.
  const frame = useRef<HTMLDivElement>(null), [close, setClose] = useState(false)
  useEffect(() => {
    const watcher = new IntersectionObserver(([entry]) => { if (entry?.isIntersecting) { watcher.disconnect(); setClose(true) } }, { rootMargin: "400px" })
    watcher.observe(frame.current!)
    return () => watcher.disconnect()
  }, [])

  return (
    <div style={GREY} className="grid gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_23rem]">
      <figure className="flex min-w-0 flex-col gap-3">
        <figcaption className="flex items-center gap-1.5 text-xs sm:gap-3">
          <SegmentedControl value={period.key} onValueChange={(key) => key && setWhen(key as string)} aria-label="성적을 볼 기간">
            {periods.map((p) => <SegmentedControlItem key={p.key} value={p.key} title={p.span}>{p.role}</SegmentedControlItem>)}
          </SegmentedControl>
          <Trait combos={combos} axes={axes} value={trait} onPick={setTrait} />
          <Toggle size="sm" pressed={asTable} onPressedChange={setAsTable} aria-label="표로 보기" title="표로 보기" className="ms-auto text-muted-foreground aria-pressed:text-foreground"><IconTable aria-hidden className="size-4" /></Toggle>
        </figcaption>
        <div ref={frame} className="relative h-108 max-h-[85svh] overflow-hidden rounded-xl border bg-card sm:h-132">
          {asTable ? <ComboTable combos={combos} periods={periods} period={period} near={near} lit={lit} picked={picked} onPeriod={setWhen} onPick={setPicked} />
            : <>
              {close && <ComboMap data={data} look={look} words={words} said={said} onOver={setOver} onPick={setPicked} onSign={(key) => setTrait(key === trait ? null : key)} />}
              <p className="pointer-events-none absolute top-2 left-2 flex items-center gap-1.5 rounded-md bg-card/80 px-1.5 py-1 text-[0.65rem] text-muted-foreground tabular-nums">
                연 초과수익 <span>{SCALE[0]}</span><span aria-hidden className="h-1.5 w-16 rounded-full" style={{ background: SHADES }} /><span>{SCALE[1]}</span>
              </p>
            </>}
        </div>
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <p role="status">
            {trait === "none" ? "조합" : `${axes[axis]!.name} ‘${axes[axis]!.values[value]}’ 조합`} {num(chosen.length)}개 중 {period.key === "later" ? "그 뒤에도" : period.key === "seen" ? "고른 기간에" : "그 전에"} 지수를 앞선 것은 <span className="font-medium text-foreground">{num(ahead)}개</span>, 평균은 {lead(meanOf(chosen) ?? 0)}입니다.
          </p>
          {trait !== "none" && <button type="button" onClick={() => setTrait(null)} className="tap-area rounded-sm underline underline-offset-4 outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">모든 조합 보기</button>}
        </div>
      </figure>
      {/* On a wide screen the details scroll in their column: the page must not move under a pointer that wanders over the map. */}
      <div className="relative">
        <div className="lg:absolute lg:-inset-x-1 lg:inset-y-0 lg:overflow-y-auto lg:px-1 lg:pb-8 lg:[mask-image:linear-gradient(to_bottom,black_calc(100%-2rem),transparent)] lg:[scrollbar-width:none]">
          <ComboPanel combos={combos} axes={axes} average={average} periods={periods} period={period} near={near} active={active} base={base} picked={picked} lit={lit} onOver={setOver} onPick={setPicked} />
        </div>
      </div>
    </div>
  )
}

/** Any one choice of any condition, to see where the combinations that share it lie. */
function Trait({ combos, axes, value, onPick }: { combos: Combo[]; axes: Axes; value: string; onPick: (trait: string | null) => void }) {
  const groups = axes.map((a, i) => ({ name: a.name, choices: a.values.flatMap((name, j) => (combos.some((c) => c.at[i] === j) ? [{ value: `${i}.${j}`, name }] : [])) }))
  const items = [{ value: "none", label: "모든 조합" }, ...groups.flatMap((g) => g.choices.map((c) => ({ value: c.value, label: `${g.name}: ${c.name}` })))]
  return (
    <Select value={value} onValueChange={(next) => onPick(next as string | null)} items={items}>
      <SelectTrigger aria-label="강조할 조건" className="min-w-0 shrink sm:max-w-64"><SelectValue className="min-w-0"><span className="truncate">{items.find((item) => item.value === value)?.label}</span></SelectValue></SelectTrigger>
      <SelectContent>
        <SelectItem value="none">모든 조합</SelectItem>
        {groups.map((g) => <SelectGroup key={g.name}><SelectLabel>{g.name}</SelectLabel>{g.choices.map((c) => <SelectItem key={c.value} value={c.value}>{c.name}</SelectItem>)}</SelectGroup>)}
      </SelectContent>
    </Select>
  )
}
