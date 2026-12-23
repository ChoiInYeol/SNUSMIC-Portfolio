import type { Metadata } from "next"

import { OrderSizer, type SizerList } from "@/components/ideas/order-sizer"
import { TrackRecord } from "@/components/ideas/track-record"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { bookStrategy, ideasData, reportedTickers, strategyData } from "@/lib/data"
import { Signed } from "@/components/signed"
import { date, num, pct } from "@/lib/format"
import { COMPARED_TEXT, DEFAULT_CAPITAL, EXIT_TEXT, LIST_TEXT, noteOf, nowText, waitingText } from "@/lib/sizing"

export const metadata: Metadata = {
  title: "매수 후보",
  description: "투자금에 맞춘 종목별 매수 수량과 손절가.",
}

const TRACKED = [
  { key: "rule", name: "이 규칙" }, { key: "basket", name: "조건 통과 종목 동일 비중" }, { key: "switch", name: "종목 대신 코스피" }, { key: "index", name: "코스피 계속 보유" },
] as const

export default function IdeasPage() {
  const { track } = ideasData
  const book = strategyData.portfolio
  const lists: SizerList[] = ideasData.lists.map((l) => ({
    key: l.key, label: LIST_TEXT[l.key].title, how: [LIST_TEXT[l.key].how, nowText(l), ...l.decision].filter(Boolean).join(" "), exit: EXIT_TEXT[l.key], evidence: l.evidence,
    waiting: l.waiting.length ? { when: waitingText(l) ?? "", items: l.waiting.map((i) => ({ ticker: i.ticker, name: i.name, note: noteOf(i), linked: reportedTickers.has(i.ticker) })) } : null,
    items: l.items.map((i) => ({
      market: i.market, ticker: i.ticker, name: i.name, price: i.price, stop: i.stop, weight_pct: i.weight_pct, held: i.held, traded_krw: i.traded_krw,
      note: noteOf(i), linked: reportedTickers.has(i.ticker),
    })),
  }))
  lists.push({
    key: "follow", label: "모델 포트폴리오", how: `${bookStrategy.name} 전략의 현재 비중대로 매수합니다.`, exit: EXIT_TEXT.follow, evidence: null, waiting: null,
    items: book.positions.filter((p) => !p.exit_pending).map((p) => ({
      market: p.market, ticker: p.ticker, name: p.name, price: p.price, stop: p.stop, weight_pct: p.weight_pct, held: false, traded_krw: null,
      note: `비중 ${pct(p.weight_pct, 1, false)}, 수익률 ${pct(p.return_pct)}`, linked: reportedTickers.has(p.ticker),
    })),
  })

  return (
    <>
      <PageHeader
        title="매수 후보"
        description="투자금을 입력하면 종목별 매수 수량과 손절가를 계산합니다. 선정 방식 하나에 전액을 투자하는 기준입니다."
        meta={`${date(ideasData.as_of)} 종가 기준, 환율 ${num(ideasData.usdkrw, 1)}원, 매수 비용 0.3% 반영`}
      />
      <OrderSizer lists={lists} usdkrw={ideasData.usdkrw} initial={DEFAULT_CAPITAL} />
      {track && (
        <Section id="track" title="리포트 듀얼 모멘텀 전체 성과" description={`${date(track.since)} 저녁의 판단대로 운용한 모의 성과입니다. 올웨더와 매매 비용을 포함하며, 앞으로의 근거는 이 기록뿐입니다.`}>
          <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border md:grid-cols-4">
            {TRACKED.map((t) => (
              <div key={t.key} className="flex flex-col gap-0.5 bg-card px-4 py-3">
                <dt className="text-xs text-muted-foreground">{t.name}</dt>
                <dd className="text-xl font-bold"><Signed value={track[t.key].at(-1)!} /></dd>
              </div>
            ))}
          </dl>
        </Section>
      )}
      <Section id="record" title="선정 종목 성과" description="공개 후 첫 시가에 매수하고 안내한 조건에 매도한 모의 성과입니다. 매매 비용 0.3%를 반영하고 코스피, S&P 500과 비교합니다.">
        <TrackRecord lists={[
          ...ideasData.lists.flatMap((l) => l.record ? [{ key: l.key, label: LIST_TEXT[l.key].title, record: l.record }] : []),
          ...ideasData.compared.map((c) => ({ key: c.key, label: COMPARED_TEXT[c.key], record: c.record })),
        ]} />
      </Section>
    </>
  )
}
