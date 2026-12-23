import { cn } from "@workspace/ui/lib/utils"

import { LiveDayChange, LivePrice } from "@/components/live/live"
import { IndustryLink } from "@/components/market/industry-link"
import { Held } from "@/components/market/stage"
import { StockName } from "@/components/stock/stock-name"
import type { Market, Stage } from "@/lib/schemas"

export type Waiting = { market: Market; ticker: string; name: string; rs: number | null; price: number; industry: string | null; stage: Stage | null; why?: string | null; held?: boolean }

/** Shares a rule would buy or holds, strongest first, with how they trade now. */
export function WaitingList({ title, note, items, wide = false }: { title: string; note?: string | null; items: Waiting[]; /** Two columns where there is room. */ wide?: boolean }) {
  const Heading = wide ? "h3" : "h4" // the narrow one stands inside another card
  return (
    <section aria-label={title} className="flex flex-1 flex-col">
      <Heading className={cn("px-4 pt-4 pb-2", wide ? "text-sm font-semibold" : "text-xs text-muted-foreground")}>{title}</Heading>
      <ol className={cn("grid gap-px border-t bg-border", wide && "md:grid-cols-2")}>
        {items.map((s) => (
          <li key={`${s.market}-${s.ticker}`} className="grid grid-cols-[minmax(0,1fr)_3rem_auto] items-center gap-x-3 bg-card px-4 py-2 text-sm">
            <span className="flex min-w-0 flex-col">
              <span className="truncate font-medium"><StockName name={s.name} ticker={s.ticker} /> {s.held && <Held />}</span>
              <span className="flex min-w-0 gap-2 text-xs text-muted-foreground"><IndustryLink market={s.market} name={s.industry} stage={s.stage} className="truncate" />{s.why && <span className="min-w-0 shrink-99 truncate">{s.why}</span>}</span>
            </span>
            <span className="flex flex-col items-end leading-tight"><span className="font-semibold tabular-nums">{s.rs ?? "–"}</span><span className="text-[0.7rem] text-muted-foreground">RS</span></span>
            <span className="flex min-w-20 flex-col items-end leading-tight">
              <LivePrice ticker={s.ticker} market={s.market} close={s.price} />
              <LiveDayChange ticker={s.ticker} className="text-xs" />
            </span>
          </li>
        ))}
      </ol>
      {note && <p className="mt-auto border-t px-4 py-2.5 text-xs/relaxed break-keep text-muted-foreground">{note}</p>}
    </section>
  )
}
