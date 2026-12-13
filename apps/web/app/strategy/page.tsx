import type { Metadata } from "next"
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@workspace/ui/components/table"
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@workspace/ui/components/tabs"

import { LineChart } from "@/components/charts/line-chart"
import { KpiList } from "@/components/kpi"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { NavCompare } from "@/components/strategy/nav-compare"
import { StrategyTable } from "@/components/strategy/strategy-table"
import { VerdictBadge } from "@/components/verdict-badge"
import { clubLabel, headline, strategyData } from "@/lib/data"
import { date, krw, num, pct, price, ratio } from "@/lib/format"

export const metadata: Metadata = { title: "전략" }

const BENCH_COLORS = [
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
]
const SCENARIO: Record<string, string> = {
  baseline: "기본 실행",
  exclude_top_1: "최고 수익 종목 1개 제외",
  exclude_top_3: "최고 수익 종목 3개 제외",
  exclude_top_5: "최고 수익 종목 5개 제외",
  delay_1: "진입 1거래일 지연",
  delay_3: "진입 3거래일 지연",
  delay_5: "진입 5거래일 지연",
}
const FORWARD_STATUS = {
  tracking: "추적 중",
  pending: "진입 대기",
  unavailable: "시세 없음",
} as const

export default function StrategyPage() {
  const d = strategyData
  const h = headline
  const book = d.portfolio
  const wealth = d.wealth
  const benchmarks = Object.entries(wealth.benchmarks)
  const finalContributed = wealth.contributed.at(-1) ?? 0
  const curated = d.strategies.filter((s) => s.curated)
  const pending = [
    ...book.positions
      .filter((p) => p.exit_pending)
      .map((p) => ({
        key: `sell-${p.ticker}`,
        side: "매도",
        name: p.name,
        ticker: p.ticker,
        note: "종가가 스탑 아래로 내려가 다음 시가에 청산",
      })),
    ...book.buy_candidates.map((b) => ({
      key: `buy-${b.ticker}`,
      side: "매수",
      name: b.name,
      ticker: b.ticker,
      note: b.reason,
    })),
  ]
  const nearStop = book.positions.filter(
    (p) => !p.exit_pending && p.to_stop_pct != null && p.to_stop_pct <= 3
  )

  return (
    <>
      <PageHeader
        title="리포트를 따라 사면"
        description={`학회 매수 리포트가 나오면 다음 날 시가에 사고, 규칙에 따라 파는 전략 ${d.strategies.length}개를 같은 데이터로 백테스트합니다. 대표 전략은 표본 내(${d.periods.in_sample}) 샤프 비율이 가장 높은 채택 전략이며, 표본 외(${d.periods.out_of_sample}) 성적은 선택에 쓰지 않습니다.`}
        meta={`평가일 ${date(d.as_of)}`}
      />

      <section aria-labelledby="headline-title" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center gap-2">
          <h2
            id="headline-title"
            className="text-lg font-semibold tracking-tight"
          >
            {h.name}
          </h2>
          <VerdictBadge verdict={h.verdict} title={h.verdict_reason} />
        </div>
        <p className="max-w-3xl text-sm/relaxed text-muted-foreground">
          {h.rule}
        </p>
        <KpiList
          items={[
            {
              label: "연복리",
              value: <Signed value={h.full.cagr_pct} />,
              detail: `${date(h.full.start)}부터 누적 ${pct(h.full.total_return_pct, 0)}`,
            },
            {
              label: "샤프 비율",
              value: h.full.sharpe.toFixed(2),
              detail: `표본 내 ${h.in_sample.sharpe.toFixed(2)} · 표본 외 ${h.out_of_sample.sharpe.toFixed(2)}`,
            },
            {
              label: "최대 낙폭",
              value: pct(h.full.mdd_pct),
              detail: `표본 외 구간 ${pct(h.out_of_sample.mdd_pct)}`,
            },
            {
              label: "KOSPI 적립식 대비",
              value: ratio(h.vs_kospi_dca),
              detail: `올웨더 적립식 대비 ${ratio(h.vs_allweather_dca)}`,
            },
          ]}
        />
      </section>

      <Section
        id="wealth"
        title="매달 적립했다면"
        description={`${wealth.schedule} 같은 금액을 각 지수에 넣었을 때와 비교합니다. 미국 자산은 원화로 환산했습니다.`}
      >
        <div className="rounded-xl border p-4">
          <LineChart
            dates={wealth.dates}
            unit="krw"
            label={`${h.name}과 지수 적립식의 평가액`}
            series={[
              {
                key: "strategy",
                label: h.name,
                color: "var(--chart-1)",
                values: wealth.strategies[h.key] ?? [],
                emphasis: true,
              },
              ...benchmarks.map(([key, b], i) => ({
                key,
                label: `${b.label} 적립`,
                color: BENCH_COLORS[i] ?? "var(--chart-muted)",
                values: b.values,
              })),
              {
                key: "contributed",
                label: "넣은 돈",
                color: "var(--chart-muted)",
                values: wealth.contributed,
                dashed: true,
              },
            ]}
          />
        </div>
        <div className="mt-3 rounded-xl border">
          <Table>
            <TableCaption className="sr-only">적립식 최종 평가액</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">
                  {date(wealth.dates.at(-1))} 기준
                </TableHead>
                <TableHead scope="col" className="text-right">
                  평가액
                </TableHead>
                <TableHead scope="col" className="text-right">
                  넣은 돈 대비
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {[
                {
                  key: h.key,
                  label: h.name,
                  value: wealth.strategies[h.key]?.at(-1) ?? 0,
                },
                ...benchmarks.map(([key, b]) => ({
                  key,
                  label: `${b.label} 적립`,
                  value: b.values.at(-1) ?? 0,
                })),
              ].map((r) => (
                <TableRow key={r.key}>
                  <th scope="row" className="p-2 text-left font-medium">
                    {r.label}
                  </th>
                  <TableCell className="text-right tabular-nums">
                    {krw(r.value)}
                  </TableCell>
                  <TableCell className="text-right">
                    <Signed
                      value={
                        finalContributed
                          ? (r.value / finalContributed - 1) * 100
                          : null
                      }
                    />
                  </TableCell>
                </TableRow>
              ))}
              <TableRow>
                <th
                  scope="row"
                  className="p-2 text-left font-normal text-muted-foreground"
                >
                  넣은 돈
                </th>
                <TableCell className="text-right text-muted-foreground tabular-nums">
                  {krw(finalContributed)}
                </TableCell>
                <TableCell />
              </TableRow>
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section
        id="portfolio"
        title="모델 포트폴리오"
        description={`${date(book.start)}에 ${krw(book.initial_krw)}으로 시작한 대표 전략의 장부. 소수점 주식을 허용하는 모델이며 실제 계좌가 아닙니다.`}
      >
        <KpiList
          className="mb-4"
          items={[
            {
              label: "평가액",
              value: krw(book.nav_krw),
              detail: (
                <>
                  누적 <Signed value={book.return_pct} />
                </>
              ),
            },
            {
              label: "보유 종목",
              value: `${book.slots.open}종목`,
              detail: `최대 ${book.slots.max_positions}종목`,
            },
            {
              label: "자산 배분",
              value: pct(book.stocks_weight_pct, 0, false),
              detail: `주식 · ${book.parking_name} ${pct(book.parked_weight_pct, 1, false)} · 현금 ${pct(book.cash_weight_pct, 1, false)}`,
            },
            {
              label: "KOSPI 200일선",
              value: book.regime
                ? book.regime.state === "ON"
                  ? "위"
                  : "아래"
                : "–",
              detail: book.regime
                ? `${num(book.regime.kospi_close, 2)} / ${num(book.regime.kospi_ma200, 2)} · ${book.regime.applies ? "이 전략에 적용" : "참고용"}`
                : undefined,
            },
          ]}
        />
        <Tabs defaultValue="positions">
          <TabsList>
            <TabsTrigger value="positions">
              보유 {book.positions.length}
            </TabsTrigger>
            <TabsTrigger value="pending">
              매매 대기 {pending.length}
            </TabsTrigger>
            <TabsTrigger value="fills">최근 체결</TabsTrigger>
          </TabsList>
          <TabsContent value="positions" className="mt-3">
            <div className="rounded-xl border">
              <Table>
                <TableCaption className="sr-only">보유 종목</TableCaption>
                <TableHeader>
                  <TableRow>
                    <TableHead scope="col">종목</TableHead>
                    <TableHead scope="col">진입일</TableHead>
                    <TableHead scope="col" className="text-right">
                      진입가
                    </TableHead>
                    <TableHead scope="col" className="text-right">
                      현재가
                    </TableHead>
                    <TableHead scope="col" className="text-right">
                      비중
                    </TableHead>
                    <TableHead scope="col" className="text-right">
                      수익률
                    </TableHead>
                    <TableHead scope="col" className="text-right">
                      평가손익
                    </TableHead>
                    <TableHead scope="col" className="text-right">
                      스탑까지
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {book.positions.map((p) => (
                    <TableRow key={`${p.market}-${p.ticker}`}>
                      <th
                        scope="row"
                        className="p-2 text-left font-medium whitespace-nowrap"
                      >
                        {p.name}{" "}
                        <span className="text-[0.7rem] font-normal text-muted-foreground">
                          {p.ticker}
                        </span>
                      </th>
                      <TableCell className="whitespace-nowrap tabular-nums">
                        {date(p.entry_date)}
                      </TableCell>
                      <TableCell className="text-right whitespace-nowrap tabular-nums">
                        {price(p.entry_price, p.market)}
                      </TableCell>
                      <TableCell className="text-right whitespace-nowrap tabular-nums">
                        {price(p.price, p.market)}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {pct(p.weight_pct, 1, false)}
                      </TableCell>
                      <TableCell className="text-right">
                        <Signed value={p.return_pct} />
                      </TableCell>
                      <TableCell className="text-right whitespace-nowrap tabular-nums">
                        {krw(p.pnl_krw)}
                      </TableCell>
                      <TableCell className="text-right whitespace-nowrap tabular-nums">
                        {p.exit_pending
                          ? "청산 대기"
                          : pct(p.to_stop_pct, 1, false)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
            {nearStop.length > 0 && (
              <p className="mt-2 text-xs text-muted-foreground">
                스탑까지 3% 이내: {nearStop.map((p) => p.name).join(", ")}
              </p>
            )}
          </TabsContent>
          <TabsContent value="pending" className="mt-3">
            {pending.length === 0 ? (
              <p className="rounded-xl border p-4 text-sm text-muted-foreground">
                {date(book.as_of)} 종가 기준으로 다음 시가에 낼 주문이 없습니다.
              </p>
            ) : (
              <ul className="flex flex-col divide-y rounded-xl border">
                {pending.map((o) => (
                  <li
                    key={o.key}
                    className="flex flex-wrap items-baseline gap-x-3 gap-y-1 p-3 text-sm"
                  >
                    <span className="font-semibold">{o.side}</span>
                    <span className="font-medium">
                      {o.name}{" "}
                      <span className="text-xs font-normal text-muted-foreground">
                        {o.ticker}
                      </span>
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {o.note}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </TabsContent>
          <TabsContent value="fills" className="mt-3">
            {!book.fills_available ? (
              <p className="rounded-xl border p-4 text-sm text-muted-foreground">
                이 전략은 보유 비중을 달마다 다시 맞추거나 일부만 팔기 때문에
                매수 한 번과 매도 한 번으로 이어지는 체결 장부가 없습니다. 보유
                종목과 평가액은 위와 같습니다.
              </p>
            ) : book.fills.length === 0 ? (
              <p className="rounded-xl border p-4 text-sm text-muted-foreground">
                최근 체결이 없습니다.
              </p>
            ) : (
              <div className="rounded-xl border">
                <Table>
                  <TableCaption className="sr-only">
                    최근 체결 내역
                  </TableCaption>
                  <TableHeader>
                    <TableRow>
                      <TableHead scope="col">체결일</TableHead>
                      <TableHead scope="col">구분</TableHead>
                      <TableHead scope="col">종목</TableHead>
                      <TableHead scope="col" className="text-right">
                        체결가
                      </TableHead>
                      <TableHead scope="col" className="text-right">
                        실현 수익률
                      </TableHead>
                      <TableHead scope="col">사유</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {book.fills.map((f) => (
                      <TableRow
                        key={`${f.date}-${f.side}-${f.market}-${f.ticker}`}
                      >
                        <TableCell className="whitespace-nowrap tabular-nums">
                          {date(f.date)}
                        </TableCell>
                        <TableCell>
                          {f.side === "buy" ? "매수" : "매도"}
                        </TableCell>
                        <th
                          scope="row"
                          className="p-2 text-left font-medium whitespace-nowrap"
                        >
                          {f.name}{" "}
                          <span className="text-[0.7rem] font-normal text-muted-foreground">
                            {f.ticker}
                          </span>
                        </th>
                        <TableCell className="text-right whitespace-nowrap tabular-nums">
                          {price(f.price, f.market)}
                        </TableCell>
                        <TableCell className="text-right">
                          {f.side === "sell" ? (
                            <Signed value={f.return_pct} />
                          ) : (
                            <span className="text-muted-foreground">–</span>
                          )}
                        </TableCell>
                        <TableCell className="min-w-48 text-[0.7rem] text-muted-foreground">
                          {f.reason}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </TabsContent>
        </Tabs>
      </Section>

      <Section
        id="compare"
        title="전략 비교"
        description={`판정 기준: ${d.notes.verdict_rules}`}
      >
        <StrategyTable strategies={d.strategies} headline={d.headline} />
      </Section>

      <Section
        id="curves"
        title="수익 곡선"
        description="시작 금액을 1로 놓은 주간 평가액. 대표 전략과 다른 전략 하나를 겹쳐 봅니다."
      >
        <div className="rounded-xl border p-4">
          <NavCompare
            dates={d.equity.dates}
            nav={d.equity.nav}
            strategies={d.strategies.map((s) => ({ key: s.key, name: s.name }))}
            headline={d.headline}
            initial={
              curated.find((s) => s.key !== d.headline)?.key ?? d.headline
            }
          />
        </div>
      </Section>

      <Section
        id="yearly"
        title="연도별 수익률"
        description="주요 전략만. 마지막 해는 평가일까지."
      >
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">
              주요 전략의 연도별 수익률
            </TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">전략</TableHead>
                {d.yearly.years.map((y) => (
                  <TableHead
                    key={y}
                    scope="col"
                    className="text-right tabular-nums"
                  >
                    {y}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {curated.map((s) => (
                <TableRow key={s.key}>
                  <th
                    scope="row"
                    className="p-2 text-left font-medium whitespace-nowrap"
                  >
                    {s.name}
                  </th>
                  {d.yearly.years.map((y) => (
                    <TableCell key={y} className="text-right">
                      <Signed value={d.yearly.returns[s.key]?.[String(y)]} />
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section
        id="forward"
        title="공개 이후 실제 성적"
        description={`${date(d.forward.summary.first_snapshot)}부터 매일 저장한 매수 신호를 이후 시세로 채점합니다. ${d.forward.method}`}
      >
        <KpiList
          className="mb-4"
          items={[
            {
              label: "매수 신호",
              value: `${num(d.forward.summary.n_signals)}건`,
              detail: `저장한 날 ${num(d.forward.summary.n_snapshots)}일`,
            },
            {
              label: "평균 수익률",
              value: <Signed value={d.forward.summary.avg_return_pct} />,
              detail: `추적 중 ${num(d.forward.summary.n_tracking)}건 기준`,
            },
            {
              label: "플러스 비율",
              value: pct(d.forward.summary.win_rate_pct, 1, false),
              detail: `최고 ${pct(d.forward.summary.best_pct)} · 최저 ${pct(d.forward.summary.worst_pct)}`,
            },
            {
              label: "진입 대기",
              value: `${num(d.forward.summary.n_pending)}건`,
              detail: `시세 없음 ${num(d.forward.summary.n_unavailable)}건`,
            },
          ]}
        />
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">
              공개 매수 신호와 이후 성적
            </TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">신호일</TableHead>
                <TableHead scope="col">종목</TableHead>
                <TableHead scope="col">학회</TableHead>
                <TableHead scope="col" className="text-right">
                  진입가
                </TableHead>
                <TableHead scope="col" className="text-right">
                  수익률
                </TableHead>
                <TableHead scope="col" className="text-right">
                  최고
                </TableHead>
                <TableHead scope="col">상태</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {d.forward.entries.map((e) => (
                <TableRow key={`${e.signal_date}-${e.market}-${e.ticker}`}>
                  <TableCell className="whitespace-nowrap tabular-nums">
                    {date(e.signal_date)}
                  </TableCell>
                  <th
                    scope="row"
                    className="p-2 text-left font-medium whitespace-nowrap"
                  >
                    {e.name}{" "}
                    <span className="text-[0.7rem] font-normal text-muted-foreground">
                      {e.ticker}
                    </span>
                  </th>
                  <TableCell className="whitespace-nowrap">
                    {e.trigger_schools.map(clubLabel).join(", ")}
                  </TableCell>
                  <TableCell className="text-right whitespace-nowrap tabular-nums">
                    {price(e.entry_price, e.market)}
                  </TableCell>
                  <TableCell className="text-right">
                    <Signed value={e.return_pct} />
                  </TableCell>
                  <TableCell className="text-right">
                    <Signed value={e.peak_pct} />
                  </TableCell>
                  <TableCell className="whitespace-nowrap">
                    {FORWARD_STATUS[e.status]}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section
        id="robustness"
        title="견고성 점검"
        description={`${d.robustness.method} 수익 상위 5종목이 전체 이익에서 차지하는 비중은 ${pct(d.robustness.top5_positive_pnl_share_pct, 1, false)}입니다.`}
      >
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">
              대표 전략의 견고성 시나리오
            </TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">시나리오</TableHead>
                <TableHead scope="col" className="text-right">
                  연복리
                </TableHead>
                <TableHead scope="col" className="text-right">
                  샤프
                </TableHead>
                <TableHead scope="col" className="text-right">
                  표본 외 샤프
                </TableHead>
                <TableHead scope="col" className="text-right">
                  최대 낙폭
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {d.robustness.scenarios.map((s) => (
                <TableRow key={s.id}>
                  <th scope="row" className="p-2 text-left font-medium">
                    {SCENARIO[s.id] ?? s.id}
                  </th>
                  <TableCell className="text-right">
                    <Signed value={s.cagr_pct} />
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {s.sharpe.toFixed(2)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {s.oos_sharpe.toFixed(2)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {pct(s.mdd_pct)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section id="method" title="방법과 한계">
        <dl className="grid gap-4 rounded-xl border p-4 text-sm sm:grid-cols-2">
          {[
            ["샤프 비율", d.notes.sharpe],
            ["비용", d.notes.costs],
            ["과최적화", d.notes.overfitting],
            ["디플레이티드 샤프", d.notes.deflated_sharpe],
            ["환율", d.notes.fx],
          ].map(([term, text]) => (
            <div key={term} className="flex flex-col gap-1">
              <dt className="font-medium">{term}</dt>
              <dd className="text-xs/relaxed text-muted-foreground">{text}</dd>
            </div>
          ))}
        </dl>
      </Section>
    </>
  )
}
