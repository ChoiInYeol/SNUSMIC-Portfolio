import { RsSpread } from "@/components/market/rs-track"
import { StageMark } from "@/components/market/stage"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { num } from "@/lib/format"
import { STAGE_TEXT } from "@/lib/rotation"
import type { Industry, Stock } from "@/lib/schemas"

/** How the share's industry does, where the share stands in it, and its strongest others. */
export function IndustryCard({ industry, stock }: { industry: Industry; stock: Stock }) {
  const place = industry.spread.filter((rs) => rs > stock.rs).length + 1
  const peers = industry.leaders.filter((p) => p.ticker !== stock.ticker).slice(0, 6)
  return (
    <div className="flex flex-col gap-5">
      <dl className="grid grid-cols-3 gap-4 text-sm">
        <div className="flex flex-col gap-0.5">
          <dt className="text-xs text-muted-foreground">흐름</dt>
          <dd className="font-semibold"><StageMark stage={industry.stage} /></dd>
          <dd className="text-xs text-muted-foreground">{STAGE_TEXT[industry.stage]}</dd>
        </div>
        <div className="flex flex-col gap-0.5">
          <dt className="text-xs text-muted-foreground">업종 RS</dt>
          <dd className="font-semibold tabular-nums">{num(industry.rs)}</dd>
          <dd className="text-xs text-muted-foreground tabular-nums">한 달 전 {num(industry.rs_month_ago)}</dd>
        </div>
        <div className="flex flex-col gap-0.5">
          <dt className="text-xs text-muted-foreground">3개월 수익률</dt>
          <dd className="font-semibold"><Signed value={industry.return_3m} /></dd>
          <dd className="text-xs text-muted-foreground">1개월 <Signed value={industry.return_1m} /></dd>
        </div>
      </dl>
      <div className="flex flex-col gap-1.5">
        <p className="flex justify-between text-xs text-muted-foreground tabular-nums"><span>이 업종 {num(industry.stocks)}종목 중 RS <span className="font-semibold text-foreground">{place}위</span></span></p>
        <div className="relative">
          <RsSpread values={industry.spread} median={industry.rs} />
          <span aria-hidden className="absolute -top-1 size-2.5 -translate-x-1/2 rotate-45 rounded-[2px] bg-foreground ring-2 ring-background" style={{ left: `${stock.rs}%` }} />
        </div>
        <p aria-hidden className="flex flex-wrap gap-x-3 text-[0.65rem] text-muted-foreground">
          <span className="inline-flex items-center gap-1"><span className="size-1.5 rotate-45 rounded-[1px] bg-foreground" />이 종목</span>
          <span className="inline-flex items-center gap-1"><span className="h-2 w-0.5 rounded-full bg-primary" />업종 가운데 값</span>
          <span className="inline-flex items-center gap-1"><span className="h-2 w-px bg-foreground/40" />같은 업종 종목</span>
        </p>
      </div>
      {peers.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <h3 className="text-xs text-muted-foreground">이 업종에서 RS가 높은 종목</h3>
          <ul className="grid grid-cols-2 gap-x-6 gap-y-1.5 text-sm">
            {peers.map((p) => (
              <li key={p.ticker} className="flex items-baseline justify-between gap-2">
                <span className="min-w-0 truncate"><StockName name={p.name} ticker={p.ticker} /></span>
                <span className="text-xs font-semibold tabular-nums">{p.rs}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
