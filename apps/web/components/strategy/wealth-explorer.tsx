"use client"

import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { Toggle } from "@workspace/ui/components/toggle"
import { useState } from "react"

import { LineChart, type LineSeries } from "@/components/charts/line-chart"
import { Signed } from "@/components/signed"
import { date, krw } from "@/lib/format"

type Line = { key: string; label: string; values: number[] }

const SLOTS = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)"] as const
// Benchmarks are reference lines: one recessive ink, told apart by dash pattern, legend and tooltip.
const BENCH_INK = "var(--muted-foreground)"
const DASHES = ["", "7 3", "2 3", "10 3 2 3", "4 2 1 2"] as const  // "" draws a solid line

function Swatch({ color, dash = "" }: { color: string; dash?: string }) {
  return (
    <svg aria-hidden width="16" height="4" className="shrink-0">
      <line x1="0" y1="2" x2="16" y2="2" stroke={color} strokeWidth="2" strokeDasharray={dash || undefined} />
    </svg>
  )
}

export function WealthExplorer({ dates, contributed, benchmarks, strategies, families, initial }: {
  dates: string[]
  contributed: number[]
  benchmarks: Line[]
  strategies: (Line & { family: string })[]
  families: string[]
  initial: string[]
}) {
  // A picked strategy keeps the color slot it got when picked, so picking another never repaints it.
  const [slots, setSlots] = useState<(string | null)[]>(() => SLOTS.map((_, i) => initial[i] ?? null))
  const [benchOn, setBenchOn] = useState<Set<string>>(() => new Set(benchmarks.map((b) => b.key)))
  const full = slots.every(Boolean)

  const pick = (key: string) =>
    setSlots((current) => {
      const at = current.indexOf(key)
      if (at >= 0) return current.map((k, i) => (i === at ? null : k))
      const free = current.indexOf(null)
      return free < 0 ? current : current.map((k, i) => (i === free ? key : k))
    })
  const flip = (key: string) =>
    setBenchOn((current) => {
      const next = new Set(current)
      if (!next.delete(key)) next.add(key)
      return next
    })

  const picked = slots.flatMap((key, i) => {
    const s = strategies.find((x) => x.key === key)
    return s ? [{ ...s, color: SLOTS[i] ?? SLOTS[0] }] : []
  })
  const benchLines = benchmarks.flatMap((b, i) => (benchOn.has(b.key) ? [{ ...b, dash: DASHES[i] ?? "" }] : []))
  const series: LineSeries[] = [
    ...picked.map((s) => ({ key: s.key, label: s.label, color: s.color, values: s.values, emphasis: true })),
    ...benchLines.map((b) => ({ key: b.key, label: `${b.label} 적립`, color: BENCH_INK, values: b.values, dash: b.dash })),
    { key: "contributed", label: "넣은 돈", color: "var(--chart-muted)", values: contributed, dash: "1 3" },
  ]
  const invested = contributed.at(-1) ?? 0
  const finals = [...picked.map((s) => ({ ...s, kind: "전략" })), ...benchLines.map((b) => ({ ...b, label: `${b.label} 적립`, kind: "지수" }))]
    .map((l) => ({ key: l.key, label: l.label, kind: l.kind, value: l.values.at(-1) ?? 0 }))
    .sort((a, b) => b.value - a.value)

  return (
    <div className="flex flex-col gap-4">
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-xs text-muted-foreground">지수 적립식</legend>
        <div className="flex flex-wrap gap-1.5">
          {benchmarks.map((b, i) => (
            <Toggle key={b.key} size="sm" variant="outline" pressed={benchOn.has(b.key)} onPressedChange={() => flip(b.key)}>
              <Swatch color={BENCH_INK} dash={DASHES[i] ?? ""} />
              {b.label}
            </Toggle>
          ))}
        </div>
      </fieldset>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-xs text-muted-foreground">
          전략 <span className="tabular-nums">{picked.length}/{SLOTS.length}</span>
          {full && <span role="status"> · 다섯 개까지 겹쳐 볼 수 있습니다. 하나를 끄면 다른 전략을 켤 수 있습니다.</span>}
        </legend>
        <div className="flex flex-col gap-2">
          {families.map((family) => {
            const members = strategies.filter((s) => s.family === family)
            if (members.length === 0) return null
            return (
              <div key={family} className="flex flex-wrap items-center gap-1.5">
                <span className="w-full text-[0.7rem] text-muted-foreground sm:w-24 sm:shrink-0">{family}</span>
                {members.map((s) => {
                  const slot = slots.indexOf(s.key)
                  return (
                    <Toggle key={s.key} size="sm" variant="outline" pressed={slot >= 0} disabled={slot < 0 && full} onPressedChange={() => pick(s.key)}>
                      {slot >= 0 && <span aria-hidden className="size-2 rounded-full" style={{ background: SLOTS[slot] ?? SLOTS[0] }} />}
                      {s.label}
                    </Toggle>
                  )
                })}
              </div>
            )
          })}
        </div>
      </fieldset>
      <div className="rounded-xl border p-4">
        <LineChart dates={dates} series={series} unit="krw" label="전략과 지수 적립식의 평가액" />
      </div>
      {finals.length === 0 ? (
        <p className="rounded-xl border p-4 text-sm text-muted-foreground">켜진 전략이나 지수가 없습니다. 위에서 하나 이상 켜 주세요.</p>
      ) : (
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">켜진 전략과 지수 적립식의 최종 평가액, 높은 순</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">{date(dates.at(-1))} 기준</TableHead>
                <TableHead scope="col">구분</TableHead>
                <TableHead scope="col" className="text-right">평가액</TableHead>
                <TableHead scope="col" className="text-right">넣은 돈 대비</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {finals.map((r) => (
                <TableRow key={r.key}>
                  <th scope="row" className="p-2 text-left font-medium">{r.label}</th>
                  <TableCell className="text-muted-foreground">{r.kind}</TableCell>
                  <TableCell className="text-right tabular-nums">{krw(r.value)}</TableCell>
                  <TableCell className="text-right"><Signed value={invested ? (r.value / invested - 1) * 100 : null} /></TableCell>
                </TableRow>
              ))}
              <TableRow>
                <th scope="row" className="p-2 text-left font-normal text-muted-foreground">넣은 돈</th>
                <TableCell />
                <TableCell className="text-right text-muted-foreground tabular-nums">{krw(invested)}</TableCell>
                <TableCell />
              </TableRow>
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  )
}
