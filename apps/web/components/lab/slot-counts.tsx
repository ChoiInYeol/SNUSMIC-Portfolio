import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

import { pct } from "@/lib/format"
import { tint } from "@/lib/lab"
import { along } from "@/lib/overfit"
import type { OverfitRule } from "@/lib/schemas"

/** Only the number of slots changes; a share's weight is one over it. */
export function SlotCounts({ rules }: { rules: OverfitRule[] }) {
  const columns = rules.map((r) => ({ rule: r, cagr: along(r, "slots", "base"), mdd: along(r, "slots", "mdd") }))
  const counts = [...new Set(columns.flatMap((c) => c.cagr.map((x) => x.label)))].sort((a, b) => parseInt(a) - parseInt(b))
  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-hidden rounded-xl border bg-card">
        <Table>
          <TableCaption className="sr-only">슬롯 수별 연복리와 최대 낙폭</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">슬롯</TableHead>
              {rules.map((r) => <TableHead key={r.key} scope="col" className="text-right">{r.name.replace("슬롯 교체, ", "")}</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {counts.map((label) => (
              <TableRow key={label}>
                <th scope="row" className="p-2 text-left font-medium whitespace-nowrap">{label}</th>
                {columns.map(({ rule, cagr, mdd }) => {
                  const at = cagr.findIndex((x) => x.label === label)
                  const cell = cagr[at]
                  return (
                    <TableCell key={rule.key} className={cn("text-right", cell?.used && "inset-ring-2 inset-ring-foreground")} style={cell && { background: tint(cell.value - rule.index_cagr) }}>
                      {cell ? (
                        <>
                          <span className="block font-semibold">{pct(cell.value)}{cell.used && <span className="sr-only"> 지금 값</span>}</span>
                          <span className="block text-[0.7rem] text-muted-foreground"><span className="hidden sm:inline">낙폭 </span>{pct(mdd[at]?.value)}</span>
                        </>
                      ) : <span className="text-muted-foreground">–</span>}
                    </TableCell>
                  )
                })}
              </TableRow>
            ))}
            <TableRow className="border-t-2">
              <th scope="row" className="p-2 text-left font-normal text-muted-foreground">지수</th>
              {rules.map((r) => <TableCell key={r.key} className="text-right">{pct(r.index_cagr)}<span className="block text-[0.7rem] text-muted-foreground">{r.index}</span></TableCell>)}
            </TableRow>
          </TableBody>
        </Table>
      </div>
      <p className="text-xs break-keep text-muted-foreground">테두리가 지금 쓰는 값. 붉은 칸은 지수보다 높고 푸른 칸은 낮습니다.</p>
    </div>
  )
}
