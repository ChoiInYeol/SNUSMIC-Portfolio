"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { useEffect, useMemo, useState } from "react"

import { Swatch } from "@/components/charts/time-chart"
import { Section } from "@/components/section"
import { krw } from "@/lib/format"
import { chanceText, LONGEST, oddsOf, spanText, USUAL, type MonthLine, type Odds, type Plan } from "@/lib/odds"
import { useRemembered } from "@/lib/remember"
import { amountText } from "@/lib/sizing"

import { AmountInput, TypedInput } from "./amount-input"
import { lookOf } from "./lines"

const LEAD = "지수보다 더 번 폭이", CASES = ["그대로면", "절반이면", "없으면"] as const
const MARKETS = { same: 1, half: 0.5 } as const
const PAUSE = 300 // ms without a key: a phone needs up to a second for thirty years

/** What was typed before, if it still reads as a plan. */
function planOf(kept: string): Plan {
  try {
    const plan = { ...USUAL, ...(JSON.parse(kept) as Partial<Plan>) }
    return Object.values(plan).every((v) => Number.isFinite(v) && v >= 0) && plan.goal > 0 && plan.years >= 1 && plan.years <= LONGEST ? plan : USUAL
  } catch { return USUAL }
}

/** The chance to reach a sum with each strategy and each index, for the reader's own savings. `usual`: the answer for USUAL, worked out when the page was built. */
export function Goal({ lines, usual }: { lines: MonthLine[]; usual: Record<string, Odds[]> }) {
  const [kept, keep] = useRemembered("va:goal", ""), plan = useMemo(() => planOf(kept), [kept])
  const [market, setMarket] = useState<keyof typeof MARKETS>("same"), [at, setAt] = useState(1)
  const set = (part: Partial<Plan>) => keep(JSON.stringify({ ...plan, ...part }))
  const [asked, ask] = useState(plan), odds = useMemo(() => (asked === USUAL && market === "same" ? usual : oddsOf(lines, asked, MARKETS[market])), [lines, usual, asked, market])
  useEffect(() => { const timer = setTimeout(() => ask(plan), PAUSE); return () => clearTimeout(timer) }, [plan])
  const paid = plan.start + plan.monthly * 12 * plan.years, goal = amountText(plan.goal), there = plan.start >= plan.goal

  return (
    <>
      <div className="flex flex-wrap items-start gap-x-5 gap-y-4 rounded-xl border bg-card p-4 sm:p-5">
        <AmountInput id="start" label="처음에 넣는 돈" value={plan.start} onValue={(start) => set({ start })} none />
        <AmountInput id="monthly" label="매월 넣는 돈" value={plan.monthly} onValue={(monthly) => set({ monthly })} none />
        <AmountInput id="goal" label="목표 금액" value={plan.goal} onValue={(goal) => set({ goal })} />
        <TypedInput
          id="years" label="기간" value={plan.years} shown={String(plan.years)} after="년" inputMode="numeric" className="w-16" error={`1년에서 ${LONGEST}년 사이로 적어 주세요.`} onValue={(years) => set({ years })}
          read={(text) => (/^\d+$/.test(text.trim()) && Number(text) >= 1 && Number(text) <= LONGEST ? Number(text) : null)}
        />
        <div className="flex flex-col gap-1.5">
          <span id="market-label" className="text-xs text-muted-foreground">지수가 앞으로 오르는 폭</span>
          <SegmentedControl aria-labelledby="market-label" value={market} onValueChange={(value) => value && setMarket(value as keyof typeof MARKETS)}>
            <SegmentedControlItem value="same">지난 {Math.round(lines[0]!.months.length / 12)}년만큼</SegmentedControlItem>
            <SegmentedControlItem value="half">그 절반만큼</SegmentedControlItem>
          </SegmentedControl>
        </div>
      </div>

      <Section
        id="chance" title={`${plan.years}년 안에 ${goal}에 닿을 확률`}
        description="두 전략이 2020년부터 지수보다 더 번 폭이 앞으로 어떻게 될지 모르니 셋으로 나눠 계산했습니다. 상위 3종목은 나스닥 100, 듀얼 모멘텀은 코스피와 비교한 폭입니다. 규칙은 지난 결과를 보고 정했으니 '절반이면'을 먼저 보세요."
      >
        {there ? <p className="rounded-xl border bg-card p-4 text-sm">처음에 넣는 돈이 이미 목표 금액만큼 됩니다. 목표 금액을 더 크게 적으면 확률을 계산합니다.</p> : <div className="rounded-xl border">
          <Table className={cn(asked !== plan && "opacity-60")}>
            <TableCaption className="sr-only">{plan.years}년 안에 {goal}에 닿을 확률</TableCaption>
            <TableHeader>
              <TableRow className="border-b-0"><TableHead scope="col" rowSpan={2} className="align-bottom">투자 방법</TableHead><TableHead scope="colgroup" colSpan={CASES.length} className="h-8 px-1.5 text-center">{LEAD}</TableHead></TableRow>
              <TableRow>{CASES.map((name) => <TableHead key={name} scope="col" className="h-8 w-1/4 px-1.5 text-right">{name}</TableHead>)}</TableRow>
            </TableHeader>
            <TableBody>
              {lines.map((line) => (
                <TableRow key={line.key} className="hover:bg-transparent">
                  <Name line={line} />
                  {odds[line.key]!.map((o, i, all) => <TableCell key={i} colSpan={all.length === 1 ? CASES.length : 1} className="px-1.5 text-right align-top"><Chance value={o.reached} color={lookOf(line).color} wide={all.length === 1} /></TableCell>)}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>}
      </Section>

      <Section
        id="left" title={`${plan.years}년 뒤 남는 돈`}
        description={`${plan.years}년 동안 넣는 돈은 모두 ${amountText(paid)}입니다. 열 번 중 한 번은 '운이 나쁠 때'보다 적게, 한 번은 '운이 좋을 때'보다 많이 남습니다. 목표까지 걸리는 기간은 절반이 목표에 닿을 때까지입니다. 모두 세금을 뺀 값입니다.`}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <span id="lead-label" className="text-xs text-muted-foreground">{LEAD}</span>
            <SegmentedControl value={String(at)} onValueChange={(value) => value && setAt(Number(value))} aria-labelledby="lead-label">
              {CASES.map((name, i) => <SegmentedControlItem key={name} value={String(i)}>{name}</SegmentedControlItem>)}
            </SegmentedControl>
          </div>
        }
      >
        <div className="rounded-xl border">
          <Table className={cn(asked !== plan && "opacity-60")}>
            <TableCaption className="sr-only">{plan.years}년 뒤 남는 돈, {LEAD} {CASES[at]}</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">투자 방법</TableHead>
                <TableHead scope="col" className="px-1.5 text-right">운이 나쁠 때</TableHead>
                <TableHead scope="col" className="px-1.5 text-right">보통</TableHead>
                <TableHead scope="col" className="px-1.5 text-right">운이 좋을 때</TableHead>
                <TableHead scope="col" className="hidden text-right md:table-cell">원금 손실 확률</TableHead>
                <TableHead scope="col" className="hidden text-right md:table-cell">목표까지 걸리는 기간</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {lines.map((line) => {
                const list = odds[line.key]!, o = list[at] ?? list[0]!, loss = chanceText(o.loss), half = there ? "이미 닿음" : o.half ? spanText(o.half) : `${plan.years}년 넘게`
                return (
                  <TableRow key={line.key} className="hover:bg-transparent">
                    <Name line={line}><span className="block text-[0.7rem]/snug font-normal text-muted-foreground md:hidden">원금 손실 {loss}<br />{there ? "목표에" : "목표까지"} {half}</span></Name>
                    {[o.low, o.mid, o.high].map((sum, i) => <TableCell key={i} className={cn("px-1.5 text-right align-top text-sm", i === 1 && "font-semibold")}>{krw(sum)}</TableCell>)}
                    <TableCell className="hidden text-right align-top text-sm md:table-cell">{loss}</TableCell>
                    <TableCell className="hidden text-right align-top text-sm md:table-cell">{half}</TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </div>
      </Section>
    </>
  )
}

const Name = ({ line, children }: { line: MonthLine; children?: React.ReactNode }) => (
  <th scope="row" className={cn("p-2 text-left align-top text-sm", line.key === line.index ? "font-normal" : "font-semibold")}>
    <span className="flex items-center gap-2 whitespace-nowrap"><span className="max-sm:hidden"><Swatch {...lookOf(line)} /></span>{line.name}</span>{children}
  </th>
)

/** A share of a hundred lives, as a number over a bar. */
const Chance = ({ value, color, wide }: { value: number; color: string; wide: boolean }) => (
  <span className={cn("flex flex-col items-end gap-1", wide && "mx-auto w-1/3")}>
    <span className="text-lg/6 font-semibold whitespace-nowrap tabular-nums">{chanceText(value)}</span>
    <span aria-hidden className="h-1.5 w-full overflow-hidden rounded-full bg-muted"><span className="block h-full rounded-full" style={{ width: `${value}%`, background: `var(${color})` }} /></span>
  </span>
)
