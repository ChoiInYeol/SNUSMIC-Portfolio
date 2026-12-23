import { LiveReturn } from "@/components/live/live"
import { Signed } from "@/components/signed"
import { date, num, price } from "@/lib/format"
import type { Market } from "@/lib/schemas"

import { costOf, type Trade } from "./trade"

const days = (from: string, to: string) => Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000)

/** The model book's purchases of the share, newest first: the chart's triangles in words. */
export function TradeList({ ticker, name, market, trades, held }: { ticker: string; name: string; market: Market; trades: Trade[]; held: { price: number; return_pct: number } | null }) {
  return (
    <ol className="divide-y rounded-xl border text-sm" aria-label={`${name} 모델 매매`}>
      {trades.map((t) => (
        <li key={t.entry_date} className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-3 py-2.5 tabular-nums">
          <span className="flex flex-wrap gap-x-3 gap-y-0.5">
            <span><span className="text-muted-foreground">{date(t.entry_date)}</span> {price(t.entry_price, market)} 매수</span>
            {t.exit_date
              ? <span><span className="text-muted-foreground">{date(t.exit_date)}</span> {price(t.exit_price, market)} 매도</span>
              : <span className="font-medium">보유 중</span>}
          </span>
          <span className="text-xs text-muted-foreground">
            {t.exit_date && <>{t.reason}, {num(days(t.entry_date, t.exit_date))}일 보유 </>}
            <span className="ms-2 text-sm font-semibold">{t.exit_date || !held ? <Signed value={t.return_pct} /> : <LiveReturn ticker={ticker} entry={costOf(held)} fallback={held.return_pct} />}</span>
          </span>
        </li>
      ))}
    </ol>
  )
}
