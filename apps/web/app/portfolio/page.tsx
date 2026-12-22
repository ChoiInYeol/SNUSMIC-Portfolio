import { IconAlertTriangle } from "@tabler/icons-react"
import type { Metadata } from "next"
import { Alert, AlertTitle } from "@workspace/ui/components/alert"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@workspace/ui/components/tabs"

import { AccountSection } from "@/components/account/account-section"
import { KpiList } from "@/components/kpi"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { bookStrategy, clubLabel, reportedTickers, strategyData } from "@/lib/data"
import { date, krw, num, pct, price } from "@/lib/format"

export const metadata: Metadata = {
  title: "보유",
  description: "대표 전략의 모델 포트폴리오와 모의 계좌, 공개한 신호의 성적.",
}

const FORWARD_STATUS = { tracking: "보유", pending: "매수 대기", unavailable: "시세 없음" } as const
const RECENT_SIGNALS = 10
export default function PortfolioPage() {
  const d = strategyData
  const { portfolio: book, account } = d
  const pending = [
    ...book.positions.filter((p) => p.exit_pending).map((p) => ({ side: "매도", name: p.name, ticker: p.ticker, note: "손절가 이탈" })),
    ...book.buy_candidates.map((b) => ({ side: "매수", name: b.name, ticker: b.ticker, note: b.reason })),
  ]
  const nearStop = book.positions.filter((p) => !p.exit_pending && p.to_stop_pct != null && p.to_stop_pct <= 3)
  const accountStrategy = d.strategies.find((s) => s.key === account?.strategy)
  const forward = d.forward.summary

  return (
    <>
      <PageHeader title="보유" description={`대표 전략 ${bookStrategy.name}의 보유 종목과 매매 내역입니다. 실제 계좌가 아닙니다.`} meta={`${date(d.as_of)} 종가 기준`} />

      <Section
        id="portfolio"
        className="mt-0"
        title="모델 포트폴리오"
        description={`${date(book.start)} ${krw(book.initial_krw)}으로 시작한 백테스트 포트폴리오입니다.`}
      >
        {book.stale && (
          <Alert className="mb-4">
            <IconAlertTriangle aria-hidden />
            <AlertTitle>{date(book.as_of)} 이후 갱신되지 않았습니다</AlertTitle>
          </Alert>
        )}
        <KpiList
          className="mb-4 lg:grid-cols-3"
          items={[
            { label: "평가액", value: krw(book.nav_krw), detail: <>누적 <Signed value={book.return_pct} /></> },
            { label: "보유 종목", value: `${book.slots.open}종목`, detail: `최대 ${book.slots.max_positions}종목` },
            {
              label: "주식 비중", value: pct(book.stocks_weight_pct, 0, false),
              detail: `${book.parking_name} ${pct(book.parked_weight_pct, 1, false)}, 현금 ${pct(book.cash_weight_pct, 1, false)}`,
            },
          ]}
        />
        <Tabs defaultValue="positions">
          <TabsList>
            <TabsTrigger value="positions">보유 {book.positions.length}</TabsTrigger>
            <TabsTrigger value="pending">매매 대기 {pending.length}</TabsTrigger>
            <TabsTrigger value="fills">최근 체결</TabsTrigger>
          </TabsList>
          <TabsContent value="positions" className="mt-3">
            <div className="rounded-xl border">
              <Table>
                <TableCaption className="sr-only">보유 종목</TableCaption>
                <TableHeader>
                  <TableRow>
                    <TableHead scope="col">종목</TableHead>
                    <TableHead scope="col" className="text-right">수익률</TableHead>
                    <TableHead scope="col" className="text-right">비중</TableHead>
                    <TableHead scope="col" className="text-right">현재가</TableHead>
                    <TableHead scope="col" className="text-right">손절가</TableHead>
                    <TableHead scope="col" className="text-right">매수가</TableHead>
                    <TableHead scope="col">매수일</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {book.positions.map((p) => (
                    <TableRow key={`${p.market}-${p.ticker}`}>
                      <th scope="row" className="p-2 text-left font-medium whitespace-nowrap"><StockName name={p.name} ticker={p.ticker} linked={reportedTickers.has(p.ticker)} /></th>
                      <TableCell className="text-right"><Signed value={p.return_pct} /></TableCell>
                      <TableCell className="text-right tabular-nums">{pct(p.weight_pct, 1, false)}</TableCell>
                      <TableCell className="text-right whitespace-nowrap tabular-nums">{price(p.price, p.market)}</TableCell>
                      <TableCell className="text-right whitespace-nowrap tabular-nums">{p.exit_pending ? "매도 대기" : price(p.stop, p.market)}</TableCell>
                      <TableCell className="text-right whitespace-nowrap tabular-nums">{price(p.entry_price, p.market)}</TableCell>
                      <TableCell className="whitespace-nowrap tabular-nums">{date(p.entry_date)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
            {nearStop.length > 0 && <p className="mt-2 text-xs text-muted-foreground">손절가까지 3% 이내: {nearStop.map((p) => p.name).join(", ")}</p>}
          </TabsContent>
          <TabsContent value="pending" className="mt-3">
            {pending.length === 0 ? (
              <p className="rounded-xl border p-4 text-sm text-muted-foreground">다음 거래일 매매가 없습니다.</p>
            ) : (
              <ul className="flex flex-col divide-y rounded-xl border">
                {pending.map((o) => (
                  <li key={`${o.side}-${o.ticker}`} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 p-3 text-sm">
                    <span className={o.side === "매수" ? "font-semibold text-up" : "font-semibold text-down"}>{o.side}</span>
                    <span className="font-medium"><StockName name={o.name} ticker={o.ticker} linked={reportedTickers.has(o.ticker)} /></span>
                    <span className="text-xs text-muted-foreground">{o.note}</span>
                  </li>
                ))}
              </ul>
            )}
          </TabsContent>
          <TabsContent value="fills" className="mt-3">
            {!book.fills_available || book.fills.length === 0 ? (
              <p className="rounded-xl border p-4 text-sm text-muted-foreground">
                {book.fills_available ? "최근 체결이 없습니다." : "비중을 매달 조정하는 전략이라 체결 내역이 없습니다."}
              </p>
            ) : (
              <div className="rounded-xl border">
                <Table>
                  <TableCaption className="sr-only">최근 체결 내역</TableCaption>
                  <TableHeader>
                    <TableRow>
                      <TableHead scope="col">체결일</TableHead>
                      <TableHead scope="col">구분</TableHead>
                      <TableHead scope="col">종목</TableHead>
                      <TableHead scope="col" className="text-right">체결가</TableHead>
                      <TableHead scope="col" className="text-right">실현 수익률</TableHead>
                      <TableHead scope="col">사유</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {book.fills.map((f) => (
                      <TableRow key={`${f.date}-${f.side}-${f.market}-${f.ticker}`}>
                        <TableCell className="whitespace-nowrap tabular-nums">{date(f.date)}</TableCell>
                        <TableCell>{f.side === "buy" ? "매수" : "매도"}</TableCell>
                        <th scope="row" className="p-2 text-left font-medium whitespace-nowrap"><StockName name={f.name} ticker={f.ticker} linked={reportedTickers.has(f.ticker)} /></th>
                        <TableCell className="text-right whitespace-nowrap tabular-nums">{price(f.price, f.market)}</TableCell>
                        <TableCell className="text-right">{f.side === "sell" ? <Signed value={f.return_pct} /> : <span className="text-muted-foreground">–</span>}</TableCell>
                        <TableCell className="whitespace-nowrap text-muted-foreground">{f.reason}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </TabsContent>
        </Tabs>
      </Section>

      {account && accountStrategy && <AccountSection account={account} strategyName={accountStrategy.name} />}

      <Section
        id="forward"
        title="공개 신호 성적"
        description={`${date(forward.first_snapshot)}부터 공개한 매수 신호를 다음 거래일 시가에 매수해 계속 보유한 수익률입니다. 비용, 환율, 손절은 반영하지 않았습니다.`}
      >
        <KpiList
          className="mb-4 lg:grid-cols-3"
          items={[
            { label: "매수 신호", value: `${num(forward.n_signals)}건`, detail: `매수 대기 ${num(forward.n_pending)}건, 시세 없음 ${num(forward.n_unavailable)}건` },
            { label: "평균 수익률", value: <Signed value={forward.avg_return_pct} />, detail: `최고 ${pct(forward.best_pct)}, 최저 ${pct(forward.worst_pct)}` },
            { label: "승률", value: pct(forward.win_rate_pct, 1, false), detail: `보유 중 ${num(forward.n_tracking)}건 기준` },
          ]}
        />
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">최근 매수 신호와 이후 수익률</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">최근 신호</TableHead>
                <TableHead scope="col">종목</TableHead>
                <TableHead scope="col">학회</TableHead>
                <TableHead scope="col" className="text-right">매수가</TableHead>
                <TableHead scope="col" className="text-right">수익률</TableHead>
                <TableHead scope="col">상태</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {d.forward.entries.slice(0, RECENT_SIGNALS).map((e) => (
                <TableRow key={`${e.signal_date}-${e.market}-${e.ticker}`}>
                  <TableCell className="whitespace-nowrap tabular-nums">{date(e.signal_date)}</TableCell>
                  <th scope="row" className="p-2 text-left font-medium whitespace-nowrap"><StockName name={e.name} ticker={e.ticker} linked={reportedTickers.has(e.ticker)} /></th>
                  <TableCell className="whitespace-nowrap">{e.trigger_schools.map(clubLabel).join(", ")}</TableCell>
                  <TableCell className="text-right whitespace-nowrap tabular-nums">{price(e.entry_price, e.market)}</TableCell>
                  <TableCell className="text-right"><Signed value={e.return_pct} /></TableCell>
                  <TableCell className="whitespace-nowrap text-muted-foreground">{FORWARD_STATUS[e.status]}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>
    </>
  )
}
