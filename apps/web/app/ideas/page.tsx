import type { Metadata } from "next"

import { OrderSizer, type SizerList } from "@/components/ideas/order-sizer"
import { TrackRecord } from "@/components/ideas/track-record"
import { TrackSection } from "@/components/ideas/track-section"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { bookStrategy, ideasData, strategyData } from "@/lib/data"
import { nextSession, placeOf, STUCK, UNFUNDED } from "@/lib/holdings"
import { monthDay } from "@/lib/moments"
import type { Market } from "@/lib/schemas"
import { COMPARED_TEXT, EXIT_TEXT, LIST_INDEX, LIST_TEXT, waitingText, whyOf, type IdeaList } from "@/lib/sizing"

export const metadata: Metadata = {
  title: "매수 후보",
  description: "투자금에 맞춘 종목별 매수 수량과 손절가.",
}

// The strategies on the clubs' reports first, then the ones on an index.
const ORDER = ["steady", "signal", "follow", "KOSPI200", "KOSDAQ150"]
const DAY: Record<Market, string> = { KR: nextSession("KR"), US: nextSession("US") }

/** What the model book itself passes over. */
const UNSPENT = UNFUNDED.length ? [`모델 포트폴리오는 남은 자금이 없어 매수하지 않습니다: ${UNFUNDED.map((s) => s.name).join(", ")}`] : []

/** What there is to buy, in a few words: "올웨더 5종목". */
function stateOf({ key, trend, items }: IdeaList): string {
  if (key === "signal") return items.length ? `새 매수 신호 ${items.length}종목` : "새 매수 신호 없음"
  const parts = trend?.parts ?? [], up = parts.filter((p) => p.up).length
  if (up && up < parts.length) return `주식 ${parts.length}분의 ${up}, 올웨더 ${parts.length}분의 ${parts.length - up}`
  return `${trend?.up ? "RS 상위" : "올웨더"} ${items.length}종목`
}

function listsOf(): SizerList[] {
  const lists = ideasData.lists.map((l): SizerList => {
    const place = (i: (typeof l.items)[number]) => {
      const { name, industry, stage } = placeOf(i.market, i.ticker, i.name), why = whyOf(i, industry)
      // A fund is called by what it holds, which is also why it is here: its code leads.
      return { market: i.market, ticker: i.ticker, name: why === name ? i.ticker : name, price: i.price, rs: i.rs, industry, stage, why, held: i.held }
    }
    return {
      key: l.key, label: LIST_TEXT[l.key].title, changes: l.key === "signal" ? UNSPENT : l.decision, how: LIST_TEXT[l.key].how, exit: EXIT_TEXT[l.key], evidence: l.evidence,
      state: stateOf(l),
      trend: l.trend && l.key !== "signal" ? { ...LIST_INDEX[l.key], gap: l.trend.gap, as_of: l.trend.as_of, average: l.trend.average, next: l.trend.next } : null,
      day: l.key === "signal" ? DAY : null,
      waiting: l.waiting.length ? { note: `${waitingText(l)} 순위는 매일 바뀝니다.`, items: l.waiting.map((i) => ({ ...place(i), why: place(i).why?.replace(" 매수 리포트 20", " ") })) } : null,
      items: l.items.map((i) => ({ ...place(i), closed: i.quote_date, stop: i.stop, weight_pct: i.weight_pct, traded_krw: i.traded_krw })),
    }
  })
  const held = strategyData.portfolio.positions.filter((p) => !p.exit_pending)
  lists.push({
    key: "follow", label: "모델 포트폴리오", state: `모델 포트폴리오 ${held.length}종목${STUCK ? `, ${monthDay(STUCK)} 기준` : ""}`, changes: [], how: `${bookStrategy.name} 전략의 현재 비중대로 매수합니다.`, exit: EXIT_TEXT.follow,
    evidence: null, trend: null, day: null, waiting: null,
    items: held.map((p) => {
      const { name, rs, industry, stage } = placeOf(p.market, p.ticker, p.name)
      return { market: p.market, ticker: p.ticker, name, price: p.price, closed: p.quote_date, stop: p.stop, weight_pct: p.weight_pct, rs, industry, stage, why: null, held: false, traded_krw: null }
    }),
  })
  return lists.sort((a, b) => ORDER.indexOf(a.key) - ORDER.indexOf(b.key))
}

export default function IdeasPage() {
  const { track, lists, compared, usdkrw, as_of } = ideasData
  return (
    <>
      <PageHeader title="매수 후보" description="투자금 전액을 한 가지 방식으로 투자할 때의 수량입니다. 매수 비용 0.3%를 반영합니다." />
      <OrderSizer lists={listsOf()} usdkrw={usdkrw} asOf={as_of} next={DAY.KR} />
      {track && <TrackSection track={track} />}
      <Section id="record" title="선정 종목 성과" description="공개 후 첫 시가에 매수하고 안내한 조건에 매도한 모의 성과입니다. 매매 비용 0.3%를 반영하고 코스피, S&P 500과 비교합니다.">
        <TrackRecord lists={[
          ...lists.flatMap((l) => l.record ? [{ key: l.key, label: LIST_TEXT[l.key].title, record: l.record }] : []),
          ...compared.map((c) => ({ key: c.key, label: COMPARED_TEXT[c.key], record: c.record })),
        ]} />
      </Section>
    </>
  )
}
