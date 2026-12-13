"use client"

import { IconExternalLink, IconRotate } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Toggle } from "@workspace/ui/components/toggle"
import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"
import { useEffect, useMemo, useRef, useState } from "react"

import { Signed } from "@/components/signed"
import { date, textUrl } from "@/lib/format"
import { loadReports } from "@/lib/report-rows"
import type { Bucket, Report } from "@/lib/schemas"

type WallReport = Report & { date: string }

/** The wall's squares: modern buy reports with a date, from the report list the browser loads once. */
function wallRows(rows: Report[], club?: string): WallReport[] {
  return rows.filter((r): r is WallReport => r.modern && r.stance === "buy" && r.date !== null && (!club || r.club === club))
}

const ORDER: Bucket[] = ["Wrecked", "Drawdown", "Positive", "Winner", "Double", "Multibagger", "Tenbagger", "No quote"]
const LABEL: Record<Bucket, string> = {
  Wrecked: "급락", Drawdown: "조정", Positive: "상승", Winner: "순항", Double: "더블",
  Multibagger: "멀티배거", Tenbagger: "텐배거", "No quote": "시세 없음",
}
const RANGE: Record<Bucket, string> = {
  Wrecked: "−30% 이하", Drawdown: "−30% ~ 0", Positive: "0 ~ +30%", Winner: "+30% 이상", Double: "+100% 이상",
  Multibagger: "+300% 이상", Tenbagger: "+900% 이상", "No quote": "시세 확인 불가",
}
const FILL: Record<Bucket, string> = {
  Wrecked: "bg-verdict-wrecked", Drawdown: "bg-verdict-drawdown", Positive: "bg-verdict-positive",
  Winner: "bg-verdict-winner", Double: "bg-verdict-double", Multibagger: "verdict-gold",
  Tenbagger: "verdict-shine", "No quote": "bg-verdict-none",
}

type Basis = "current" | "peak"

/**
 * One square per buy report, laid out by publication year like a life calendar. Colour is the outcome
 * (current return, or the 24-month peak). Legend and club chips filter by fading the rest; a cell opens
 * its summary below the wall. The grid is one tab stop: arrow keys move between reports.
 */
