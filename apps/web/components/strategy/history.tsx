"use client"

import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { memo } from "react"

import { reachOf, Spread } from "@/components/charts/spread"
import { Section } from "@/components/section"
import { date, num, pct } from "@/lib/format"
import { josa } from "@/lib/josa"
import type { Fall, Held } from "@/lib/performance"

export const HeldTable = memo(function HeldTable({ held, name, index }: { held: Held[]; name: string; index: string }) {
  const reach = reachOf(held.flatMap((h) => [h.low, h.high])), short = held[0], long = held.at(-1)
  return (
    <Section id="held" title="보유 기간별 결과" description={`아무 날에나 시작해 그 기간만큼 ${josa(name, "을/를")} 따랐을 때 수익률이 ${index}보다 높았던 비율과 그 차이입니다.`} className="mt-0">
      <div className="rounded-xl border">
        <Table>
          <TableCaption className="sr-only">보유 기간별로 수익률이 {index}보다 높았던 비율과 그 차이</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">보유 기간</TableHead>
              <TableHead scope="col" className="text-right">지수보다 높음</TableHead>
              <TableHead scope="col" className="w-2/5 ps-4">지수와의 차이(연)</TableHead>
              <TableHead scope="col" className="hidden text-right sm:table-cell">가운데 값</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {held.map((h) => (
              <TableRow key={h.years}>
                <th scope="row" className="p-2 text-left font-normal whitespace-nowrap">{h.years}년</th>
                <TableCell className="text-right text-sm font-semibold">{num(h.ahead)}%</TableCell>
                <TableCell className="ps-4"><span className="sr-only">{pct(h.low)}p에서 {pct(h.high)}p</span><Spread low={h.low} mid={h.mid} high={h.high} reach={reach} /></TableCell>
                <TableCell className="hidden text-right sm:table-cell">{pct(h.mid)}p</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {short && long && (
        <p className="mt-2 text-xs/relaxed text-pretty text-muted-foreground">
          막대는 결과 10번 중 8번이 들어간 범위, 점은 가운데 값입니다. 기간이 대부분 겹쳐서 보기보다 근거가 적습니다. 서로 겹치지 않는 기간은 {short.years}년이 {short.apart}번, {long.years}년이 {long.apart}번뿐입니다.
        </p>
      )}
    </Section>
  )
})

export const WorstFalls = memo(function WorstFalls({ dates, falls, name, index, onPick }: {
  dates: string[]
  name: string
  falls: (Fall & { index: number })[]
  index: string
  onPick: (from: number, to: number) => void
}) {
  return (
    <Section id="falls" title="가장 크게 떨어진 때" description={`${name} 전략이 최고점에서 가장 크게 떨어진 네 번과 같은 기간의 ${index} 등락률입니다. 날짜를 누르면 차트에 그때가 나옵니다.`} className="mt-0">
      <div className="rounded-xl border">
        <Table>
          <TableCaption className="sr-only">가장 크게 떨어진 때와 최고점을 회복하기까지 걸린 날</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">최고점 ~ 최저점</TableHead>
              <TableHead scope="col" className="text-right">전략</TableHead>
              <TableHead scope="col" className="text-right">지수</TableHead>
              <TableHead scope="col" className="text-right">회복까지</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {falls.map((f) => {
              const days = Math.round((Date.parse(dates[f.back ?? dates.length - 1]!) - Date.parse(dates[f.peak]!)) / 86_400_000)
              return (
                <TableRow key={f.peak}>
                  <th scope="row" className="p-2 text-left font-normal">
                    <button type="button" onClick={() => onPick(f.peak, f.back ?? dates.length - 1)} className="tap-area text-left underline decoration-border underline-offset-4 hover:decoration-foreground">{date(dates[f.peak])} ~ {date(dates[f.low])}</button>
                  </th>
                  <TableCell className="text-right text-sm font-semibold">{pct(f.depth)}</TableCell>
                  <TableCell className="text-right">{pct(f.index)}</TableCell>
                  <TableCell className="text-right">{f.back === null ? <span className="font-medium">회복 전, {num(days)}일째</span> : `${num(days)}일`}</TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </div>
    </Section>
  )
})
