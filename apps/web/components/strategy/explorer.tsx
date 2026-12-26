"use client"

import { Button } from "@workspace/ui/components/button"
import { Input } from "@workspace/ui/components/input"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { Skeleton } from "@workspace/ui/components/skeleton"
import { cn } from "@workspace/ui/lib/utils"
import { useCallback, useEffect, useMemo, useRef, useState } from "react"

import { ChartTable, ChartTools } from "@/components/charts/chart-tools"
import { Plot, RangePicker, Swatch, type TimeSeries } from "@/components/charts/time-chart"
import { useTimeline } from "@/components/charts/use-timeline"
import { Signed } from "@/components/signed"
import { aheadOf, heldFor, leadByStart, payIns, payLeadByStart, rateOf, worstFalls, worthOf, yearsBetween } from "@/lib/performance"
import { download } from "@/lib/download"
import { date, direction, krw, num, pct } from "@/lib/format"
import { josa } from "@/lib/josa"
import { useQueryState } from "@/lib/query"
import { fallsFrom, measure, type Stretch } from "@/lib/ranges"

import { HeldTable, WorstFalls } from "./history"
import { lookOf, type DailyLine, type Line } from "./lines"
import { Numbers } from "./numbers"
import { StartStrip } from "./start-strip"
import { Years, type YearRow } from "./years"

/** What a strategy is compared with until the reader picks another index, how often it was ahead of that, and the day its rule was made: what is before it was known then. */
type Opening = { index: string; ahead: Ahead; made: string }
export type ExplorerProps = {
  /** The strategies first, then the indices. */
  lines: Line[]
  /** By strategy. */
  openings: Record<string, Opening>
  /** The numbers over all days, for the page before the daily values are there. */
  whole: Record<string, Stretch & { now: number }>
  years: { names: string[]; rows: YearRow[] }
  span: [first: string, last: string]
}
type Nav = { dates: string[]; lines: DailyLine[] }
type Ahead = { starts: number; share: number }

const PLOT = "h-80 sm:h-96"
const PAID = { color: "--chart-muted", dash: "dotted" } as const
const COLUMNS = ["수익률", "고점 대비", "CAGR", "MDD"]
const NOTE = "비용을 뺀 원화 수익률입니다. CAGR은 연평균 수익률, MDD는 최고점에서 가장 크게 떨어진 폭(최대 낙폭)입니다."
const MONTHLY_NOTE = "비용을 뺀 원화 금액입니다. 연 수익률은 돈을 넣은 날을 반영해 계산합니다."
const numbersOf = (change: number | null, fall: number | null | undefined, cagr: number | null | undefined, mdd: number | null | undefined) => [
  <Signed key="change" value={change} className="font-medium" />, pct(fall), <Signed key="cagr" value={cagr} />, pct(mdd),
]

/** The strategies and the indices from any day on, and one strategy against one index. Every number on it is worked out from the same daily values. */
export function Explorer(props: ExplorerProps) {
  const { lines, openings, whole, years, span } = props
  const [nav, setNav] = useState<Nav | null>(null), [failed, setFailed] = useState(false)
  const load = useCallback(() => {
    // The names are the page's: the file has the long ones.
    download("nav").then(({ dates, lines: daily }) => setNav({ dates, lines: daily.map((l) => ({ ...l, name: lines.find((x) => x.key === l.key)!.name })) }), () => setFailed(true))
  }, [lines])
  useEffect(load, [load])
  if (nav) return <Live openings={openings} years={years} span={span} {...nav} />

  const own = lines[0]!, opening = openings[own.key]!, index = lines.find((l) => l.key === opening.index)!
  return (
    <>
      <div className={LAYOUT}>
        <div className={SIDE}>
          <div className="flex h-7 items-center gap-2 text-sm"><span className="font-medium">{own.name}</span><span className="text-xs text-muted-foreground">비교할 지수</span><span className="font-medium">{index.name}</span></div>
          <Verdict span={span} monthly={false} name={own.name} index={index.name} ahead={opening.ahead} last={span[1]} own={whole[own.key]} other={whole[index.key]} worth={null} />
        </div>
        <div className={MAIN}>
          <div className="h-7" />
          {failed ? (
            <div role="alert" className={`flex flex-col items-center justify-center gap-3 rounded-lg border border-dashed text-sm text-muted-foreground ${PLOT}`}>
              차트를 불러오지 못했습니다.<Button variant="outline" size="sm" onClick={() => { setFailed(false); load() }}>다시 시도</Button>
            </div>
          ) : <Skeleton className={`w-full rounded-lg ${PLOT}`} />}
          <div className="h-[6.5rem]" />
        </div>
        <Numbers
          on={span[1]} caption={`${date(span[0])}부터 ${date(span[1])}까지 전략과 지수의 수익률`} columns={COLUMNS} note={NOTE} shown={opened(lines, openings)}
          rows={lines.map((line) => { const m = whole[line.key]!; return { ...line, cells: numbersOf(m.change, m.now, m.cagr, m.mdd) } })}
        />
      </div>
      <Years {...years} asOf={span[1]} own={own.key} index={opening.index} />
    </>
  )
}

