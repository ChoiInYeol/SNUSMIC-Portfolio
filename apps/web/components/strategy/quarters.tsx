import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

import { dayText, dayWord } from "@/lib/moments"
import type { Trend } from "@/lib/schemas"
import { weightText } from "@/lib/sizing"

/** The four parts of the money: the day each is decided again, and what it is in until then. */
export function Quarters({ parts, asOf, now }: { parts: Trend["parts"]; asOf: string; now: Date | null }) {
  const rows = [...parts].sort((a, b) => a.next.localeCompare(b.next))
  return (
    <Table>
      <TableCaption className="sr-only">자금 4분의 1씩의 다음 리밸런싱일과 그때까지의 구성</TableCaption>
      <TableHeader>
        <TableRow>
          <TableHead scope="col" className="h-8 w-32 ps-0">다음 리밸런싱일</TableHead>
          <TableHead scope="col" className="h-8 pe-0">그때까지의 구성</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map(({ next, stocks_pct }) => {
          const word = next <= asOf ? "자료 대기 중" : dayWord(next, now)
          return (
            <TableRow key={next} className="hover:bg-transparent">
              <th scope="row" className={cn("py-2.5 text-left text-sm whitespace-nowrap tabular-nums", next === rows[0]!.next ? "font-semibold" : "font-normal")}>{dayText(next)}{word !== dayText(next) && ` ${word}`}</th>
              <TableCell className="py-2.5 pe-0">
                <span className="flex items-center gap-3">
                  <span aria-hidden className="flex h-2 w-16 shrink-0 gap-px overflow-hidden rounded-full bg-chart-muted/50 sm:w-24"><span className="bg-primary" style={{ width: `${stocks_pct}%` }} /></span>
                  <span className="text-sm">{[stocks_pct > 0 && `종목 ${weightText(stocks_pct)}`, stocks_pct < 100 && `올웨더 ${weightText(100 - stocks_pct)}`].filter(Boolean).join(", ")}</span>
                </span>
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}
