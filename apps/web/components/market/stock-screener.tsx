"use client"

import { IconAdjustmentsHorizontal, IconSearch, IconX } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@workspace/ui/components/empty"
import { Input } from "@workspace/ui/components/input"
import { Label } from "@workspace/ui/components/label"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { Skeleton } from "@workspace/ui/components/skeleton"
import { Slider } from "@workspace/ui/components/slider"
import { Toggle } from "@workspace/ui/components/toggle"
import { ToggleGroup, ToggleGroupItem } from "@workspace/ui/components/toggle-group"
import { cn } from "@workspace/ui/lib/utils"
import { useEffect, useMemo, useRef, useState } from "react"

import { LiveStamp } from "@/components/live/live"
import { SortPick } from "@/components/market/sort-pick"
import { StockTable } from "@/components/market/stock-table"
import { num } from "@/lib/format"
import { setQuery } from "@/lib/query"
import { MARKET_NAME } from "@/lib/rotation"
import type { Stock } from "@/lib/schemas"
import {
  CLEAR, columnsOf, conditionCount, FLAG_KEYS, FLAGS, GROUPS, known, measure, MEASURE_KEYS, parseRange, presetOf, presetPatch, PRESETS, rangeKey, rangeText, screened, sortText, VIEW_NAME,
  type Marks, type Patch, type Range, type Screen, type Sort,
} from "@/lib/screen"
import { loadStocks, STOCK_PAGE as PAGE } from "@/lib/stock-rows"

const ANY = "any"
const change = (patch: Patch) => setQuery({ page: null, ...patch })

/**
 * Every ranked share of a market, asked by conditions. What is asked lives in the address; the server's HTML holds the
 * first rows of the plain list, and the other shares come when a reader gets here or the address already asks for something.
 */
