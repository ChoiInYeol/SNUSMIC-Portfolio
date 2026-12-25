"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Toggle } from "@workspace/ui/components/toggle"
import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"
import { startTransition, useCallback, useEffect, useMemo, useRef, useState } from "react"

import { FilterChips, FilterSelect, industryOptions, MARKETS, useFilters } from "@/components/reports/filters"
import { Swatch } from "@/components/reports/swatch"
import { WallCard } from "@/components/reports/wall-card"
import { WallGrid } from "@/components/reports/wall-grid"
import { Signed } from "@/components/signed"
import { num, pct } from "@/lib/format"
import { useQueryState } from "@/lib/query"
import { matcher, toggleResult, wallFilters, type Story } from "@/lib/report-filter"
import { industryLookup, type Industries } from "@/lib/report-industries"
import { loadReports } from "@/lib/report-rows"
import { captionsOf, groupsOf, resultOf, RESULTS, seedGroups, tally, UNPRICED, wallRows, type Basis, type Grouping, type Seed, type Tally, type WallReport } from "@/lib/wall"

const GROUPINGS: { value: Grouping; label: string }[] = [{ value: "year", label: "연도별" }, { value: "industry", label: "업종별" }, { value: "club", label: "학회별" }]
const WALL_FILTERS = ["period", "club", "industry", "market", "now", "peak", "hit", "q"] as const

/**
 * The site's signature: one square for every buy report, coloured by what became of it. The page arrives with all
 * squares in place; names, filters and prices come once the browser has the report list.
 */