export function VerdictWall({ club, clubs }: { club?: string; clubs: { key: string; label: string }[] }) {
  const [reports, setReports] = useState<WallReport[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [basis, setBasis] = useState<Basis>("current")
  const [buckets, setBuckets] = useState<Set<Bucket>>(new Set())
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [active, setActive] = useState(0)
  const [selected, setSelected] = useState<WallReport | null>(null)
  const cells = useRef<(HTMLButtonElement | null)[]>([])

  // The squares are drawn in the browser: inlining ~1,000 of them made every page carrying the wall ~500 KB.
  useEffect(() => {
    let live = true
    loadReports().then((rows) => live && setReports(wallRows(rows, club)), () => live && setFailed(true))
    return () => { live = false }
  }, [club])

  const ordered = useMemo(() => [...(reports ?? [])].sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id)), [reports])
  const years = useMemo(() => {
    const out: { year: string; start: number; items: WallReport[] }[] = []
    ordered.forEach((r, i) => {
      const year = r.date.slice(0, 4)
      if (out.at(-1)?.year !== year) out.push({ year, start: i, items: [] })
      out.at(-1)!.items.push(r)
    })
    return out
  }, [ordered])
  const bucketOf = (r: WallReport) => (basis === "peak" ? r.bucket_peak : r.bucket)
  const counts = useMemo(() => {
    const m = new Map<Bucket, number>()
    for (const r of reports ?? []) m.set(basis === "peak" ? r.bucket_peak : r.bucket, (m.get(basis === "peak" ? r.bucket_peak : r.bucket) ?? 0) + 1)
    return m
  }, [reports, basis])
  const shown = (r: WallReport) => (buckets.size === 0 || buckets.has(bucketOf(r))) && (picked.size === 0 || picked.has(r.club))
  const matched = ordered.filter(shown).length
  const filtering = buckets.size > 0 || picked.size > 0
  const clubLabel = (key: string) => clubs.find((c) => c.key === key)?.label ?? key

  const toggle = <T,>(set: Set<T>, value: T) => {
    const next = new Set(set)
    if (next.has(value)) next.delete(value)
    else next.add(value)
    return next
  }

  const move = (to: number) => {
    const i = Math.max(0, Math.min(ordered.length - 1, to))
    setActive(i)
    cells.current[i]?.focus()
  }
  const onKeyDown = (e: React.KeyboardEvent, i: number) => {
    const year = years.findIndex((y) => i >= y.start && i < y.start + y.items.length)
    const offset = i - (years[year]?.start ?? 0)
    const jump = (to: number) => {
      const target = years[to]
      if (target) move(target.start + Math.min(offset, target.items.length - 1))
    }
    const keys: Record<string, () => void> = {
      ArrowRight: () => move(i + 1), ArrowLeft: () => move(i - 1),
      ArrowDown: () => jump(year + 1), ArrowUp: () => jump(year - 1),
      Home: () => move(0), End: () => move(ordered.length - 1),
    }
    const run = keys[e.key]
    if (run) {
      e.preventDefault()
      run()
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div className="flex flex-col gap-1.5">
          <span id="wall-basis" className="text-xs text-muted-foreground">기준</span>
          <SegmentedControl aria-labelledby="wall-basis" value={basis} onValueChange={(v) => v && setBasis(v as Basis)}>
            <SegmentedControlItem value="current">현재 수익률</SegmentedControlItem>
            <SegmentedControlItem value="peak">24개월 최고</SegmentedControlItem>
          </SegmentedControl>
        </div>
        <ul className="flex flex-wrap gap-1" aria-label="등급 범례. 누르면 그 등급만 남깁니다">
          {ORDER.map((b) => (
            <li key={b}>
              <Toggle
                size="sm"
                pressed={buckets.has(b)}
                onPressedChange={() => setBuckets((s) => toggle(s, b))}
                title={RANGE[b]}
                className={cn(buckets.size > 0 && !buckets.has(b) && "opacity-50")}
              >
                <span aria-hidden className={cn("size-2.5 rounded-[2px]", FILL[b])} />
                {LABEL[b]}
                {reports && <span className="text-muted-foreground tabular-nums">{counts.get(b) ?? 0}</span>}
              </Toggle>
            </li>
          ))}
        </ul>
      </div>

      <div className="flex flex-wrap items-center gap-1 border-y py-2" role="group" aria-label="학회 필터">
        {clubs.length > 1 && clubs.map((c) => (
          <Toggle key={c.key} size="sm" variant="outline" pressed={picked.has(c.key)} onPressedChange={() => setPicked((s) => toggle(s, c.key))}>
            {c.label}
          </Toggle>
        ))}
        <span className="ms-auto text-xs text-muted-foreground tabular-nums" role="status">
          {failed ? "격자를 불러오지 못했습니다" : !reports ? "격자 불러오는 중"
            : filtering ? `${matched.toLocaleString()} / ${ordered.length.toLocaleString()}건` : `${ordered.length.toLocaleString()}건`}
        </span>
        {filtering && (
          <Button variant="ghost" size="sm" onClick={() => { setBuckets(new Set()); setPicked(new Set()) }}>
            <IconRotate className="size-4" aria-hidden />
            전체
          </Button>
        )}
      </div>

      <div role="grid" aria-busy={!reports} aria-label={`리포트 ${ordered.length}건을 발간 순서대로 놓은 성적 격자. 화살표로 이동합니다`} className="flex min-h-40 flex-col gap-2">
        {years.map((y) => (
          <div key={y.year} role="row" className="grid grid-cols-[3rem_1fr] items-start gap-3">
            <div role="rowheader" className="pt-0.5 text-xs font-medium text-muted-foreground tabular-nums">
              {y.year}
              <span className="block text-[0.65rem] font-normal">{y.items.length}건</span>
            </div>
            <div className="flex flex-wrap gap-[3px]">
              {y.items.map((r, k) => {
                const i = y.start + k
                const b = bucketOf(r)
                return (
                  <button
                    key={r.id}
                    ref={(el) => { cells.current[i] = el }}
                    type="button"
                    role="gridcell"
                    tabIndex={i === active ? 0 : -1}
                    aria-label={`${r.name} ${date(r.date)} ${clubLabel(r.club)}, ${LABEL[b]}`}
                    aria-selected={selected?.id === r.id}
                    onKeyDown={(e) => onKeyDown(e, i)}
                    onFocus={() => setActive(i)}
                    onClick={() => setSelected(r)}
                    title={`${r.name} · ${LABEL[b]}`}
                    className={cn(
                      "size-3.5 rounded-[3px] outline-none transition-opacity focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 focus-visible:ring-offset-background sm:size-4",
                      FILL[b],
                      !shown(r) && "opacity-15",
                      selected?.id === r.id && "ring-2 ring-foreground ring-offset-1 ring-offset-background",
                    )}
                  />
                )
              })}
            </div>
          </div>
        ))}
      </div>

      <div aria-live="polite" className="min-h-24 rounded-xl border p-4 text-sm">
        {selected ? (
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="flex flex-col gap-1">
              <p className="font-semibold">
                {selected.name} <span className="text-xs font-normal text-muted-foreground">{selected.ticker}</span>
              </p>
              <p className="text-xs text-muted-foreground">
                <Link href={`/clubs/${selected.club}`} className="underline underline-offset-4 hover:text-foreground">{clubLabel(selected.club)}</Link>
                {" · "}{date(selected.date)} 발간{selected.target_hit && " · 목표가 도달"}
              </p>
            </div>
            <dl className="grid grid-cols-2 gap-x-6 gap-y-1">
              <dt className="text-xs text-muted-foreground">현재 수익률</dt>
              <dd className="text-right"><Signed value={selected.return_pct} /></dd>
              <dt className="text-xs text-muted-foreground">24개월 최고</dt>
              <dd className="text-right"><Signed value={selected.peak_pct} /></dd>
            </dl>
            <div className="flex gap-3 text-xs">
              {selected.pdf_url && (
                <a href={selected.pdf_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 underline underline-offset-4">
                  원문 <IconExternalLink className="size-4" aria-hidden />
                </a>
              )}
              <a href={textUrl(selected.text_path)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 underline underline-offset-4">
                전사본 <IconExternalLink className="size-4" aria-hidden />
              </a>
            </div>
          </div>
        ) : (
          <p className="text-muted-foreground">칸을 누르면 그 리포트의 성적이 여기에 나옵니다.</p>
        )}
      </div>
    </div>
  )
}
