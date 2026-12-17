import { Button } from "@workspace/ui/components/button"

import { Held, StageMark, STAGE_TEXT } from "@/components/market/stage"
import { Signed } from "@/components/signed"
import { num, pct } from "@/lib/format"
import type { Industry } from "@/lib/schemas"

/** The selected industry: what state it is in and which shares carry it. */
export function IndustryPanel({ industry: i, held, onRanking }: { industry: Industry; held: Set<string>; onRanking: () => void }) {
  const figures = [
    { label: "RS", value: num(i.rs), detail: `한 달 전 ${num(i.rs_month_ago)}` },
    { label: "1개월", value: <Signed value={i.return_1m} />, detail: "중앙값" },
    { label: "3개월", value: <Signed value={i.return_3m} />, detail: "중앙값" },
  ]
  return (
    <aside aria-label="고른 업종" className="flex flex-col gap-4 rounded-xl border bg-card p-4 lg:h-[29.5rem]">
      <div aria-live="polite" className="flex flex-col gap-1.5">
        <h3 className="text-base font-semibold tracking-tight text-balance">{i.name}</h3>
        <p className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground"><StageMark stage={i.stage} className="font-medium text-foreground" />{STAGE_TEXT[i.stage]}</p>
      </div>
      <dl className="grid grid-cols-3 gap-2">
        {figures.map((f) => (
          <div key={f.label} className="flex flex-col gap-0.5">
            <dt className="text-xs text-muted-foreground">{f.label}</dt>
            <dd className="text-lg font-semibold tabular-nums">{f.value}</dd>
            <dd className="text-xs text-muted-foreground tabular-nums">{f.detail}</dd>
          </div>
        ))}
      </dl>
      <div className="flex min-h-0 flex-col gap-2.5 overflow-hidden border-t pt-3">
        <p className="text-xs text-muted-foreground">{i.stocks}종목 중 {pct(i.strong_pct, 0, false)}가 RS 80 이상</p>
        <ol className="flex flex-col gap-1.5 text-sm">
          {i.leaders.map((s) => (
            <li key={s.ticker} className="grid grid-cols-[minmax(0,1fr)_4.5rem_1.5rem] items-center gap-2">
              <span className="flex min-w-0 items-center gap-1.5"><span className="truncate" title={s.name}>{s.name}</span>{held.has(s.ticker) && <Held />}</span>
              <span aria-hidden className="h-1.5 rounded-full bg-muted"><span className="block h-1.5 rounded-full bg-primary" style={{ width: `${s.rs}%` }} /></span>
              <span className="text-right font-semibold tabular-nums">{s.rs}</span>
            </li>
          ))}
        </ol>
      </div>
      <Button variant="outline" size="sm" onClick={onRanking} className="mt-auto shrink-0">이 업종 종목 순위 보기</Button>
    </aside>
  )
}