export function VerdictWall({ heading, seed, stories, score, clubs, industries, club }: {
  /** The wall's own title, where the page has another one. */
  heading?: React.ReactNode
  seed: Seed
  /** Sets of filters worth a look, with how many reports each finds. */
  stories: Story[]
  /** The published scores of these reports, shown until the list has arrived. */
  score: { now: Tally; peak: Tally }
  clubs: { key: string; label: string }[]
  industries: Industries
  /** Holds only this club's reports. */
  club?: string
}) {
  const [rows, setRows] = useState<WallReport[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [basisText, setBasis] = useQueryState("basis", "now")
  const [byText, setBy] = useQueryState("group", "year")
  const [picked, setPicked] = useQueryState("report", "")
  const [every, setFilters] = useFilters()
  const basis: Basis = basisText === "peak" ? "peak" : "now"
  const by: Grouping = byText === "industry" || (byText === "club" && !club) ? byText : "year"
  const filters = useMemo(() => wallFilters(club ? { ...every, club: undefined } : every), [every, club])

  useEffect(() => {
    let live = true
    loadReports().then((all) => { if (live) startTransition(() => setRows(wallRows(all, club))) }, () => live && setFailed(true))
    return () => { live = false }
  }, [club])

  const labels = useMemo(() => new Map(clubs.map((c) => [c.key, c.label])), [clubs])
  const clubOf = useCallback((key: string) => labels.get(key) ?? key, [labels])
  const industryOf = useMemo(() => industryLookup(industries), [industries])
  const groups = useMemo(() => (rows && by !== "year" ? groupsOf(rows, by, basis, { industry: industryOf, club: clubOf }) : seedGroups(seed, basis)), [rows, by, basis, seed, industryOf, clubOf])

  const own = basis === "peak" ? "peak" : "now"
  const { lit, kept, counts } = useMemo(() => {
    const filtering = Object.values(filters).some(Boolean)
    if (!rows || !filtering) {
      const tallies = Array.from({ length: RESULTS.length }, () => 0)
      for (const digit of seed[basis]) tallies[Number(digit)]!++
      return { lit: null, kept: null, counts: tallies }
    }
    // The legend counts what the other filters leave, so it says what choosing a result would show.
    const pass = matcher(filters, industryOf), others = matcher({ ...filters, [own]: undefined }, industryOf)
    const mask = new Uint8Array(rows.length), left = Array.from({ length: RESULTS.length }, () => 0), inside: WallReport[] = []
    rows.forEach((r, at) => {
      if (others(r)) left[resultOf(r, basis)]!++
      if (pass(r)) { mask[at] = 1; inside.push(r) }
    })
    return { lit: mask, kept: inside, counts: left }
  }, [rows, filters, basis, own, seed, industryOf])

  const listed = useMemo(() => new URLSearchParams(Object.entries(filters).flatMap(([key, value]) => (value ? [[key, value]] : []))).toString(), [filters])
  const numbers = useMemo(() => (kept ? tally(kept, basis) : score[basis]), [kept, basis, score])
  const chosen = !!(filters.now || filters.peak) // a result was picked: count what is lit, not what doubled
  const counted = chosen ? "고른 리포트" : "2배 이상 오른 리포트"
  const captions = useMemo(() => captionsOf(groups, rows, lit, basis, chosen), [groups, rows, lit, basis, chosen])
  const at = rows && picked ? rows.findIndex((r) => r.id === picked) : -1
  const select = useCallback((square: number | null) => setPicked(square == null || !rows ? null : rows[square]!.id), [rows, setPicked])
  /** The next lit square as the wall is laid out now. */
  const turn = (way: 1 | -1) => {
    const order = groups.flatMap((g) => g.items).filter((square) => !lit || lit[square]), here = order.indexOf(at)
    select(order[(here + way + order.length) % order.length] ?? null)
  }
  const industryChoices = useMemo(() => industryOptions(industries), [industries])

  return (
    <div className={cn("dark -mx-4 flex flex-col gap-4 overflow-clip bg-stage px-3.5 py-5 text-foreground sm:mx-0 sm:mt-0 sm:rounded-2xl sm:border sm:px-6 sm:py-6 md:gap-5", club && "-mt-8")}>
      {heading}
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <Numbers of={numbers} basis={basis} all={score.now.reports} chosen={chosen} />
        <div className="flex flex-wrap gap-x-2 gap-y-2 md:gap-x-4">
          <Choice label="색 기준" value={basis} onChange={setBasis} options={[{ value: "now", label: "현재 수익률" }, { value: "peak", label: "최고 수익률" }]} />
          <Choice label="나눠 보기" value={by} onChange={setBy} options={club ? GROUPINGS.slice(0, 2) : GROUPINGS} />
        </div>
      </div>

      <div className="flex flex-col gap-2.5 md:gap-3">
        <p className="text-xs text-muted-foreground">
          {basis === "peak" ? "색은 발간 후 2년 안에 가장 높았던 수익률입니다." : "색은 발간일 종가에 샀을 때의 현재 수익률입니다."} 구간을 누르면 그 리포트만 보입니다.
        </p>
        <ul className="-mx-1.5 grid grid-cols-7 md:gap-1" aria-label={basis === "peak" ? "최고 수익률별 리포트 수" : "현재 수익률별 리포트 수"}>
          {RESULTS.slice(0, UNPRICED).map((r, i) => {
            const on = filters[own]?.split(".").includes(r.slug) ?? false
            return (
              <li key={r.key}>
                <Toggle
                  pressed={on} disabled={!on && !counts[i]} onPressedChange={() => setFilters({ [own]: toggleResult(filters[own], r.slug) })}
                  className={cn("h-auto w-full flex-col items-start gap-0.5 px-1.5 py-1.5 font-normal", filters[own] && !on && "opacity-45")}
                >
                  <span className="flex items-center gap-1.5 text-sm font-semibold tabular-nums"><Swatch look={i} lit />{num(counts[i])}<span className="sr-only">건</span></span>
                  <span className="text-[0.625rem] tracking-tight text-muted-foreground md:text-[0.6875rem]">{r.label}</span>
                </Toggle>
              </li>
            )
          })}
        </ul>
        <div className="-mx-3.5 flex items-center gap-1.5 overflow-x-auto px-3.5 [scrollbar-width:none] md:mx-0 md:flex-wrap md:overflow-visible md:px-0">
          <div className="flex shrink-0 items-center gap-1.5">
            {!club && <FilterSelect label="학회" value={filters.club} disabled={!rows} options={clubs.map((c) => ({ value: c.key, label: c.label }))} onChange={(value) => setFilters({ club: value })} />}
            <FilterSelect label="업종" value={filters.industry} disabled={!rows} options={industryChoices} onChange={(value) => setFilters({ industry: value })} />
            {!club && <FilterSelect label="시장" value={filters.market} disabled={!rows} options={MARKETS} onChange={(value) => setFilters({ market: value })} />}
          </div>
          <ul aria-label="바로 보기" className="flex shrink-0 gap-1.5 md:ms-auto">
            {stories.map((s) => (
              <li key={s.label}>
                <Toggle
                  variant="outline" disabled={!rows} className="h-8 rounded-full px-3 font-normal md:h-7"
                  pressed={basis === "now" && WALL_FILTERS.every((key) => (filters[key] ?? "") === (s.filters[key] ?? ""))}
                  onPressedChange={(on) => { setFilters({ ...Object.fromEntries(WALL_FILTERS.map((key) => [key, null])), ...(on ? s.filters : {}) }); setBasis("now") }}
                >{s.label} <span className="font-semibold tabular-nums">{num(s.count)}건</span></Toggle>
              </li>
            ))}
          </ul>
        </div>
        <p role="status" className={cn("text-xs text-muted-foreground", !failed && "sr-only")}>
          {failed ? "리포트를 불러오지 못했습니다. 새로고침해 주세요." : kept ? `전체 ${num(score.now.reports)}건 중 ${num(kept.length)}건` : ""}
        </p>
      </div>

      <div className="flex flex-col gap-1.5">
        {/* As tall with chips as without them, so the squares do not jump when a filter is set. */}
        <div className="flex h-8 items-end gap-3 md:h-7 md:gap-4">
          <p aria-hidden className="shrink-0 text-[0.625rem] text-muted-foreground md:w-42 md:text-end">{counted} / 전체</p>
          <FilterChips filters={filters} only={WALL_FILTERS} clubOf={clubOf} onChange={setFilters} className="min-w-0 flex-nowrap self-start overflow-x-auto [scrollbar-width:none]" />
          {!club && <Link href={listed ? `/reports?${listed}` : "/reports"} className="tap-area ms-auto shrink-0 text-xs underline underline-offset-4">목록으로 보기</Link>}
        </div>
        <WallGrid
          groups={groups} captions={captions} counted={counted} looks={seed[basis]} lit={lit} rows={rows} basis={basis}
          clubOf={clubOf} selected={at < 0 ? null : at} onSelect={select}
        />
      </div>

      {rows && at >= 0 && <WallCard key={rows[at]!.id} report={rows[at]!} club={clubOf(rows[at]!.club)} industry={industryOf(rows[at]!)} own={club === rows[at]!.club} onTurn={turn} onClose={() => select(null)} />}
    </div>
  )
}

function Choice<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: { value: T; label: string }[]; onChange: (value: T) => void }) {
  return (
    <div className="flex items-center gap-2">
      <span aria-hidden className="hidden text-xs text-muted-foreground md:inline">{label}</span>
      <SegmentedControl aria-label={label} value={value} onValueChange={(next) => next && onChange(next as T)}>
        {options.map((o) => <SegmentedControlItem key={o.value} value={o.value} className="h-7 md:h-6">{o.label}</SegmentedControlItem>)}
      </SegmentedControl>
    </div>
  )
}

