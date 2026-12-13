"use client"

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { useState } from "react"

import { LineChart } from "@/components/charts/line-chart"

export function NavCompare({ dates, nav, strategies, headline, initial }: {
  dates: string[]
  nav: Record<string, number[]>
  strategies: { key: string; name: string }[]
  headline: string
  initial: string
}) {
  const [other, setOther] = useState(initial)
  const name = (key: string) => strategies.find((s) => s.key === key)?.name ?? key
  const series = [
    { key: headline, label: name(headline), color: "var(--chart-1)", values: nav[headline] ?? [], emphasis: true },
    ...(other !== headline ? [{ key: other, label: name(other), color: "var(--chart-3)", values: nav[other] ?? [] }] : []),
  ]
  const choices = strategies.filter((s) => s.key !== headline)
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-1.5">
        <span id="nav-compare-label" className="text-xs text-muted-foreground">비교할 전략</span>
        <Select value={other} onValueChange={(v) => v && setOther(v)} items={choices.map((s) => ({ value: s.key, label: s.name }))}>
          <SelectTrigger aria-labelledby="nav-compare-label" className="min-w-56">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {choices.map((s) => <SelectItem key={s.key} value={s.key}>{s.name}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>
      <LineChart dates={dates} series={series} unit="growth" label="1원을 넣었을 때의 평가액 (주간)" />
    </div>
  )
}
