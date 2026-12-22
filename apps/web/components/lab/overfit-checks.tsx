import { IconCheck, IconX } from "@tabler/icons-react"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { num, pct } from "@/lib/format"
import type { OverfitRule } from "@/lib/schemas"

function Check({ ok, value }: { ok: boolean; value: string }) {
  const Icon = ok ? IconCheck : IconX
  return (
    <TableCell className={ok ? "font-medium" : "text-muted-foreground"}>
      <span className="flex items-center gap-1 whitespace-nowrap tabular-nums">
        <Icon aria-hidden className="size-3.5 shrink-0" />
        <span className="sr-only">{ok ? "통과" : "탈락"}</span>
        {value}
      </span>
    </TableCell>
  )
}

/** Four checks per rule, each with the number behind the answer. */
export function OverfitChecks({ rules }: { rules: OverfitRule[] }) {
  return (
    <div className="rounded-xl border">
      <Table>
        <TableCaption className="sr-only">규칙별 과최적화 검사 결과</TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead scope="col">규칙</TableHead>
            <TableHead scope="col" className="text-right">CAGR / 지수</TableHead>
            <TableHead scope="col">인접 설정</TableHead>
            <TableHead scope="col">기간 분할</TableHead>
            <TableHead scope="col">연도별 검증</TableHead>
            <TableHead scope="col">통계적 유의성</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rules.map((r) => (
            <TableRow key={r.key}>
              <th scope="row" className="p-2 text-left font-medium whitespace-nowrap">{r.name}</th>
              <TableCell className="text-right whitespace-nowrap">{pct(r.cagr)} / {pct(r.index_cagr)}</TableCell>
              <Check ok={r.passed.neighbours} value={`지수 상회 ${num(r.neighbours.beat)}%`} />
              <Check ok={r.passed.pbo} value={`실패 ${num(r.pbo.below_median)}%`} />
              <Check ok={r.passed.walk_forward} value={`${pct(r.walk_forward.plateau)} / ${pct(r.walk_forward.index)}`} />
              <Check ok={r.passed.bootstrap} value={`${pct(r.bootstrap.low, 0)}p ~ ${pct(r.bootstrap.high, 0)}p`} />
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
