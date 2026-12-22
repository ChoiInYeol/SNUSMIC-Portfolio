import { IconAlertTriangle, IconChevronRight } from "@tabler/icons-react"
import Link from "next/link"
import { Alert, AlertTitle } from "@workspace/ui/components/alert"

import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { Scoreboard } from "@/components/strategy/scoreboard"
import { TrendState } from "@/components/trend/trend-state"
import { clubLabel, ideasData, reportsData, strategyData, trendData } from "@/lib/data"
import { date, num } from "@/lib/format"
import { LIST_TEXT } from "@/lib/sizing"
import { overdue } from "@/lib/trend"

const NAMED = 5 // shares spelled out before "외 N종목"
const names = (list: string[]) => list.length > NAMED ? `${list.slice(0, NAMED).join(", ")} 외 ${list.length - NAMED}종목` : list.join(", ")
const RECENT = 5

export default function Home() {
  const { portfolio: book, account } = strategyData
  const list = (key: string) => ideasData.lists.find((l) => l.key === key)!
  const signals = list("signal").items, strong = list("reports").items
  const leaving = book.positions.filter((p) => p.exit_pending)
  const orders = account?.orders.flatMap((plan) => plan.items) ?? []
  const parked = trendData.parked.map((p) => p.name).join(", ")
  const steps = [
    ...trendData.indexes.map((i) => ({
      name: LIST_TEXT[i.key].title, href: `/ideas?list=${i.key}`,
      act: i.up ? "RS 상위 종목 보유" : "올웨더 보유", what: i.up ? names(i.shares.map((s) => s.name)) : parked,
    })),
    { name: "매수 신호", href: "/ideas?list=signal", act: signals.length ? `${num(signals.length)}종목 매수` : "없음", what: names(signals.map((s) => s.name)) },
    { name: LIST_TEXT.reports.title, href: "/ideas?list=reports", act: `후보 ${num(strong.length)}종목`, what: names(strong.map((s) => s.name)) },
    { name: "모델 포트폴리오", href: "/portfolio", act: leaving.length ? `${num(leaving.length)}종목 매도` : `${num(book.positions.length)}종목 유지`, what: names(leaving.map((p) => p.name)) },
    ...(account ? [{ name: "모의 계좌", href: "/portfolio#account", act: orders.length ? `주문 ${num(orders.length)}건` : account.waiting.length ? "주문 확정 전" : "주문 없음", what: names(orders.length ? orders.map((o) => `${o.name} ${o.side === "buy" ? "매수" : "매도"}`) : account.waiting) }] : []),
  ]
  const recent = [...reportsData.reports].filter((r) => r.date).sort((a, b) => b.date!.localeCompare(a.date!)).slice(0, RECENT)

  return (
    <>
      <PageHeader title="오늘의 판단" description="지수가 추세장인지 먼저 보고, 전략마다 지금 살 것과 팔 것을 정리합니다." meta={`${date(ideasData.as_of)} 종가 기준`} />

      {trendData.indexes.some((i) => overdue(i, ideasData.as_of)) && (
        <Alert className="mb-6">
          <IconAlertTriangle aria-hidden />
          <AlertTitle>추세 판단일이 지났지만 시장 자료가 갱신되지 않았습니다. {date(trendData.as_of)} 자료입니다.</AlertTitle>
        </Alert>
      )}

      <Section id="trend" className="mt-0" title="시장 추세" description="매월 마지막 거래일에 지수가 200일선 위면 추세장, 아래면 하락장으로 판단합니다.">
        <div className="grid gap-4 md:grid-cols-2">
          {trendData.indexes.map((i) => (
            <TrendState key={i.key} index={i} action={<Link href={`/strategy/trend#${i.key}`} className="tap-area font-medium text-foreground underline-offset-4 hover:underline">전략 성과</Link>} />
          ))}
        </div>
      </Section>

      <Section id="steps" title="지금 할 일" description="이름을 누르면 투자금에 맞춘 수량과 손절가가 나옵니다.">
        <ul className="divide-y rounded-xl border bg-card">
          {steps.map((s) => (
            <li key={s.name}>
              <Link href={s.href} className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-0.5 px-4 py-3 outline-none hover:bg-muted/50 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset md:grid-cols-[13rem_10rem_1fr_auto]">
                <span className="text-sm text-muted-foreground">{s.name}</span>
                <span className="row-start-2 text-sm font-semibold md:row-start-auto">{s.act}</span>
                <span className="col-span-2 text-xs/relaxed break-keep text-muted-foreground empty:hidden md:col-span-1 md:text-sm md:empty:block">{s.what}</span>
                <IconChevronRight aria-hidden className="col-start-2 row-span-2 row-start-1 size-4 text-muted-foreground md:col-start-auto md:row-span-1 md:row-start-auto" />
              </Link>
            </li>
          ))}
        </ul>
      </Section>

      <Section id="scores" title="전략 성과" description="모두 비용을 뺀 백테스트입니다.">
        <Scoreboard />
      </Section>

      <Section id="reports" title="새 리포트" action={<Link href="/reports" className="tap-area text-xs underline-offset-4 hover:underline">리포트 성적표</Link>}>
        <ul className="divide-y rounded-xl border">
          {recent.map((r) => (
            <li key={r.id} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 px-4 py-2.5 text-sm">
              <span className="text-xs text-muted-foreground tabular-nums">{date(r.date)}</span>
              <Link href={`/stocks/${r.ticker}`} prefetch={false} className="tap-area font-medium underline-offset-4 hover:underline">{r.name}</Link>
              <span className="text-xs text-muted-foreground">{clubLabel(r.club)}</span>
              {r.upside_pct != null && <span className="ms-auto text-xs text-muted-foreground">제시 상승여력 <Signed value={r.upside_pct} className="text-sm" /></span>}
            </li>
          ))}
        </ul>
      </Section>
    </>
  )
}
