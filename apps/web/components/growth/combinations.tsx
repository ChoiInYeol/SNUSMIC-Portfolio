"use client"

import { IconTable } from "@tabler/icons-react"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { Toggle } from "@workspace/ui/components/toggle"
import dynamic from "next/dynamic"
import { useMemo, useRef, useState } from "react"

import type { Calendar } from "@/components/lab/year-rows"
import { differ, distances, lineage, radii, type Place } from "@/lib/closeness"
import { num, pct } from "@/lib/format"
import { useNear } from "@/lib/near"
import { useQueryState } from "@/lib/query"
import type { Growth } from "@/lib/schemas"

import { fullOf, GREY, shade } from "./shades"
import { ComboPanel } from "./combo-panel"
import { ComboTable } from "./combo-table"
import { gapOf, meanOf, type Axes, type Combo, type When } from "./combos"
import type { MapLook, MapWords, Mark } from "./map-canvas"
import { StatePicker, YearPicker } from "./when-picker"

const SHADES = `linear-gradient(to right, ${[-1, -0.5, -0.2, 0, 0.2, 0.5, 1].map((part) => shade(part, 1)).join()})`
const ComboMap = dynamic(() => import("./combo-map"), { ssr: false })

/**
 * The combinations as a map: nearness is what two have in common, colour how they did against the KOSPI over all years, in
 * one year or in one state of the market. The panel beside it tells about the one looked at.
 */
