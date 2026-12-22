import Link from "next/link"

import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { bookStrategy, ideasData, reportedTickers, strategyData } from "@/lib/data"
import { krw, num, pct, price } from "@/lib/format"
import { waitingText } from "@/lib/sizing"

const SHOWN = 5
const NEAR = 3 // percent above the stop

function Card({ title, action, children }: { title: string; action: { href: string; label: string }; children: React.ReactNode }) {
  return (
    <article className="flex min-w-0 flex-col rounded-xl border bg-card">
      <header className="flex items-baseline justify-between gap-3 border-b px-4 py-3">
        <h3 className="text-sm font-semibold">{title}</h3>
        <Link href={action.href} className="tap-area shrink-0 text-xs text-muted-foreground underline-offset-4 hover:underline">{action.label}</Link>
      </header>
      {children}
    </article>
  )
}

/** The strategy that follows the clubs' reports: how it has done, what it trades next, and the strongest shares they cover. */
export function ReportStrategy() {
  const { portfolio: book } = strategyData
  const steady = ideasData.lists.find((l) => l.key === "steady")!
  const strong = steady.trend?.up ? steady.items.filter((i) => i.rs != null) : steady.waiting
  const signals = ideasData.lists.find((l) => l.key === "signal")!.items
  const leaving = book.positions.filter((p) => p.exit_pending)
  const near = book.positions.filter((p) => !p.exit_pending && p.to_stop_pct != null && p.to_stop_pct <= NEAR)
  const best = [...book.positions].sort((a, b) => b.return_pct - a.return_pct).slice(0, SHOWN)
  const trades = [
    ...leaving.map((p) => ({ side: "매도", name: p.name, ticker: p.ticker, note: "손절가 이탈" })),
    ...signals.map((s) => ({ side: "매수", name: s.name, ticker: s.ticker, note: s.reason })),
  ]
  const facts = [
    { label: "누적 수익률", value: <Signed value={book.return_pct} />, detail: `${book.start.slice(0, 4)}년부터, 백테스트` },
    { label: "연 수익률(CAGR)", value: <Signed value={bookStrategy.full.cagr_pct} />, detail: `MDD ${pct(bookStrategy.full.mdd_pct)}` },
    { label: "보유", value: `${num(book.positions.length)}종목`, detail: `주식 ${pct(book.stocks_weight_pct, 0, false)}, 평가액 ${krw(book.nav_krw)}` },
  ]

  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-xl border bg-card">
        <div className="flex flex-col gap-1.5 px-5 pt-5">
          <h3 className="text-2xl font-bold tracking-tight">{bookStrategy.name}</h3>
          <p className="max-w-3xl text-sm/relaxed break-keep text-muted-foreground">{bookStrategy.rule}</p>
        </div>
        <dl className="grid gap-x-8 gap-y-4 px-5 py-5 sm:grid-cols-3">
          {facts.map((f) => (
            <div key={f.label} className="flex flex-col gap-0.5">
              <dt className="text-xs text-muted-foreground">{f.label}</dt>
              <dd className="text-3xl font-bold tracking-tight tabular-nums">{f.value}</dd>
              <dd className="text-xs text-muted-foreground tabular-nums">{f.detail}</dd>
            </div>
          ))}
        </dl>
        <div className="border-t px-5 py-4">
          <h4 className="mb-2 text-xs text-muted-foreground">다음 거래일 매매</h4>
          {trades.length ? (
            <ul className="flex flex-col gap-1.5">
              {trades.map((t) => (
                <li key={`${t.side}-${t.ticker}`} className="flex flex-wrap items-baseline gap-x-2.5 text-sm">
                  <span className={t.side === "매수" ? "font-semibold text-up" : "font-semibold text-down"}>{t.side}</span>
                  <span className="font-medium"><StockName name={t.name} ticker={t.ticker} linked={reportedTickers.has(t.ticker)} /></span>
                  <span className="text-xs text-muted-foreground">{t.note}</span>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm font-medium">없음. 보유 종목을 유지합니다.</p>}
          {near.length > 0 && <p className="mt-2 text-xs text-muted-foreground">손절가까지 {NEAR}% 이내: {near.map((p) => p.name).join(", ")}</p>}
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card title="리포트 종목 중 RS 상위" action={{ href: "/ideas?list=steady", label: "몇 주 살지 보기" }}>
          <ol className="divide-y">
            {strong.slice(0, SHOWN).map((s) => (
              <li key={s.ticker} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
                <span className="flex min-w-0 flex-col">
                  <span className="truncate font-medium"><StockName name={s.name} ticker={s.ticker} linked={reportedTickers.has(s.ticker)} /></span>
                  <span className="truncate text-xs text-muted-foreground">{s.reason}</span>
                </span>
                <span className="flex shrink-0 flex-col items-end tabular-nums">
                  <span className="font-semibold">RS {s.rs}</span>
                  <span className="text-xs text-muted-foreground">{price(s.price, s.market)}</span>
                </span>
              </li>
            ))}
          </ol>
          {!steady.trend?.up && <p className="mt-auto border-t px-4 py-2.5 text-xs/relaxed break-keep text-muted-foreground">하락장이라 지금은 올웨더를 보유합니다. 위 종목은 {waitingText(steady)}</p>}
        </Card>
        <Card title="보유 종목 중 수익률 상위" action={{ href: "/portfolio", label: `${num(book.positions.length)}종목 모두 보기` }}>
          <ol className="divide-y">
            {best.map((p) => (
              <li key={p.ticker} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
                <span className="flex min-w-0 flex-col">
                  <span className="truncate font-medium"><StockName name={p.name} ticker={p.ticker} linked={reportedTickers.has(p.ticker)} /></span>
                  <span className="text-xs text-muted-foreground tabular-nums">손절가 {price(p.stop, p.market)}</span>
                </span>
                <span className="flex shrink-0 flex-col items-end tabular-nums">
                  <Signed value={p.return_pct} className="font-semibold" />
                  <span className="text-xs text-muted-foreground">비중 {pct(p.weight_pct, 1, false)}</span>
                </span>
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </div>
  )
}