export function StockScreener({ screen: asked, industries, initial, total, marks }: { screen: Screen; industries: string[]; initial: Stock[]; total: number; marks: Marks }) {
  const [all, setAll] = useState<Stock[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [open, setOpen] = useState(false)
  const [rs, setRs] = useState<Range | null>(null) // while the slider is held; the address follows when it is let go
  const root = useRef<HTMLDivElement>(null)
  const { market } = asked
  const screen = useMemo(() => (rs ? { ...asked, ranges: { ...asked.ranges, rs } } : asked), [asked, rs])
  const plain = !conditionCount(screen) && !screen.industry && !screen.words && screen.sort.key === "rs" && screen.sort.desc && screen.page === 1
  const ready = all !== null || plain

  useEffect(() => {
    if (all) return
    let live = true
    const load = () => loadStocks().then((rows) => { if (live) { setAll(rows); setFailed(false) } }, () => live && setFailed(true))
    if (!plain) { load(); return () => { live = false } }
    const near = new IntersectionObserver(([entry]) => { if (entry?.isIntersecting) { near.disconnect(); load() } })
    near.observe(root.current!)
    return () => { live = false; near.disconnect() }
  }, [all, plain])

  const rows = useMemo(() => (all ? screened(all, screen, marks) : initial), [all, initial, screen, marks])
  const count = all ? rows.length : total, pages = Math.max(1, Math.ceil(count / PAGE)), page = Math.min(screen.page, pages)
  const visible = rows.slice((page - 1) * PAGE, page * PAGE), columns = columnsOf(screen), preset = presetOf(screen)
  const names = useMemo(() => [...new Set(all ? all.flatMap((s) => (s.market === market && s.industry ? s.industry : [])) : industries)].sort((a, b) => a.localeCompare(b, "ko")), [all, industries, market])

  const sortBy = (sort: Sort) => change({ sort: sortText(sort) === "rs" ? null : sortText(sort) })
  const turn = (to: number) => { setQuery({ page: to > 1 ? String(to) : null }); root.current?.scrollIntoView({ block: "start" }) }
  const chips = [
    ...(screen.industry ? [{ key: "industry", text: screen.industry }] : []),
    ...MEASURE_KEYS.flatMap((key) => (screen.ranges[key] ? [{ key, text: `${measure(key).label} ${rangeText(key, screen.ranges[key])}` }] : [])),
    ...screen.flags.map((key) => ({ key, text: FLAGS[key] })),
  ]

  return (
    <div ref={root} className="flex scroll-mt-20 flex-col gap-3">
      <ToggleGroup variant="outline" aria-label="자주 쓰는 조건" className="flex-wrap gap-1.5" value={preset ? [preset.key] : []}
        onValueChange={([key]) => { const next = PRESETS.find((p) => p.key === key); change(next ? presetPatch(next) : { ...presetPatch(preset!), ...Object.fromEntries(Object.keys(preset!.set).map((k) => [k, null])), sort: null, cols: null }) }}>
        {PRESETS.filter((p) => market === "KR" || !p.korea).map((p) => <ToggleGroupItem key={p.key} value={p.key}>{p.label}</ToggleGroupItem>)}
      </ToggleGroup>

      <div className="flex flex-wrap items-end gap-2">
        <Words key={asked.words} words={asked.words} />
        <Pick label="업종" value={screen.industry ?? ANY} onChange={(v) => change({ industry: v })} options={names.map((name) => ({ value: name, label: name }))} any="모든 업종" className="flex-1 sm:w-52 sm:flex-none" />
        <Button variant="outline" aria-expanded={open} aria-controls="conditions" onClick={() => setOpen(!open)}><IconAdjustmentsHorizontal data-icon="inline-start" />조건 고르기{conditionCount(screen) > 0 && ` (${conditionCount(screen)})`}</Button>
      </div>

      {open && (
        <div id="conditions" className="flex flex-col gap-5 rounded-xl border bg-card p-4">
          {GROUPS.map((group) => {
            const keys = group.keys.filter((key) => known(key, market))
            return (
              <fieldset key={group.label} className="flex flex-col gap-2.5">
                <legend className="mb-2.5 text-xs font-semibold">{group.label}</legend>
                <div className="grid grid-cols-2 items-end gap-x-3 gap-y-3 sm:grid-cols-3 lg:grid-cols-7">
                  {keys.map((key) => key === "rs"
                    ? <RsRange key={key} range={screen.ranges.rs ?? null} onDrag={setRs} onDone={(range) => { setRs(null); change({ rs: range && rangeKey(range) }) }} />
                    : <Pick key={key} label={measure(key).label} value={screen.ranges[key] ? rangeKey(screen.ranges[key]) : ANY} onChange={(v) => change({ [key]: v })} any="전체"
                        options={[...new Set([...measure(key).steps, ...(screen.ranges[key] ? [rangeKey(screen.ranges[key])] : [])])].map((step) => ({ value: step, label: rangeText(key, parseRange(step)!) }))} />)}
                </div>
              </fieldset>
            )
          })}
          <fieldset className="flex flex-wrap gap-2">
            <legend className="mb-2.5 text-xs font-semibold">리포트와 전략</legend>
            {FLAG_KEYS.map((flag) => <Toggle key={flag} variant="outline" className={flag === "idea" ? "ended:hidden" : undefined} pressed={screen.flags.includes(flag)} onPressedChange={(on) => change({ [flag]: on ? "1" : null })}>{FLAGS[flag]}</Toggle>)}
          </fieldset>
        </div>
      )}

      {chips.length > 0 && (
        <ul aria-label="적용한 조건" className="flex flex-wrap items-center gap-1.5">
          {chips.map(({ key, text }) => <li key={key}><Button variant="secondary" size="sm" onClick={() => change({ [key]: null })} aria-label={`${text} 조건 지우기`}>{text}<IconX data-icon="inline-end" /></Button></li>)}
          <li><Button variant="ghost" size="sm" onClick={() => change(CLEAR)}>모두 지우기</Button></li>
        </ul>
      )}

      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <p className="flex items-baseline gap-3 text-sm"><span aria-live="polite" className="font-semibold tabular-nums">{ready ? `${num(count)}종목` : failed ? "목록을 불러오지 못했습니다" : "불러오는 중"}</span>{visible[0] && ready && <LiveStamp of={visible[0].ticker} market={market} />}</p>
        <div className="flex items-end gap-2">
          <SortPick value={screen.sort.key} items={MEASURE_KEYS.filter((key) => known(key, market)).map((key) => ({ value: key, label: measure(key).order }))} onSort={(key) => sortBy({ key, desc: !measure(key).low })} />
          <SegmentedControl aria-label="표에서 볼 항목" value={screen.view} onValueChange={(v) => v && setQuery({ cols: v === "value" ? "value" : null })}>
            <SegmentedControlItem value="trend">{VIEW_NAME.trend}</SegmentedControlItem>
            <SegmentedControlItem value="value">{VIEW_NAME.value[market]}</SegmentedControlItem>
          </SegmentedControl>
        </div>
      </div>

      {!ready ? <div aria-busy className="flex flex-col gap-2 rounded-xl border p-3">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-8 w-full" />)}</div>
        : visible.length === 0 ? (
          <Empty className="border">
            <EmptyHeader><EmptyTitle>조건에 맞는 종목이 없습니다</EmptyTitle><EmptyDescription>조건을 하나씩 지우거나 범위를 넓혀 보세요.</EmptyDescription></EmptyHeader>
            <EmptyContent><Button variant="outline" onClick={() => change(CLEAR)}>모두 지우기</Button></EmptyContent>
          </Empty>
        ) : <StockTable stocks={visible} columns={columns} marks={marks} sort={screen.sort} label={`${MARKET_NAME[market]} 종목 ${num(count)}개`}
              onSort={(key) => sortBy({ key, desc: screen.sort.key === key ? !screen.sort.desc : !measure(key).low })} />}

      {ready && pages > 1 && (
        <nav aria-label="종목 목록 페이지" className="flex items-center justify-between gap-2 text-xs">
          <Button variant="outline" disabled={page === 1} onClick={() => turn(page - 1)}>이전</Button>
          <span className="text-muted-foreground tabular-nums">{page} / {pages}</span>
          <Button variant="outline" disabled={page === pages} onClick={() => turn(page + 1)}>다음</Button>
        </nav>
      )}
    </div>
  )
}

/** The search box keeps what is typed and tells the address after a pause. */
function Words({ words }: { words: string }) {
  const [text, setText] = useState(words)
  useEffect(() => {
    if (text === words) return
    const wait = setTimeout(() => change({ q: text.trim() ? text : null }), 250)
    return () => clearTimeout(wait)
  }, [text, words])
  return (
    <div className="flex min-w-full flex-1 flex-col gap-1.5 sm:min-w-48">
      <Label htmlFor="stock-search" className="text-xs text-muted-foreground">종목 검색</Label>
      <div className="relative">
        <IconSearch aria-hidden className="pointer-events-none absolute top-1/2 start-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
        <Input id="stock-search" type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="종목명 또는 종목코드" className="ps-7" />
      </div>
    </div>
  )
}

function Pick({ label, value, options, any, onChange, className }: { label: string; value: string; options: { value: string; label: string }[]; any: string; onChange: (value: string | null) => void; className?: string }) {
  const id = `pick-${label.replace(/\s/g, "-")}`, items = [{ value: ANY, label: any }, ...options]
  return (
    <div className={cn("flex min-w-0 flex-col gap-1.5", className)}>
      <span id={id} className="truncate text-xs text-muted-foreground">{label}</span>
      <Select value={value} onValueChange={(v) => onChange(!v || v === ANY ? null : String(v))} items={items}>
        <SelectTrigger aria-labelledby={id} className="w-full"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>{items.map((o) => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </div>
  )
}

function RsRange({ range, onDrag, onDone }: { range: Range | null; onDrag: (range: Range) => void; onDone: (range: Range | null) => void }) {
  const value = [range?.min ?? 1, range?.max ?? 99]
  const read = ([min, max]: number[]): Range => ({ min: min === 1 ? null : min!, max: max === 99 ? null : max! })
  return (
    <div className="col-span-2 flex flex-col gap-1.5 sm:col-span-1 lg:col-span-2">
      <span className="flex justify-between text-xs text-muted-foreground">RS<span className="font-semibold text-foreground tabular-nums">{value[0]}~{value[1]}</span></span>
      <div className="flex h-7 items-center">
        <Slider min={1} max={99} value={value} labels={["RS 최솟값", "RS 최댓값"]} onValueChange={(v) => onDrag(read(v as number[]))}
          onValueCommit={(v) => { const next = read(v as number[]); onDone(next.min == null && next.max == null ? null : next) }} />
      </div>
    </div>
  )
}