export function Combinations({ combos, axes, calendar, until, all, learned, places, parts }: {
  combos: Combo[]
  axes: Axes
  calendar: Calendar
  /** The states of the market are told up to this year as well: the few after it weigh much. */
  until: number
  /** All settings, of which the map shows a few: the share that did better than the KOSPI, in %, and the average by year. */
  all: Growth["all"]
  learned: number
  places: Place[]
  /** The conditions that hold a part of the map together. */
  parts: { axis: number; value: number }[]
}) {
  const { years, index_years, states } = calendar, span = `${years[0]}~${years.at(-1)}년`
  const [picked, setPicked] = useState<number | null>(null), [over, setOver] = useState<number | null>(null), [asTable, setAsTable] = useState(false)
  const [asked, setTrait] = useQueryState("trait", "none"), [time, setTime] = useQueryState("when", "all")
  const when = useMemo((): When => {
    const year = years.indexOf(Number(time)), state = states.findIndex((s) => s.key === time)
    return year >= 0 ? { kind: "year", at: year } : state >= 0 ? { kind: "state", at: state } : { kind: "all" }
  }, [time, years, states])
  const onWhen = (next: When) => setTime(next.kind === "all" ? "all" : next.kind === "year" ? String(years[next.at]) : states[next.at]!.key)
  const [axis, value] = asked.split(".").map(Number) as [number, number], trait = asked === `${axis}.${value}` && combos.some((c) => c.at[axis] === value) ? asked : "none"

  const rule = Math.max(0, combos.findIndex((c) => c.kind === "rule"))
  const data = useMemo(() => { const far = distances(combos.map((c) => c.at)); return { places, far, radius: radii(far), tree: lineage(far, places, rule) } }, [combos, places, rule])
  const near = useMemo(() => data.far.map((row) => row.flatMap((d, i) => (d === 1 ? [i] : []))), [data])
  const full = useMemo(() => ({ all: fullOf(combos.map((c) => c.gap)), year: fullOf(combos.flatMap((c) => c.years)), state: fullOf(combos.flatMap((c) => c.states)) }), [combos])
  const words = useMemo((): MapWords => {
    const axisOf = (a: number, b: number) => differ(combos[a]!.at, combos[b]!.at)[0]!
    return {
      value: (v) => `${pct(v)}p`, apart: (n) => `조건 ${n}개 차이`,
      change: (from, to) => { const i = axisOf(from, to); return `${axes[i]!.name} ${axes[i]!.values[combos[to]!.at[i]!]}` }, link: (a, b) => axes[axisOf(a, b)]!.name,
    }
  }, [combos, axes])

  // In a year the setting chosen for it is the one to look at, else the one closest to the strategy the site follows.
  const chosen = useMemo(() => years.map((year) => combos.findIndex((c) => c.picked.includes(year))), [combos, years])
  const own = when.kind === "year" ? chosen[when.at]! : -1, home = own >= 0 ? own : rule
  const lit = useMemo(() => combos.map((c) => trait === "none" || c.at[axis] === value), [combos, trait, axis, value])
  const values = useMemo(() => combos.map((c) => gapOf(c, when)), [combos, when])
  const marks = useMemo((): Mark[] => combos.flatMap((c, node) => (
    c.kind === "rule" ? [{ node, name: "듀얼 모멘텀과 비슷", color: "--chart-1", quiet: false }]
      : c.picked.length ? [{ node, name: node === own && when.kind === "year" ? `${years[when.at]}년에 고른 조합` : c.picked.join(", "), color: "--chart-3", quiet: node !== own }] : []
  )), [combos, own, when, years])
  const trail = useMemo(() => (when.kind === "year" ? chosen.slice(0, when.at + 1).filter((node) => node >= 0) : []), [chosen, when])
  const signs = useMemo(() => (trait === "none" ? parts : [{ axis, value }]).map((part) => {
    const members = combos.flatMap((c, i) => (c.at[part.axis] === part.value ? [i] : []))
    return { key: `${part.axis}.${part.value}`, over: axes[part.axis]!.name, title: axes[part.axis]!.values[part.value]!, value: meanOf(members.map((i) => values[i]!)), members }
  }), [parts, combos, axes, values, trait, axis, value])
  const shown = picked ?? home, active = over ?? shown
  const look = useMemo((): MapLook => ({ values, full: full[when.kind], lit, signs, marks, trail, picked: shown, focus: over ?? picked, base: shown }), [values, full, when, lit, signs, marks, trail, shown, over, picked])

  const mine = values.filter((_, i) => lit[i]), ahead = mine.filter((v) => v > 0).length, before = when.kind === "state" ? combos.filter((c, i) => lit[i] && c.until[when.at]! > 0).length : 0, subject = trait === "none" ? "지도의 조합" : `${axes[axis]!.name} '${axes[axis]!.values[value]}' 조합`
  const count = <>{subject} {num(mine.length)}개 중 <b className="font-semibold text-foreground">{num(ahead)}개</b></>
  const told = when.kind === "year" ? <>{years[when.at]}년 코스피 수익률은 <b className="font-semibold text-foreground">{pct(index_years[when.at])}</b>였습니다. {count}가 그보다 높았습니다.</>
    : when.kind === "state" ? <>{states[when.at]!.note}, 모두 {num(states[when.at]!.months)}개월입니다. 이때 코스피는 연 <b className="font-semibold text-foreground">{pct(states[when.at]!.index)}</b>였고, {count}가 그보다 높았습니다. {until}년까지만 보면 {num(before)}개입니다.</>
      : <>{count}가 {span} 코스피보다 수익률이 높았습니다. 지도에는 성적이 좋았던 조합을 주로 그렸습니다. 계산한 조합 전체에서 코스피보다 높았던 것은 {pct(all.beat, 0, false)}입니다.</>
  const frame = useRef<HTMLDivElement>(null), close = useNear(frame) // the map's script comes once the map is about to be seen

  return (
    <div style={GREY} className="grid gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
      <figure className="flex min-w-0 flex-col gap-3">
        <figcaption className="flex flex-wrap items-center gap-x-2 gap-y-2 text-xs sm:gap-x-3">
          <SegmentedControl value={when.kind} onValueChange={(kind) => onWhen(kind === "year" ? { kind, at: years.length - 1 } : kind === "state" ? { kind, at: 0 } : { kind: "all" })} aria-label="언제의 성적으로 칠할지">
            <SegmentedControlItem value="all">전체 기간</SegmentedControlItem><SegmentedControlItem value="year">연도별</SegmentedControlItem><SegmentedControlItem value="state">시장 상태별</SegmentedControlItem>
          </SegmentedControl>
          <Trait combos={combos} axes={axes} value={trait} onPick={setTrait} />
          <Toggle size="sm" pressed={asTable} onPressedChange={setAsTable} aria-label="표로 보기" title="표로 보기" className="ms-auto text-muted-foreground aria-pressed:text-foreground"><IconTable aria-hidden className="size-4" /></Toggle>
        </figcaption>
        {when.kind === "year" && <YearPicker years={years} gaps={all.years} at={when.at} onPick={(at) => onWhen({ kind: "year", at })} />}
        {when.kind === "state" && <StatePicker states={states} at={when.at} onPick={(at) => onWhen({ kind: "state", at })} />}
        <p role="status" className="min-h-9 text-xs/relaxed text-pretty text-muted-foreground sm:min-h-0">{told}</p>
        <div ref={frame} className="relative h-108 max-h-[85svh] overflow-hidden rounded-xl border bg-card sm:h-136">
          {asTable ? <ComboTable combos={combos} axes={axes} when={when} name={when.kind === "all" ? span : when.kind === "year" ? `${years[when.at]}년` : states[when.at]!.name} near={near} lit={lit} picked={shown} onPick={setPicked} />
            : <>
              {close && <ComboMap data={data} look={look} words={words} said={`${combos[shown]!.name}. 코스피와의 차이 ${pct(values[shown])}p.`} onOver={setOver} onPick={setPicked} onSign={(key) => setTrait(key === trait ? null : key)} />}
              <p className="pointer-events-none absolute top-2 left-2 flex items-center gap-1.5 rounded-md bg-card/80 px-1.5 py-1 text-[0.6875rem] text-muted-foreground tabular-nums">
                코스피보다 <span>-{full[when.kind]}%p</span><span aria-hidden className="h-1.5 w-14 rounded-full" style={{ background: SHADES }} /><span>+{full[when.kind]}%p</span>
              </p>
            </>}
        </div>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <li className="flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-full border-2 border-chart-3" />그 전 {learned}년 성적이 가장 좋아 그해에 고른 조합{trail.length > 1 && " (선은 옮겨 간 순서)"}</li>
          <li className="flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-full border-2 border-chart-1" />이 사이트가 따르는 전략 &#39;듀얼 모멘텀&#39;과 가장 비슷한 조합</li>
          {trait !== "none" && <li className="ms-auto"><button type="button" onClick={() => setTrait(null)} className="tap-area rounded-sm underline underline-offset-4 outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">모든 조합 보기</button></li>}
        </ul>
      </figure>
      {/* On a wide screen the details scroll in their column: the page must not move under a pointer that wanders over the map. */}
      <div className="relative max-lg:border-t max-lg:pt-5">
        <div className="lg:absolute lg:-inset-x-1 lg:inset-y-0 lg:overflow-y-auto lg:px-1 lg:pb-8 lg:[mask-image:linear-gradient(to_bottom,black_calc(100%-2rem),transparent)] lg:[scrollbar-width:none]">
          <ComboPanel combos={combos} axes={axes} calendar={calendar} until={until} learned={learned} when={when} full={full} near={near} active={active} picked={picked} home={home} onWhen={onWhen} onOver={setOver} onPick={setPicked} />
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
      <SelectTrigger aria-label="지도에서 강조할 조건" className="min-w-0 shrink sm:max-w-64"><SelectValue className="min-w-0"><span className="truncate">{items.find((item) => item.value === value)?.label}</span></SelectValue></SelectTrigger>
      <SelectContent>
        <SelectItem value="none">모든 조합</SelectItem>
        {groups.map((g) => <SelectGroup key={g.name}><SelectLabel>{g.name}</SelectLabel>{g.choices.map((c) => <SelectItem key={c.value} value={c.value}>{c.name}</SelectItem>)}</SelectGroup>)}
      </SelectContent>
    </Select>
  )
}