/** What the lit squares add up to. */
function Numbers({ of, basis, all, chosen }: { of: Tally; basis: Basis; all: number; chosen: boolean }) {
  const share = (n: number, whole: number) => (whole ? pct((n / whole) * 100, 1, false) : "–")
  const [part, whole] = chosen ? [of.reports, all] : [of.doubled, of.reports]
  return (
    <dl className="flex items-start gap-x-4 sm:gap-x-9">
      <div className="flex flex-col gap-1">
        <dt className="text-xs text-muted-foreground">{chosen ? "고른 리포트" : basis === "peak" ? "2배 넘은 적 있는 리포트" : "2배 이상 오른 리포트"}</dt>
        <dd className="text-[2.75rem] leading-none font-bold tracking-tight proportional-nums sm:text-5xl"><Count value={part} /><span className="ms-0.5 text-xl font-semibold sm:text-2xl">건</span></dd>
        <dd className="text-xs text-muted-foreground tabular-nums">{num(whole)}건 중 {share(part, whole)}</dd>
      </div>
      <div className="flex flex-col gap-1">
        <dt className="text-xs text-muted-foreground">목표가 도달률</dt>
        <dd className="flex h-11 items-end pb-0.5 text-xl leading-none font-semibold tabular-nums sm:h-12">{share(of.hits, of.targets)}</dd>
        <dd className="text-xs text-muted-foreground tabular-nums">{num(of.targets)}건 중 {num(of.hits)}건</dd>
      </div>
      <div className="flex flex-col gap-1">
        <dt className="text-xs text-muted-foreground">{basis === "peak" ? "최고 수익률" : "현재 수익률"}</dt>
        <dd className="flex h-11 items-end pb-0.5 text-xl leading-none font-semibold sm:h-12"><Signed value={of.median} /></dd>
        <dd className="text-xs text-muted-foreground">절반은 이보다 낮음</dd>
      </div>
    </dl>
  )
}

/** Climbs or falls to its new value while the squares below change. */
function Count({ value }: { value: number }) {
  const [shown, setShown] = useState(value)
  const last = useRef(value)
  useEffect(() => {
    const from = last.current, ms = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 800
    if (from === value) return
    let frame = 0
    const began = performance.now()
    const next = (now: number) => {
      const t = ms ? Math.min(1, Math.max(0, now - began) / ms) : 1
      last.current = Math.round(from + (value - from) * (1 - (1 - t) ** 3))
      setShown(last.current)
      if (t < 1) frame = requestAnimationFrame(next)
    }
    frame = requestAnimationFrame(next)
    return () => cancelAnimationFrame(frame)
  }, [value])
  return num(shown)
}