// On a phone the answer comes first, then the chart it is about, then every line's numbers; beside each other on a wide screen.
const LAYOUT = "grid gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_23rem] lg:grid-rows-[auto_1fr] [&>*]:min-w-0"
const SIDE = "flex flex-col gap-4 lg:col-start-2 lg:row-start-1", MAIN = "flex scroll-mt-16 flex-col gap-4 lg:col-start-1 lg:row-span-2 lg:row-start-1"

/** Drawn at first: the strategies and the index of each. */
const opened = (lines: Line[], openings: Record<string, Opening>) => lines.filter((l) => l.kind === "strategy" || Object.values(openings).some((o) => o.index === l.key)).map((l) => l.key)

const A_DAY = /^\d{4}-\d{2}-\d{2}$/
/** The day an address or a date field means: that one, or the next day with values. */
const dayOn = (dates: string[], day: string) => { const at = dates.findIndex((d) => d >= day); return at < 0 ? dates.length - 1 : at }

function Live({ lines, dates, openings, years, span }: Pick<ExplorerProps, "openings" | "years" | "span"> & Nav) {
  const last = dates.length - 1
  const [mode, setMode] = useQueryState("view", "once"), monthly = mode === "monthly"
  const [of, setOf] = useQueryState("of", lines[0]!.key), own = lines.find((l) => l.key === of && l.kind === "strategy") ?? lines[0]!, { index: usual, made } = openings[own.key]!
  const [versus, setVersus] = useQueryState("vs", usual), [drawn, setDrawn] = useQueryState("lines", opened(lines, openings).join("."))
  const index = lines.find((l) => l.key === versus && l.kind === "index") ?? lines.find((l) => l.key === usual)!
  const shown = useMemo(() => drawn.split(".").filter((key) => lines.some((l) => l.key === key)), [drawn, lines])
  const show = (key: string, on: boolean) => setDrawn(lines.filter((l) => (l.key === key ? on : shown.includes(l.key))).map((l) => l.key).join(".") || "none")

  // The address holds the days in view: it moves the chart when a link changes it, and is written once the reader lets go.
  const timeline = useTimeline(dates), { view, at, show: go } = timeline
  const [start, setStart] = useQueryState("from", ""), [end, setEnd] = useQueryState("to", ""), written = useRef("/")
  useEffect(() => {
    if (`${start}/${end}` === written.current) return
    written.current = `${start}/${end}`
    const from = A_DAY.test(start) ? dayOn(dates, start) : 0, to = A_DAY.test(end) ? dayOn(dates, end) : last
    go(from, to > from ? to : last)
  }, [start, end, dates, last, go])
  useEffect(() => {
    const timer = setTimeout(() => {
      const [from, to] = [view.from ? dates[view.from]! : "", view.to < last ? dates[view.to]! : ""]
      if (`${from}/${to}` === written.current) return
      written.current = `${from}/${to}`
      setStart(from)
      setEnd(to)
    }, 400)
    return () => clearTimeout(timer)
  }, [view, dates, last, setStart, setEnd])

  // The first value is the day before trading began, when no money could go in.
  const from = Math.max(1, view.from)
  const paid = useMemo(() => payIns(dates, from), [dates, from]), principal = useMemo(() => worthOf(dates, from), [dates, from])
  const worth = useMemo(() => new Map(monthly ? lines.map((l) => [l.key, worthOf(dates, from, l.values)]) : []), [monthly, lines, dates, from])
  const stretches = useMemo(() => new Map(lines.map((l) => [l.key, measure(dates, l.values, view.from, view.to)])), [lines, dates, view])
  const fallen = useMemo(() => new Map(lines.map((l) => [l.key, fallsFrom(l.values, view.from)])), [lines, view.from])
  const series = useMemo<TimeSeries[]>(() => {
    const picked = lines.filter((l) => shown.includes(l.key)).map((l) => ({
      key: l.key, label: l.name, ...lookOf(l), width: l === own ? 2 as const : 1 as const,
      values: monthly ? worth.get(l.key)! : l.values,
    }))
    return monthly && picked.length ? [...picked, { key: "paid", label: "넣은 돈", ...PAID, width: 1, values: principal }] : picked
  }, [lines, shown, own, monthly, worth, principal])
  const mark = useMemo(() => ({ day: made, label: "규칙을 정한 날" }), [made])

  const leads = useMemo(() => (monthly ? payLeadByStart : leadByStart)(dates, own.values, index.values), [monthly, dates, own, index])
  const ahead = useMemo(() => aheadOf(leads), [leads])
  const held = useMemo(() => [1, 2, 3, 5].flatMap((n) => heldFor(dates, own.values, index.values, n) ?? []), [dates, own, index])
  const falls = useMemo(() => worstFalls(own.values, 4).map((f) => ({ ...f, index: (index.values[f.low]! / index.values[f.peak]! - 1) * 100 })), [own, index])
  const onStart = useCallback((day: number) => go(day, undefined, true), [go])
  const onYear = useCallback((year: string) => {
    const next = dates.findIndex((day) => day > `${year}-12-31`)
    go(Math.max(0, dayOn(dates, year) - 1), next < 0 ? undefined : next - 1)
  }, [dates, go])
  const chart = useRef<HTMLDivElement>(null)
  const reveal = useCallback(<A extends unknown[]>(run: (...args: A) => void) => (...args: A) => { run(...args); chart.current?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }) }, [])
  const showYear = useMemo(() => reveal(onYear), [reveal, onYear]), showFall = useMemo(() => reveal((a: number, b: number) => go(a, b)), [reveal, go])

  const label = monthly ? "매월 적립했을 때의 평가액" : "처음에 넣은 돈이 몇 배가 됐는지"
  const drawing = { label, series, format: monthly ? "krw" as const : "times" as const, scale: monthly ? "log" as const : "growth" as const, falls: !monthly, timeline }
  const [asTable, setAsTable] = useState(false)
  const rows = lines.map((line) => {
    if (!monthly) {
      const m = stretches.get(line.key)
      return { ...line, cells: numbersOf(at < view.from ? null : (line.values[at]! / line.values[view.from]! - 1) * 100, fallen.get(line.key)![at], m?.cagr, m?.mdd) }
    }
    const value = worth.get(line.key)![at], put = principal[at]
    return { ...line, cells: value == null || !put ? ["–", "–", "–"] : [krw(value), <Signed key="gain" value={(value / put - 1) * 100} className="font-medium" />, <Signed key="rate" value={rateOf(dates, paid.filter((p) => p.day <= at), at, value)} />] }
  })

  return (
    <>
      <div className={LAYOUT}>
        <div className={SIDE}>
          <div className="flex flex-wrap items-center gap-2">
            <SegmentedControl value={own.key} onValueChange={(key) => key && setOf(String(key))} aria-label="비교할 전략">
              {lines.filter((l) => l.kind === "strategy").map((l) => <SegmentedControlItem key={l.key} value={l.key}>{l.name}</SegmentedControlItem>)}
            </SegmentedControl>
            <span className="flex min-w-40 flex-1 items-center gap-2">
              <span aria-hidden className="shrink-0 text-xs text-muted-foreground">지수</span>
              <Pick label="비교할 지수" value={index.key} options={lines.filter((l) => l.kind === "index")} onPick={(key) => { setVersus(key); if (!shown.includes(key)) show(key, true) }} />
            </span>
          </div>
          <Verdict
            span={[dates[view.from]!, dates[view.to]!]} last={dates[last]!} monthly={monthly} name={own.name} index={index.name} ahead={ahead} own={stretches.get(own.key)} other={stretches.get(index.key)}
            worth={monthly ? [worth.get(own.key)![view.to]!, worth.get(index.key)![view.to]!] : null}
          />
        </div>

        <div ref={chart} className={MAIN}>
          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
              <StartDate dates={dates} from={view.from} onPick={onStart} />
              <SegmentedControl value={mode} onValueChange={(value) => setMode(value as string)} aria-label="투자 방식">
                <SegmentedControlItem value="once">거치식</SegmentedControlItem>
                <SegmentedControlItem value="monthly">적립식</SegmentedControlItem>
              </SegmentedControl>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <RangePicker timeline={timeline} />
              <ChartTools {...drawing} asTable={asTable} onTable={setAsTable} />
            </div>
          </div>
          {series.length === 0 ? <p className={`flex items-center justify-center rounded-lg border border-dashed text-sm text-muted-foreground ${PLOT}`}>차트에 그릴 전략이나 지수를 하나 이상 골라 주세요.</p>
            : asTable ? <ChartTable {...drawing} className={PLOT} /> : <Plot {...drawing} mark={mark} className={PLOT} />}
          <div className="flex flex-col gap-2" style={{ width: timeline.width ?? undefined }}>
            <p className="flex flex-wrap items-baseline justify-between gap-x-4 text-xs">
              <span className="font-medium">시작일에 따른 {josa(own.name, "과/와")} {index.name}의 {monthly ? "평가액 차이" : "차이(연)"}</span>
              <span className="text-muted-foreground"><span aria-hidden className="me-1 inline-block size-2 rounded-[2px] bg-up" />지수보다 {monthly ? "많음" : "높음"} <span aria-hidden className="ms-2 me-1 inline-block size-2 rounded-[2px] bg-down" />{monthly ? "적음" : "낮음"}</span>
            </p>
            <StartStrip dates={dates} leads={leads} from={view.from} onPick={onStart} unit={monthly ? "%" : "%p"} label="시작일 옮기기" />
          </div>
        </div>

        <Numbers
          on={dates[at]!} caption={`${date(dates[view.from])}부터 ${date(dates[view.to])}까지 전략과 지수의 ${monthly ? "평가액" : "수익률"}`} rows={rows} shown={shown} onShow={show}
          columns={monthly ? ["평가액", "넣은 돈 대비", "연 수익률"] : COLUMNS} note={monthly ? MONTHLY_NOTE : NOTE}
          extra={monthly ? { name: <span className="flex items-center gap-2 ps-5.5"><Swatch {...PAID} />넣은 돈</span>, cells: [krw(principal[at]), "", ""] } : undefined}
        />
      </div>

      <Years {...years} asOf={span[1]} own={own.key} index={index.key} onPick={showYear} />
      <div className="mt-12 grid gap-x-8 gap-y-12 lg:grid-cols-2 [&>*]:min-w-0">
        <HeldTable held={held} name={own.name} index={index.name} />
        <WorstFalls dates={dates} falls={falls} name={own.name} index={index.name} onPick={showFall} />
      </div>
    </>
  )
}

