"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { cn } from "@workspace/ui/lib/utils"
import { useState } from "react"

import { date, num, pct } from "@/lib/format"
import { tint } from "@/lib/lab"
import { surface, type Layer } from "@/lib/overfit"
import type { OverfitRule } from "@/lib/schemas"

const LAYERS: { key: Layer; label: string; text: string }[] = [
  { key: "base", label: "연복리", text: "두 값만 바꾸고 나머지는 지금 값 그대로 둔 연복리" },
  { key: "median", label: "중앙값", text: "나머지 값을 전부 바꿔 본 연복리의 중앙값" },
  { key: "beat", label: "이긴 비율", text: "나머지 값을 전부 바꿨을 때 지수를 이긴 비율" },
  { key: "mdd", label: "최대 낙폭", text: "두 값만 바꾸고 나머지는 지금 값 그대로 둔 최대 낙폭" },
]

function shade(layer: Layer, value: number, index: number): string {
  if (layer === "beat") return tint((value - 50) / 2.5)
  if (layer === "mdd") return `color-mix(in oklch, var(--foreground) ${Math.round(Math.min(1, Math.max(0, (-value - 25) / 60)) * 35)}%, transparent)`
  return tint(value - index)
}

function Pick({ label, value, options, onChange }: { label: string; value: string; options: { value: string; label: string }[]; onChange: (v: string) => void }) {
  return (
    <div className="flex min-w-0 items-center gap-2 text-xs">
      <span className="shrink-0 text-muted-foreground">{label}</span>
      <Select value={value} onValueChange={(v) => v && onChange(String(v))} items={options}>
        <SelectTrigger aria-label={label} className="min-w-28"><SelectValue /></SelectTrigger>
        <SelectContent>
          {options.map((o) => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}
        </SelectContent>
      </Select>
    </div>
  )
}

/** Two settings at a time as terrain: a plateau is one broad patch of red, a lucky value a lone cell. */
export function SurfaceMap({ rules }: { rules: OverfitRule[] }) {
  const [key, setKey] = useState((rules.find((r) => r.axes.some((a) => a.key === "hold")) ?? rules[0]!).key) // the clearest example of a lone ridge
  const [sides, setSides] = useState<[string, string]>(["hold", "slots"])
  const [layer, setLayer] = useState<Layer>("base")
  const rule = rules.find((r) => r.key === key)!
  const find = (k: string) => rule.axes.findIndex((a) => a.key === k)
  const down = Math.max(0, find(sides[0]))
  const across = find(sides[1]) >= 0 && find(sides[1]) !== down ? find(sides[1]) : down === 0 ? 1 : 0
  const x = rule.axes[across]!, y = rule.axes[down]!
  const cells = surface(rule, across, down, layer)
  const flat = cells.flat()
  const top = layer === "mdd" ? null : Math.max(...flat)
  const options = rule.axes.map((a) => ({ value: a.key, label: a.name }))
  const winners = flat.filter((v) => (layer === "beat" ? v > 50 : v > rule.index_cagr)).length

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
        <Pick label="규칙" value={key} onChange={setKey} options={rules.map((r) => ({ value: r.key, label: r.name }))} />
        <Pick label="세로" value={y.key} onChange={(v) => setSides([v, v === x.key ? y.key : x.key])} options={options} />
        <Pick label="가로" value={x.key} onChange={(v) => setSides([v === y.key ? x.key : y.key, v])} options={options} />
        <SegmentedControl aria-label="칸에 넣을 값" value={layer} onValueChange={(v) => v && setLayer(v as Layer)} className="sm:ml-auto">
          {LAYERS.map((l) => <SegmentedControlItem key={l.key} value={l.key}>{l.label}</SegmentedControlItem>)}
        </SegmentedControl>
      </div>
      <div className="rounded-xl border bg-card p-3 sm:p-5">
        <p className="mb-3 text-center text-xs font-medium">{x.name}</p>
        <div className="relative overflow-x-auto p-0.5">
          <table className="w-full table-fixed border-separate border-spacing-0.5 text-xs tabular-nums" style={{ minWidth: `${5 + 3.25 * x.values.length}rem` }}>
            <caption className="sr-only">{rule.name}: {y.name}와 {x.name}에 따른 {LAYERS.find((l) => l.key === layer)!.text}</caption>
            <thead>
              <tr>
                <th scope="col" className="w-20 pr-2 text-right align-bottom font-medium">{y.name}</th>
                {x.values.map((v, i) => <th key={v} scope="col" className={cn("pb-1 text-center font-normal text-muted-foreground", i === x.used && "font-semibold text-foreground")}>{v}</th>)}
              </tr>
            </thead>
            <tbody>
              {cells.map((row, j) => (
                <tr key={y.values[j]}>
                  <th scope="row" className={cn("pr-2 text-right font-normal text-muted-foreground", j === y.used && "font-semibold text-foreground")}>{y.values[j]}</th>
                  {row.map((v, i) => {
                    const used = i === x.used && j === y.used
                    return (
                      <td key={i} className={cn("h-11 rounded-sm text-center", v === top && "font-bold", used && "outline-2 outline-foreground")} style={{ background: shade(layer, v, rule.index_cagr) }}>
                        {layer === "beat" ? `${num(v)}%` : pct(v, 0)}
                        {used && <span className="sr-only"> 지금 값</span>}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs/relaxed break-keep text-pretty text-muted-foreground">
          {LAYERS.find((l) => l.key === layer)!.text}. 테두리가 지금 쓰는 값{top !== null && ", 굵은 글씨가 가장 높은 칸"}입니다.{" "}
          {layer === "mdd" ? "어두울수록 깊이 떨어졌습니다."
            : layer === "beat" ? `붉은 칸은 절반 넘게 이긴 곳으로 ${flat.length}칸 중 ${winners}칸입니다.`
              : `붉은 칸은 ${rule.index}(${pct(rule.index_cagr)})보다 높은 곳으로 ${flat.length}칸 중 ${winners}칸입니다.`}
        </p>
      </div>
      <p className="text-xs text-muted-foreground tabular-nums">{date(rule.start)} ~ {date(rule.end)}, 조합 {num(rule.settings)}가지. 가장 높은 조합 {pct(rule.best)}, 중앙값 {pct(rule.median)}.</p>
    </div>
  )
}
