"use client"

import { IconX } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { cn } from "@workspace/ui/lib/utils"
import { useMemo } from "react"

import { STANCE } from "@/components/report-cells"
import { setQuery, useQueryText } from "@/lib/query"
import { FILTER_KEYS, industryKey, NO_INDUSTRY, readFilters, type FilterKey, type Filters } from "@/lib/report-filter"
import type { Industries } from "@/lib/report-industries"
import type { Report } from "@/lib/schemas"
import { RESULTS } from "@/lib/wall"

export type Option = { value: string; label: string }
type Choice = Option[] | { label: string; options: Option[] }[]
const REST = "*"

/** The filters in the address. Any change goes back to the table's first page. */
export function useFilters(): [Filters, (patch: Partial<Record<FilterKey, string | null>>) => void] {
  const text = useQueryText()
  return [useMemo(() => readFilters(new URLSearchParams(text)), [text]), patchFilters]
}
const patchFilters = (patch: Partial<Record<FilterKey, string | null>>) => setQuery({ ...patch, page: null })

/** A filter that shows its own name while it filters nothing: "학회", then "SMIC". `rest` is the choice that clears it. */
export function FilterSelect({ label, rest = "전체", value, options, onChange, disabled, className }: {
  label: string; rest?: string; value: string | undefined; options: Choice; onChange: (value: string | null) => void; disabled?: boolean; className?: string
}) {
  const groups = options.length && "options" in options[0]! ? (options as { label: string; options: Option[] }[]) : [{ label: "", options: options as Option[] }]
  const items = [{ value: REST, label }, ...groups.flatMap((g) => g.options)]
  return (
    <Select value={value ?? REST} disabled={disabled} items={items} onValueChange={(next) => onChange(!next || next === REST ? null : String(next))}>
      <SelectTrigger aria-label={label} className={cn("h-8 max-w-44 md:h-7", value && "border-foreground/40 font-medium", className)}><SelectValue /></SelectTrigger>
      <SelectContent align="start" alignItemWithTrigger={false} className="max-h-80 w-auto">
        <SelectItem value={REST}>{rest}</SelectItem>
        {groups.map((g) => (
          <SelectGroup key={g.label} className="p-0">
            {g.label && <SelectLabel>{g.label}</SelectLabel>}
            {g.options.map((o) => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}
          </SelectGroup>
        ))}
      </SelectContent>
    </Select>
  )
}

export const HIT: Option[] = [{ value: "yes", label: "목표가 도달" }, { value: "no", label: "목표가 미도달" }]
export const MARKETS: Option[] = [{ value: "KR", label: "국내" }, { value: "US", label: "미국" }]
export const STANCES: Option[] = (Object.entries(STANCE) as [Report["stance"], string][]).map(([value, label]) => ({ value, label }))
const PERIODS: Option[] = [{ value: "all", label: "전체 기간" }, { value: "archive", label: "2019년 7월 이전" }]
/** The years there are reports of, newest first, then what lies outside the scoring. */
export const periodOptions = (rows: Report[] | null): Option[] => [
  ...[...new Set((rows ?? []).filter((r) => r.modern && r.date).map((r) => r.date!.slice(0, 4)))].sort().reverse().map((year) => ({ value: year, label: `${year}년` })),
  ...PERIODS,
]
/** One result at a time; the wall's legend can hold several, which then stand here as one. */
export const resultOptions = (value: string | undefined): Option[] => [
  ...(value?.includes(".") ? [{ value, label: resultLabel(value) }] : []),
  ...RESULTS.map((r) => ({ value: r.slug, label: r.label })),
]
export const industryOptions = (industries: Industries) => [
  ...industries.map((m) => ({ label: m.market === "KR" ? "국내" : "미국", options: m.names.map((name) => ({ value: industryKey(m.market, name), label: name })) })),
  { label: "그 밖", options: [{ value: NO_INDUSTRY, label: "업종 미분류" }] },
]

const resultLabel = (value: string) => RESULTS.filter((r) => value.split(".").includes(r.slug)).map((r) => r.label).join(", ")

/** Every filter in force, each removable. Nothing at all when there is none. */
export function FilterChips({ filters, only = FILTER_KEYS, clubOf, onChange, className }: {
  filters: Filters; only?: readonly FilterKey[]; clubOf: (key: string) => string; onChange: (patch: Partial<Record<FilterKey, string | null>>) => void; className?: string
}) {
  const name: Record<FilterKey, (value: string) => string> = {
    club: clubOf,
    industry: (value) => (value === NO_INDUSTRY ? "업종 미분류" : value.slice(value.indexOf(":") + 1)),
    market: (value) => MARKETS.find((m) => m.value === value)?.label ?? value,
    now: (value) => `${resultLabel(value)} (현재)`,
    peak: (value) => `${resultLabel(value)} (24개월 최고)`,
    hit: (value) => HIT.find((h) => h.value === value)?.label ?? value,
    stance: (value) => STANCES.find((s) => s.value === value)?.label ?? value,
    period: (value) => PERIODS.find((p) => p.value === value)?.label ?? `${value}년`,
    q: (value) => `"${value}"`,
  }
  const active = only.filter((key) => filters[key])
  if (!active.length) return null
  return (
    <ul aria-label="적용한 필터" className={cn("flex flex-wrap items-center gap-1.5", className)}>
      {active.map((key) => (
        <li key={key} className="shrink-0">
          <Button variant="secondary" size="sm" className="h-7 max-w-64 rounded-full ps-2.5 pe-2" aria-label={`${name[key](filters[key]!)} 필터 해제`} onClick={() => onChange({ [key]: null })}>
            <span className="truncate">{name[key](filters[key]!)}</span><IconX aria-hidden />
          </Button>
        </li>
      ))}
      {active.length > 1 && <li className="shrink-0"><Button variant="ghost" size="sm" className="h-7" onClick={() => onChange(Object.fromEntries(active.map((key) => [key, null])))}>모두 해제</Button></li>}
    </ul>
  )
}
