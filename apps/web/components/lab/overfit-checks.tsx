import { IconCheck, IconX } from "@tabler/icons-react"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { num, pct } from "@/lib/format"
import type { OverfitRule } from "@/lib/schemas"

function Check({ ok, value, note }: { ok: boolean; value: string; note?: string }) {
  const Icon = ok ? IconCheck : IconX
  return (
    <TableCell className="align-top">
      <span className={ok ? "flex items-center gap-1 font-semibold" : "flex items-center gap-1 text-muted-foreground"}>
        <Icon aria-hidden className="size-3.5 shrink-0" />
        <span className="sr-only">{ok ? "통과" : "탈락"}</span>
        {value}
      </span>
      {note && <span className="block pl-[1.125rem] text-[0.7rem] text-muted-foreground">{note}</span>}
    </TableCell>
  )
}

/** Four questions per rule, each with the number behind the answer. */
export function OverfitChecks({ rules }: { rules: OverfitRule[] }) {
  return (
    <div className="rounded-xl border bg-card">
      <Table>
        <TableCaption className="sr-only">규칙별 과최적화 검사 네 가지의 결과</TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead scope="col">규칙</TableHead>
            <TableHead scope="col" className="text-right">연복리 / 지수</TableHead>
            <TableHead scope="col">옆 값도 지수를 이기나</TableHead>
            <TableHead scope="col">절반으로 골라도 통하나</TableHead>
            <TableHead scope="col">과거로만 골라도 이기나</TableHead>
            <TableHead scope="col">운이 아니라고 할 수 있나</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rules.map((r) => (
            <TableRow key={r.key}>
              <th scope="row" className="p-2 text-left align-top font-medium whitespace-nowrap">
                {r.name}
                <span className="block text-[0.7rem] font-normal text-muted-foreground">{num(r.settings)}가지 중 상위 {num(Math.max(1, r.rank))}%</span>
              </th>
              <TableCell className="text-right align-top whitespace-nowrap">
                <span className="font-semibold">{pct(r.cagr)}</span> / {pct(r.index_cagr)}
                <span className="block text-[0.7rem] text-muted-foreground">{r.index}</span>
              </TableCell>
              <Check ok={r.passed.neighbours} value={`${r.neighbours.n}칸 중 ${num((r.neighbours.beat * r.neighbours.n) / 100)}칸`} note={`가장 나쁜 옆 칸 ${pct(r.neighbours.worst)}`} />
              <Check ok={r.passed.pbo} value={`${num(r.pbo.below_median)}% 실패`} note={`지수에 진 경우 ${num(r.pbo.below_index)}%`} />
              <Check ok={r.passed.walk_forward} value={pct(r.walk_forward.plateau)} note={`${r.walk_forward.since}년부터, 지수 ${pct(r.walk_forward.index)}`} />
              <Check ok={r.passed.bootstrap} value={`${pct(r.bootstrap.low, 0)}p ~ ${pct(r.bootstrap.high, 0)}p`} note="지수 대비 95% 구간" />
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