/** The one number: how far above or below the index, for the days in view. */
function Verdict({ span: [from, to], last, monthly, name, index, ahead, own, other, worth }: {
  span: [string, string]
  last: string
  monthly: boolean
  /** The strategy's. */
  name: string
  index: string
  ahead: Ahead
  own: Stretch | null | undefined
  other: Stretch | null | undefined
  worth: [number, number] | null
}) {
  const yearly = own?.cagr != null && other?.cagr != null
  const lead = worth ? worth[0] - worth[1] : yearly ? own.cagr! - other.cagr! : (own?.change ?? 0) - (other?.change ?? 0)
  const years = yearsBetween(from, to), above = direction(lead) === "up", does = monthly ? "적립" : "보유"
  const held = years < 1 / 12 ? `${Math.round(years * 365.25)}일` : years < 1 ? `${Math.round(years * 12)}개월` : `${years.toFixed(1)}년`
  return (
    <div className="flex flex-col gap-1" role="status">
      <p className="text-sm text-muted-foreground">{josa(name, "은/는")} {index}보다</p>
      <p className={cn("text-4xl font-bold tracking-tight tabular-nums", above ? "text-up" : "text-down")}>
        {worth ? `${krw(Math.abs(lead))} ${above ? "많음" : "적음"}` : `${yearly ? "연 " : ""}${pct(Math.abs(lead), 1, false)}p ${above ? "높음" : "낮음"}`}
      </p>
      <p className="text-xs/relaxed text-pretty text-muted-foreground">
        {date(from)}부터 {held} {does}한 결과입니다. 시작일을 하루씩 바꿔 {date(last)}까지 1년 넘게 {does}한 {num(ahead.starts)}번 중 <span className="font-medium text-foreground">{num(ahead.share)}%</span>는 {index}보다 {monthly ? "평가액이 많았습니다" : "수익률이 높았습니다"}.
      </p>
    </div>
  )
}

