"use client"

import { memo } from "react"

import { HeatTable } from "@/components/charts/heat-table"
import { Swatch } from "@/components/charts/time-chart"
import { Section } from "@/components/section"
import { josa } from "@/lib/josa"

import { lookOf, type Line } from "./lines"

export type YearRow = Line & { years: number[]; whole: number; mdd: number }

/** Every line year by year. A year's name shows it in the chart. */
export const Years = memo(function Years({ names, rows, own: key, index, asOf, onPick }: {
  names: string[]
  /** The strategies first. */
  rows: YearRow[]
  /** The strategy and the index of the last line, which is the one less the other. */
  own: string
  index: string
  asOf: string
  onPick?: (year: string) => void
}) {
  const own = rows.find((r) => r.key === key)!, other = rows.find((r) => r.key === index)!
  const values = (r: YearRow) => [...r.years, r.whole, r.mdd]
  return (
    <Section id="yearly" title="연도별 수익률" description={`${names.at(-1)}년은 ${Number(asOf.slice(5, 7))}월 ${Number(asOf.slice(8))}일까지입니다.${onPick ? " 연도를 누르면 차트에 그 해가 나옵니다." : ""}`}>
      <HeatTable
        caption="전략과 지수의 연도별 수익률" head="연도"
        columns={[
          ...names.map((name) => ({ key: name, name: onPick ? <button type="button" onClick={() => onPick(name)} title={`${name}년을 차트에서 보기`} className="tap-area underline decoration-border underline-offset-4 hover:decoration-foreground">{name}</button> : name })),
          { key: "whole", name: "전체", note: "CAGR", plain: true }, { key: "mdd", name: "MDD", plain: true },
        ]}
        lines={rows.map((r) => ({
          key: r.key, values: values(r), strong: r.kind === "strategy", phone: r.kind === "strategy" || r === other,
          name: <span className="inline-flex items-center gap-2"><span className="max-md:hidden"><Swatch {...lookOf(r)} /></span>{r.name}</span>,
        }))}
        gap={{ name: `${josa(own.name, "과/와")} ${other.name}의 차이`, values: values(own).map((v, i, all) => (i === all.length - 1 ? null : v - values(other)[i]!)) }}
      />
    </Section>
  )
})
