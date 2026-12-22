import { IconAlertTriangle } from "@tabler/icons-react"
import type { Metadata } from "next"
import Link from "next/link"
import { Alert, AlertTitle } from "@workspace/ui/components/alert"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@workspace/ui/components/tabs"

import { AccountSection } from "@/components/account/account-section"
import { KpiList } from "@/components/kpi"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { WealthExplorer } from "@/components/strategy/wealth-explorer"
import { bookStrategy, clubLabel, reportedTickers, strategyData } from "@/lib/data"
import { date, krw, num, pct, price, ratio } from "@/lib/format"

export const metadata: Metadata = {
  title: "전략",
  description: "학회 매수 리포트로 만든 전략의 백테스트와 모델 포트폴리오.",
}

const SCENARIO: Record<string, string> = {
  baseline: "기본",
  exclude_top_1: "수익 1위 종목 제외",
  exclude_top_3: "수익 상위 3종목 제외",
  exclude_top_5: "수익 상위 5종목 제외",
  delay_1: "매수 1거래일 지연",
  delay_3: "매수 3거래일 지연",
  delay_5: "매수 5거래일 지연",
}
const FORWARD_STATUS = { tracking: "보유", pending: "매수 대기", unavailable: "시세 없음" } as const
const RECENT_SIGNALS = 10
const years = (p: { start: string; end: string }) => `${p.start.slice(0, 4)}~${p.end.slice(0, 4)}`

