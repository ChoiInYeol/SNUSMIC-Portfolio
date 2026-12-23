"use client"

import { memo } from "react"

import { HeatTable } from "@/components/charts/heat-table"
import { Swatch } from "@/components/charts/time-chart"
import { Section } from "@/components/section"
import { date } from "@/lib/format"

import { lookOf, type Line } from "./lines"

export type YearRow = Line & { years: number[]; seen: number; unseen: number; whole: number; mdd: number }

/** Every line year by year, then before and after the first day the rules had not seen. A year's name shows it in the chart. */
export const Years = memo(function Years({ names, rows, split, strategies, strategy, index, asOf, onPick }: {
  names: string[]
  rows: YearRow[]
  /** The years the rules were made on, and those after. */
  split: { seen: string; unseen: string }
  strategies: string[]
  strategy: string
  index: string
  asOf: string
  onPick?: (year: string) => void
}) {
  const own = rows.find((r) => r.key === strategy)!, other = rows.find((r) => r.key === index)!
  const values = (r: YearRow) => [...r.years, r.seen, r.unseen, r.whole, r.mdd]
  return (
    <Section id="yearly" title="연도별 수익률" description={`${names.at(-1)}년은 ${date(asOf)}까지입니다. 표본 내와 표본 외는 연평균 수익률입니다.`}>
      <HeatTable
        caption="전략과 지수의 연도별 수익률" head="연도"
        columns={[
          ...names.map((name) => ({ key: name, name: onPick ? <button type="button" onClick={() => onPick(name)} title={`${name}년을 차트에서 보기`} className="tap-area underline decoration-border underline-offset-4 hover:decoration-foreground">{name}</button> : name })),
          { key: "seen", name: "표본 내", note: split.seen, plain: true }, { key: "unseen", name: "표본 외", note: split.unseen, plain: true },
          { key: "whole", name: "전체", note: "CAGR", plain: true }, { key: "mdd", name: "MDD", plain: true },
        ]}
        lines={rows.map((r) => ({
          key: r.key, values: values(r), strong: r === own, phone: r === own || r === other,
          name: <span className="inline-flex items-center gap-2"><span className="max-md:hidden"><Swatch {...lookOf(r, strategies)} /></span>{r.name}</span>,
        }))}
        gap={{ name: `${own.name} − ${other.name}`, values: values(own).map((v, i, all) => (i === all.length - 1 ? null : v - values(other)[i]!)) }}
      />
    </Section>
  )
})
