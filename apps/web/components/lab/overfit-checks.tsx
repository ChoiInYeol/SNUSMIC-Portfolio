import { IconCheck, IconX } from "@tabler/icons-react"
import { Badge } from "@workspace/ui/components/badge"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import type { ReactNode } from "react"
import type { z } from "zod"

import { num, pct } from "@/lib/format"
import type { OverfitRule, OverfitSchema } from "@/lib/schemas"

type Pass = z.infer<typeof OverfitSchema>["pass"]
const share = (value: number, ok: boolean) => `${num(value)}%${ok ? "가" : "만"}`

/** The four questions, what each found for a rule, and what counts as a yes. */
const CHECKS: { key: keyof OverfitRule["passed"]; ask: string; found: (r: OverfitRule) => ReactNode; need: (p: Pass) => string }[] = [
  {
    key: "neighbours", ask: "조건을 조금 바꿔도 지수보다 높은가",
    found: (r) => (r.neighbours.beat ? `${share(r.neighbours.beat, r.passed.neighbours)} 지수보다 높음` : "모두 지수보다 낮음"),
    need: (p) => `종목 수나 손절 기준 같은 조건을 하나만 조금 바꿔 다시 계산합니다. 그중 ${num(p.neighbours)}% 이상이 지수보다 높으면 통과입니다.`,
  },
  {
    key: "pbo", ask: "한 기간에 1등이던 조건이 다른 기간에도 좋은가",
    found: (r) => `${share(100 - r.pbo.below_median, r.passed.pbo)} 중간보다 좋음`,
    need: (p) => `전체 기간을 여러 가지로 반씩 나눕니다. 한쪽에서 1등이던 조건이 다른 쪽에서 중간보다 좋은 때가 ${num(100 - p.pbo)}%를 넘으면 통과입니다.`,
  },
  {
    key: "walk_forward", ask: "해마다 1등이던 조건으로 갈아타도 지수보다 높은가",
    found: (r) => <span>연 {pct(r.walk_forward.plateau)}, <span className="whitespace-nowrap">지수 {pct(r.walk_forward.index)}</span></span>,
    need: () => "해가 바뀔 때마다 그때까지 성적이 가장 좋던 조건으로 바꿉니다. 이렇게 낸 수익률이 지수보다 높으면 통과입니다.",
  },
  {
    key: "bootstrap", ask: "지수보다 높은 것이 우연은 아닌가",
    found: (r) => (r.passed.bootstrap ? "우연으로 보기 어려움" : r.cagr > r.index_cagr ? "우연일 수 있음" : "지수보다 낮음"),
    need: () => "과거의 달을 무작위로 다시 뽑아 여러 번 계산합니다. 거의 모두 지수보다 높으면 통과입니다.",
  },
]

function Found({ rule, check }: { rule: OverfitRule; check: (typeof CHECKS)[number] }) {
  const ok = rule.passed[check.key], Icon = ok ? IconCheck : IconX
  return (
    <span className={cn("inline-flex gap-1 text-left tabular-nums", ok ? "font-semibold" : "text-muted-foreground")}>
      <Icon aria-hidden className="mt-px size-3.5 shrink-0" /><span className="sr-only">{ok ? "통과." : "탈락."}</span>{check.found(rule)}
    </span>
  )
}

const passes = (r: OverfitRule) => Object.values(r.passed).filter(Boolean).length

/** Whether a rule's result survives other settings, other years and plain luck: four questions, each answered in words. */
export function OverfitChecks({ rules, pass, warnings = {} }: { rules: OverfitRule[]; pass: Pass; /** By rule, why its numbers are too good. */ warnings?: Record<string, string> }) {
  return (
    <>
      <div className="hidden overflow-hidden rounded-xl border md:block">
        <Table>
          <TableCaption className="sr-only">매매법마다 네 가지를 검사한 결과</TableCaption>
          <TableHeader>
            <TableRow className="[&>th]:h-auto [&>th]:py-2 [&>th]:align-bottom [&>th]:whitespace-normal">
              <TableHead scope="col">매매법</TableHead>
              <TableHead scope="col" className="text-right">CAGR</TableHead>
              {CHECKS.map((c) => <TableHead key={c.key} scope="col" className="w-[17%] ps-5">{c.ask}</TableHead>)}
              <TableHead scope="col" className="text-right">통과</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rules.map((r) => (
              <TableRow key={r.key} className="hover:bg-transparent">
                <th scope="row" className="p-2 text-left font-medium text-balance">{r.name}{warnings[r.key] && <Badge variant="outline" className="ms-2">{warnings[r.key]}</Badge>}</th>
                <TableCell className="text-right whitespace-nowrap">{pct(r.cagr)}<span className="block text-[0.7rem] text-muted-foreground">{r.index} {pct(r.index_cagr)}</span></TableCell>
                {CHECKS.map((c) => <TableCell key={c.key} className="ps-5 whitespace-normal"><Found rule={r} check={c} /></TableCell>)}
                <TableCell className={cn("text-right text-sm", passes(r) === CHECKS.length ? "font-semibold" : "text-muted-foreground")}>{passes(r)}/{CHECKS.length}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="grid gap-3 md:hidden">
        {rules.map((r) => (
          <li key={r.key} className="flex flex-col gap-2 rounded-xl border bg-card p-4 text-xs">
            <div className="flex items-start justify-between gap-3">
              <h3 className="text-sm font-semibold text-balance">{r.name}{warnings[r.key] && <Badge variant="outline" className="ms-2">{warnings[r.key]}</Badge>}</h3>
              <span className="shrink-0 text-right tabular-nums">CAGR {pct(r.cagr)}<span className="block text-muted-foreground">{r.index} {pct(r.index_cagr)}</span></span>
            </div>
            <dl className="border-t pt-1">
              {CHECKS.map((c) => <div key={c.key} className="flex justify-between gap-4 py-1.5"><dt className="text-muted-foreground">{c.ask}</dt><dd className="w-36 shrink-0"><Found rule={r} check={c} /></dd></div>)}
            </dl>
          </li>
        ))}
      </ul>
      <details className="mt-3 text-xs/relaxed text-muted-foreground">
        <summary className="tap-area w-fit cursor-pointer underline-offset-4 hover:text-foreground hover:underline">통과 기준</summary>
        <dl className="mt-2 grid gap-x-8 gap-y-3 sm:grid-cols-2">
          {CHECKS.map((c) => <div key={c.key}><dt className="font-medium text-foreground">{c.ask}</dt><dd>{c.need(pass)}</dd></div>)}
        </dl>
      </details>
    </>
  )
}
