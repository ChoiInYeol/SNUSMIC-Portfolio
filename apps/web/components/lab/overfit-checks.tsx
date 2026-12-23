import { IconCheck, IconX } from "@tabler/icons-react"
import { Badge } from "@workspace/ui/components/badge"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import type { z } from "zod"

import { Dots, endsOf } from "@/components/charts/dots"
import { reachOf, Spread } from "@/components/charts/spread"
import { num, pct } from "@/lib/format"
import type { OverfitRule, OverfitSchema } from "@/lib/schemas"

type Pass = z.infer<typeof OverfitSchema>["pass"]
/** The four questions. `ask` is what a reader would say, `how` what was done and what counts as passing. */
const CHECKS = [
  { key: "neighbours", name: "비슷한 설정", ask: (p: Pass) => `설정을 한 단계 바꾼 것들 중 지수를 넘은 비율, ${num(p.neighbours)}% 이상이면 통과` },
  { key: "pbo", name: "기간 바꾸기", ask: (p: Pass) => `절반의 기간에서 1위인 설정이 나머지 절반에서 중간 아래로 밀린 비율, ${num(p.pbo)}% 미만이면 통과` },
  { key: "walk_forward", name: "해마다 다시 고르기", ask: () => "전년까지 성적으로 고른 설정의 다음 해 CAGR, 지수보다 높으면 통과" },
  { key: "bootstrap", name: "초과수익 95% 구간", ask: () => "지수 대비 연 초과수익의 신뢰구간, 전부 0보다 크면 통과" },
] as const

/** A share against the least, or the most, that passes. */
function Meter({ value, limit, ok }: { value: number; limit: number; ok: boolean }) {
  return (
    <span aria-hidden className="relative block h-1.5 rounded-full bg-muted">
      <span className={cn("absolute inset-y-0 left-0 rounded-full", ok ? "bg-foreground" : "bg-muted-foreground/45")} style={{ width: `${value}%` }} />
      <span className="absolute -inset-y-1 w-0.5 bg-foreground" style={{ left: `${limit}%` }} />
    </span>
  )
}

function Check({ rule: r, check, pass, reach, walk }: { rule: OverfitRule; check: (typeof CHECKS)[number]["key"]; pass: Pass; reach: number; walk: [number, number] }) {
  const ok = r.passed[check], Icon = ok ? IconCheck : IconX
  const [text, mark] = {
    neighbours: [`${num(r.neighbours.beat)}%`, <Meter key="m" value={r.neighbours.beat} limit={pass.neighbours} ok={ok} />] as const,
    pbo: [`${num(r.pbo.below_median)}%`, <Meter key="m" value={r.pbo.below_median} limit={pass.pbo} ok={ok} />] as const,
    walk_forward: [`${pct(r.walk_forward.plateau)} (지수 ${pct(r.walk_forward.index)})`, <Dots key="m" dots={[{ value: r.walk_forward.index, look: "hollow" }, { value: r.walk_forward.plateau, look: "full" }]} ends={walk} tone={ok ? "up" : "down"} />] as const,
    bootstrap: [`${pct(r.bootstrap.low, 0)}p ~ ${pct(r.bootstrap.high, 0)}p`, <Spread key="m" low={r.bootstrap.low} mid={r.bootstrap.gap} high={r.bootstrap.high} reach={reach} />] as const,
  }[check]
  return (
    <span className="flex flex-col gap-1.5">
      <span className={cn("flex items-center gap-1 whitespace-nowrap tabular-nums", ok ? "font-semibold" : "text-muted-foreground")}>
        <Icon aria-hidden className="size-3.5 shrink-0" /><span className="sr-only">{ok ? "통과" : "탈락"}</span>{text}
      </span>
      {mark}
    </span>
  )
}

const passes = (r: OverfitRule) => Object.values(r.passed).filter(Boolean).length

/** Whether a rule's result survives other settings, other years and plain luck: the number and a mark for each of four checks. */
export function OverfitChecks({ rules, pass, warnings = {} }: { rules: OverfitRule[]; pass: Pass; /** By rule, why its numbers are too good. */ warnings?: Record<string, string> }) {
  const reach = reachOf(rules.flatMap((r) => [r.bootstrap.low, r.bootstrap.high]))
  const shared = { pass, reach, walk: endsOf(rules.flatMap((r) => [r.walk_forward.plateau, r.walk_forward.index])) }
  return (
    <>
      <div className="hidden overflow-hidden rounded-xl border md:block">
        <Table>
          <TableCaption className="sr-only">규칙별 과최적화 검사 결과</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">규칙</TableHead>
              <TableHead scope="col" className="text-right">CAGR</TableHead>
              {CHECKS.map((c) => <TableHead key={c.key} scope="col" className="w-[17%] ps-5">{c.name}</TableHead>)}
              <TableHead scope="col" className="text-right">통과</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rules.map((r) => (
              <TableRow key={r.key} className="hover:bg-transparent">
                <th scope="row" className="p-2 text-left font-medium break-keep">{r.name}{warnings[r.key] && <Badge variant="outline" className="ms-2">{warnings[r.key]}</Badge>}</th>
                <TableCell className="text-right whitespace-nowrap">{pct(r.cagr)}<span className="block text-[0.7rem] text-muted-foreground">{r.index} {pct(r.index_cagr)}</span></TableCell>
                {CHECKS.map((c) => <TableCell key={c.key} className="ps-5 align-middle"><Check rule={r} check={c.key} {...shared} /></TableCell>)}
                <TableCell className={cn("text-right text-sm", passes(r) === CHECKS.length ? "font-semibold" : "text-muted-foreground")}>{passes(r)}/{CHECKS.length}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="grid gap-3 md:hidden">
        {rules.map((r) => (
          <li key={r.key} className="flex flex-col gap-3 rounded-xl border bg-card p-4 text-xs">
            <div className="flex items-start justify-between gap-3">
              <h3 className="text-sm font-semibold break-keep">{r.name}{warnings[r.key] && <Badge variant="outline" className="ms-2">{warnings[r.key]}</Badge>}</h3>
              <span className="shrink-0 text-right tabular-nums">{pct(r.cagr)}<span className="block text-muted-foreground">{r.index} {pct(r.index_cagr)}</span></span>
            </div>
            <dl className="grid grid-cols-2 gap-x-5 gap-y-3 border-t pt-3">
              {CHECKS.map((c) => <div key={c.key} className="flex min-w-0 flex-col gap-1"><dt className="text-muted-foreground">{c.name}</dt><dd><Check rule={r} check={c.key} {...shared} /></dd></div>)}
            </dl>
          </li>
        ))}
      </ul>
      <details className="mt-3 text-xs/relaxed text-muted-foreground">
        <summary className="tap-area w-fit cursor-pointer underline-offset-4 hover:text-foreground hover:underline">검사 방법</summary>
        <dl className="mt-2 grid gap-x-8 gap-y-1.5 break-keep sm:grid-cols-2">
          {CHECKS.map((c) => <div key={c.key}><dt className="me-1.5 inline font-medium text-foreground">{c.name}</dt><dd className="inline">{c.ask(pass)}</dd></div>)}
        </dl>
      </details>
    </>
  )
}