export default function StrategyPage() {
  const d = strategyData
  const { portfolio: book, wealth, account, robustness, costs } = d
  const benchmarks = Object.entries(wealth.benchmarks).map(([key, b]) => ({ key, label: b.label, values: b.values }))
  // Equal to two decimals: the one the model book follows comes first.
  const ranked = [...d.strategies].sort((a, b) => b.in_sample.sharpe - a.in_sample.sharpe || Number(b.key === d.headline) - Number(a.key === d.headline))
  const pending = [
    ...book.positions.filter((p) => p.exit_pending).map((p) => ({ side: "매도", name: p.name, ticker: p.ticker, note: "손절가 이탈" })),
    ...book.buy_candidates.map((b) => ({ side: "매수", name: b.name, ticker: b.ticker, note: b.reason })),
  ]
  const nearStop = book.positions.filter((p) => !p.exit_pending && p.to_stop_pct != null && p.to_stop_pct <= 3)
  const accountStrategy = d.strategies.find((s) => s.key === account?.strategy)
  const significant = d.strategies.filter((s) => s.deflated_significant).length
  const forward = d.forward.summary

  return (
    <>
      <PageHeader
        title="리포트 추종 전략"
        description="학회 매수 리포트로 운용하는 전략의 백테스트입니다. 같은 금액을 지수에 적립했을 때와 비교합니다."
        meta={<>{date(d.as_of)} 종가 기준. <Link href="/lab" className="tap-area underline underline-offset-4">실험과 과최적화 검사 보기</Link></>}
      />

      <Section id="top" className="mt-0" title="전략 성적" description={`표본 내(${years(ranked[0]!.in_sample)}) 샤프 비율 순. 적립 대비는 최종 평가액 배수입니다.`}>
        <ol className="grid gap-3 md:grid-cols-2">
          {ranked.map((s) => (
            <li key={s.key} className="flex flex-col gap-3 rounded-xl border bg-card p-4">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="font-semibold tracking-tight">{s.name}</h3>
                {s.key === book.strategy && <a href="#portfolio" className="tap-area text-xs text-muted-foreground underline-offset-2 hover:underline">모델 포트폴리오</a>}
              </div>
              <p className="text-xs/relaxed break-keep text-muted-foreground">{s.rule}</p>
              <dl className="grid grid-cols-3 gap-2">
                <div className="flex flex-col gap-0.5">
                  <dt className="text-xs text-muted-foreground">CAGR</dt>
                  <dd className="text-lg font-semibold"><Signed value={s.full.cagr_pct} /></dd>
                </div>
                <div className="flex flex-col gap-0.5">
                  <dt className="text-xs text-muted-foreground">MDD</dt>
                  <dd className="text-lg font-semibold tabular-nums">{pct(s.full.mdd_pct)}</dd>
                </div>
                <div className="flex flex-col gap-0.5">
                  <dt className="text-xs text-muted-foreground">샤프 (표본 내 / 외)</dt>
                  <dd className="text-lg font-semibold tabular-nums">
                    {s.in_sample.sharpe.toFixed(2)}
                    <span className="text-sm font-normal text-muted-foreground"> / {s.out_of_sample.sharpe.toFixed(2)}</span>
                  </dd>
                </div>
              </dl>
              <dl className="mt-auto grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 border-t pt-3 text-xs">
                {benchmarks.map((b) => {
                  const vs = s.vs_dca[b.key]
                  return (
                    <div key={b.key} className="contents">
                      <dt className="text-muted-foreground">{b.label} 적립 대비</dt>
                      <dd className={vs != null && vs >= 1 ? "text-right font-semibold tabular-nums" : "text-right tabular-nums"}>{ratio(vs)}</dd>
                    </div>
                  )
                })}
              </dl>
            </li>
          ))}
        </ol>
      </Section>

      <Section
        id="wealth"
        title="적립식 비교"
        description="1,000만원으로 시작해 매월 100만원, 2년마다 100만원씩 늘려 적립합니다. 지수는 배당 재투자 ETF(QQQ, SPY, KODEX 200)이며 모두 원화 기준입니다."
      >
        <WealthExplorer
          dates={wealth.dates}
          contributed={wealth.contributed}
          benchmarks={benchmarks}
          strategies={d.strategies.map((s) => ({ key: s.key, label: s.name, family: s.family, values: wealth.strategies[s.key] ?? [] }))}
          families={d.families}
          initial={ranked.map((s) => s.key)}
        />
      </Section>

      <Section
        id="portfolio"
        title="모델 포트폴리오"
        description={`${bookStrategy.name} 전략의 백테스트 포트폴리오입니다. ${date(book.start)} ${krw(book.initial_krw)}으로 시작했고, 실제 계좌가 아닙니다.`}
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

      <Section id="yearly" title="연도별 수익률" description={`${d.yearly.years.at(-1)}년은 ${date(d.as_of)}까지입니다.`}>
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">전략별 연도별 수익률</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">전략</TableHead>
                {d.yearly.years.map((y) => <TableHead key={y} scope="col" className="text-right tabular-nums">{y}</TableHead>)}
              </TableRow>
            </TableHeader>
            <TableBody>
              {ranked.map((s) => (
                <TableRow key={s.key}>
                  <th scope="row" className="p-2 text-left font-medium whitespace-nowrap">{s.name}</th>
                  {d.yearly.years.map((y) => <TableCell key={y} className="text-right"><Signed value={d.yearly.returns[s.key]?.[String(y)]} /></TableCell>)}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section
        id="robustness"
        title="민감도"
        description={`모델 포트폴리오에서 수익 상위 종목을 빼거나 매수를 늦춘 결과입니다. 수익 상위 5종목이 전체 이익의 ${pct(robustness.top5_positive_pnl_share_pct, 1, false)}를 차지합니다.`}
      >
        <div className="max-w-2xl rounded-xl border">
          <Table>
            <TableCaption className="sr-only">모델 포트폴리오의 민감도</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">조건</TableHead>
                <TableHead scope="col" className="text-right">CAGR</TableHead>
                <TableHead scope="col" className="text-right">MDD</TableHead>
                <TableHead scope="col" className="text-right">샤프</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {robustness.scenarios.map((s) => (
                <TableRow key={s.id}>
                  <th scope="row" className="p-2 text-left font-medium">{SCENARIO[s.id] ?? s.id}</th>
                  <TableCell className="text-right"><Signed value={s.cagr_pct} /></TableCell>
                  <TableCell className="text-right tabular-nums">{pct(s.mdd_pct)}</TableCell>
                  <TableCell className="text-right tabular-nums">{s.sharpe.toFixed(2)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section id="method" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed break-keep text-muted-foreground">
          <li>매도 시 거래세 {pct(costs.sell_tax_pct, 2, false)}, 매매 시 수수료와 슬리피지 {pct(costs.friction_pct, 2, false)}를 반영했습니다. 현금 이자는 연 {num(costs.cash_yield_pct)}%입니다.</li>
          <li>여러 전략을 시험해 고른 결과라 샤프 비율이 실제보다 높을 수 있습니다. 이를 보정하면 통계적으로 유의한 전략은 {d.strategies.length}개 중 {significant}개입니다.</li>
          <li>표본 외({years(ranked[0]!.out_of_sample)}) 성적도 연구하면서 이미 확인한 값입니다.</li>
        </ul>
      </Section>
    </>
  )
}
