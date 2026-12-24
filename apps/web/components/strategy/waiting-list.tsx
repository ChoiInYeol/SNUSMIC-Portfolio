import { LiveDayChange, LivePrice } from "@/components/live/live"
import { IndustryLink } from "@/components/market/industry-link"
import { StockName } from "@/components/stock/stock-name"

import type { Candidate } from "./order-table"

export type Waiting = Pick<Candidate, "market" | "ticker" | "name" | "price" | "rs" | "industry" | "stage" | "reason">

/** Shares the strategy would buy next, strongest first, with how they trade now. */
export function WaitingList({ title, note, items }: { title: string; note: string; items: Waiting[] }) {
  return (
    <section aria-label={title}>
      <h2 className="px-4 pt-4 pb-2 text-sm font-semibold">{title}</h2>
      <ol className="grid gap-px border-t bg-border md:grid-cols-2">
        {items.map((s) => (
          <li key={`${s.market}-${s.ticker}`} className="grid grid-cols-[minmax(0,1fr)_3rem_auto] items-center gap-x-3 bg-card px-4 py-2 text-sm">
            <span className="flex min-w-0 flex-col">
              <span className="truncate font-medium"><StockName name={s.name} ticker={s.ticker} /></span>
              <span className="flex min-w-0 gap-2 text-xs text-muted-foreground"><IndustryLink market={s.market} name={s.industry} stage={s.stage} className="truncate" /><span className="min-w-0 shrink-99 truncate">{s.reason.replace(" 매수 리포트 20", " ")}</span></span>
            </span>
            <span className="flex flex-col items-end leading-tight"><span className="font-semibold tabular-nums">{s.rs ?? "–"}</span><span className="text-[0.7rem] text-muted-foreground">RS</span></span>
            <span className="flex min-w-20 flex-col items-end leading-tight">
              <LivePrice ticker={s.ticker} market={s.market} close={s.price} />
              <LiveDayChange ticker={s.ticker} className="text-xs" />
            </span>
          </li>
        ))}
      </ol>
      <p className="border-t px-4 py-2.5 text-xs/relaxed text-muted-foreground">{note}</p>
    </section>
  )
}
