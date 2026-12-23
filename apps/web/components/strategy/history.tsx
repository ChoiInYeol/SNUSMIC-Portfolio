"use client"

import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { memo } from "react"

import { reachOf, Spread } from "@/components/charts/spread"
import { Section } from "@/components/section"
import type { Fall, Held } from "@/lib/performance"
import { date, num, pct } from "@/lib/format"

export const HeldTable = memo(function HeldTable({ held, name, index }: { held: Held[]; name: string; index: string }) {
  const reach = reachOf(held.flatMap((h) => [h.low, h.high]))
  return (
    <Section id="held" title="보유 기간별 승률" description={`아무 날에나 시작해 그 기간만큼 보유했을 때 ${name} 전략이 ${index}보다 앞선 비율입니다.`} className="mt-0">
      <div className="rounded-xl border">
        <Table>
          <TableCaption className="sr-only">보유 기간별로 {index}보다 앞선 비율과 연 초과수익</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">보유 기간</TableHead>
              <TableHead scope="col" className="text-right">승률</TableHead>
              <TableHead scope="col" className="w-2/5">연 초과수익</TableHead>
              <TableHead scope="col" className="hidden text-right sm:table-cell">중앙값</TableHead>
              <TableHead scope="col" className="text-right">독립 구간</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {held.map((h) => (
              <TableRow key={h.years}>
                <th scope="row" className="p-2 text-left font-normal whitespace-nowrap">{h.years}년</th>
                <TableCell className="text-right text-sm font-semibold">{num(h.ahead)}%</TableCell>
                <TableCell><span className="sr-only">{pct(h.low)}p에서 {pct(h.high)}p</span><Spread low={h.low} mid={h.mid} high={h.high} reach={reach} /></TableCell>
                <TableCell className="hidden text-right sm:table-cell">{pct(h.mid)}p</TableCell>
                <TableCell className="text-right text-muted-foreground">{h.apart}개</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <p className="mt-2 text-xs/relaxed break-keep text-muted-foreground">막대는 가운데 80%, 점은 중앙값입니다. 하루 차이로 시작한 구간은 거의 같은 결과라, 서로 겹치지 않는 독립 구간의 수만큼만 근거가 됩니다.</p>
    </Section>
  )
})

export const WorstFalls = memo(function WorstFalls({ dates, falls, index, onPick }: {
  dates: string[]
  falls: (Fall & { index: number })[]
  index: string
  onPick: (from: number, to: number) => void
}) {
  return (
    <Section id="falls" title="큰 하락" description={`고점에서 가장 많이 내린 네 번입니다. 지수는 같은 날 사이의 ${index} 등락률입니다.`} className="mt-0">
      <div className="rounded-xl border">
        <Table>
          <TableCaption className="sr-only">가장 큰 하락과 회복까지 걸린 날</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">고점과 저점</TableHead>
              <TableHead scope="col" className="text-right">낙폭</TableHead>
              <TableHead scope="col" className="text-right">지수</TableHead>
              <TableHead scope="col" className="text-right">고점 회복</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {falls.map((f) => {
              const days = Math.round((Date.parse(dates[f.back ?? dates.length - 1]!) - Date.parse(dates[f.peak]!)) / 86_400_000)
              return (
                <TableRow key={f.peak}>
                  <th scope="row" className="p-2 text-left font-normal">
                    <button type="button" onClick={() => onPick(f.peak, f.back ?? dates.length - 1)} title="차트에서 보기" className="tap-area text-left underline decoration-border underline-offset-4 hover:decoration-foreground">{date(dates[f.peak])} ~ {date(dates[f.low])}</button>
                  </th>
                  <TableCell className="text-right text-sm font-semibold">{pct(f.depth)}</TableCell>
                  <TableCell className="text-right">{pct(f.index)}</TableCell>
                  <TableCell className="text-right">{f.back === null ? <span className="font-medium">{num(days)}일째 미회복</span> : `${num(days)}일`}</TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </div>
    </Section>
  )
})