/** A day typed or picked. While it is typed the field keeps what is there; days without values give the next one. */
function StartDate({ dates, from, onPick }: { dates: string[]; from: number; onPick: (day: number) => void }) {
  const [draft, setDraft] = useState<string | null>(null), most = dates[dates.length - 6]!
  return (
    <label className="flex items-center gap-2 text-xs text-muted-foreground">
      시작일
      <Input
        type="date" min={dates[0]} max={most} value={draft ?? dates[from]} onBlur={() => setDraft(null)} className="w-34 text-foreground tabular-nums"
        onChange={(event) => { const day = event.target.value; setDraft(day); if (day >= dates[0]! && day <= most) onPick(dayOn(dates, day)) }}
      />
    </label>
  )
}

function Pick({ label, value, options, onPick }: { label: string; value: string; options: Line[]; onPick: (key: string) => void }) {
  return (
    <Select value={value} onValueChange={(next) => next && onPick(String(next))} items={options.map((o) => ({ value: o.key, label: o.name }))}>
      <SelectTrigger aria-label={label} className="min-w-0 flex-1 font-medium"><SelectValue /></SelectTrigger>
      <SelectContent>{options.map((o) => <SelectItem key={o.key} value={o.key}>{o.name}</SelectItem>)}</SelectContent>
    </Select>
  )
}
