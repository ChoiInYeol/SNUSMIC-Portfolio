import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

import { CrowdedNote } from "@/components/account/crowded-note"
import { IndustryLink } from "@/components/market/industry-link"
import { STAGE_FILL } from "@/components/market/stage"
import { byIndustry, CROWDED } from "@/lib/book"
import { num, pct } from "@/lib/format"
import type { HeldShare } from "@/lib/holdings"

const SHOWN = 6
const STAGE_ORDER = ["주도", "개선", "둔화", "부진"] as const

type Part = { label: string; value: number; fill: string }

function Split({ title, parts }: { title: string; parts: Part[] }) {
  const shown = parts.filter((p) => p.value >= 0.05)
  return (
    <section aria-label={title} className="flex flex-1 flex-col gap-3 bg-card p-4 sm:p-5">
      <h3 className="text-xs text-muted-foreground">{title}</h3>
      <div aria-hidden className="flex h-2.5 gap-0.5 overflow-hidden rounded-full">
        {shown.map((p) => <span key={p.label} className={p.fill} style={{ flex: `${p.value} 0 0` }} />)}
      </div>
      <dl className="flex flex-col gap-1.5 text-sm">
        {shown.map((p) => (
          <div key={p.label} className="flex items-baseline justify-between gap-3">
            <dt className="flex items-center gap-2"><span aria-hidden className={cn("size-2 rounded-full", p.fill)} />{p.label}</dt>
            <dd className="font-semibold tabular-nums">{pct(p.value, 1, false)}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}

/** What the book stands or falls with: industries, where they are in their cycle, countries, and money not in shares. */
export function Exposure({ held, parked, cash }: { held: HeldShare[]; parked: { name: string; weight: number }; cash: number }) {
  const slices = byIndustry(held.map((h) => ({ ...h, rs: h.industry_rs }))), rest = slices.slice(SHOWN)
  const sum = (some: { weight_pct: number }[]) => some.reduce((total, h) => total + h.weight_pct, 0)

  return (
    <div className="flex flex-col gap-3">
      <CrowdedNote slices={slices} of="보유" />
      <div className="grid gap-px overflow-hidden rounded-xl border bg-border lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <div className="bg-card py-1">
          <Table>
            <TableCaption className="sr-only">보유 종목의 업종별 비중과 업종 RS</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col" className="ps-4 sm:ps-5">업종</TableHead>
                <TableHead scope="col" className="hidden sm:table-cell">종목</TableHead>
                <TableHead scope="col" className="text-right">업종 RS</TableHead>
                <TableHead scope="col" className="pe-4 text-right sm:pe-5">비중</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {slices.slice(0, SHOWN).map((s) => (
                <TableRow key={`${s.market}-${s.industry}`}>
                  <th scope="row" className="max-w-44 truncate py-2.5 ps-4 pe-2 text-left font-medium sm:ps-5"><IndustryLink market={s.market} name={s.industry} stage={s.stage} /></th>
                  <TableCell className="hidden max-w-56 truncate text-muted-foreground sm:table-cell">{s.names.join(", ")}</TableCell>
                  <TableCell className="text-right">{num(s.rs)}</TableCell>
                  <TableCell className="pe-4 sm:pe-5">
                    <span className="flex items-center justify-end gap-2.5">
                      <span aria-hidden className="h-1.5 w-14 overflow-hidden rounded-full bg-muted sm:w-24"><span className="block h-full rounded-full bg-foreground/60" style={{ width: `${Math.min(s.weight / CROWDED, 1) * 100}%` }} /></span>
                      <span className="w-11 text-right font-semibold">{pct(s.weight, 1, false)}</span>
                    </span>
                  </TableCell>
                </TableRow>
              ))}
              {rest.length > 0 && (
                <TableRow className="text-muted-foreground">
                  <th scope="row" colSpan={2} className="py-2.5 ps-4 pe-2 text-left font-normal sm:ps-5">그 외 {rest.length}개 업종<span className="hidden sm:inline">, 각 {pct(rest[0]!.weight, 1, false)} 이하</span></th>
                  <TableCell className="hidden sm:table-cell" />
                  <TableCell className="pe-4 text-right sm:pe-5">{pct(rest.reduce((total, s) => total + s.weight, 0), 1, false)}</TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </div>
        <div className="flex flex-col gap-px sm:flex-row lg:flex-col">
          <Split title="업종 국면" parts={[
            ...STAGE_ORDER.map((stage) => ({ label: stage, value: sum(held.filter((h) => h.stage === stage)), fill: STAGE_FILL[stage] })),
            { label: "미분류", value: sum(held.filter((h) => !h.stage)), fill: "bg-border" },
          ]} />
          <Split title="시장" parts={[
            { label: "국내 주식", value: sum(held.filter((h) => h.market === "KR")), fill: "bg-foreground/70" },
            { label: "미국 주식", value: sum(held.filter((h) => h.market === "US")), fill: "bg-foreground/35" },
            { label: parked.name, value: parked.weight, fill: "bg-chart-3" },
            { label: "현금", value: cash, fill: "bg-border" },
          ]} />
        </div>
      </div>
    </div>
  )
}
