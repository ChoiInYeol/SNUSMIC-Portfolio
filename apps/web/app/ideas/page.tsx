import type { Metadata } from "next"

import { OrderSizer, type SizerList } from "@/components/ideas/order-sizer"
import { TrackRecord } from "@/components/ideas/track-record"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { bookStrategy, ideasData, reportedTickers, strategyData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import { DEFAULT_CAPITAL, EXIT_TEXT, LIST_TEXT } from "@/lib/sizing"

export const metadata: Metadata = {
  title: "살 종목",
  description: "다음에 살 신호 종목과 지금 추세가 강한 종목을, 내 금액으로 몇 주인지 계산합니다.",
}

const LABEL = { signal: "신호 종목", reports: "학회가 꼽은 강한 종목", us: "미국 강한 종목" } as const

export default function IdeasPage() {
  const book = strategyData.portfolio
  const lists: SizerList[] = ideasData.lists.map((l) => ({
    key: l.key, label: LABEL[l.key], how: LIST_TEXT[l.key].how, exit: EXIT_TEXT[l.key], evidence: l.evidence,
    items: l.items.map((i) => ({
      market: i.market, ticker: i.ticker, name: i.name, price: i.price, stop: i.stop, weight_pct: l.weight_pct, held: i.held,
      note: i.rs == null ? i.reason : `RS ${i.rs}, ${i.reason}`, linked: reportedTickers.has(i.ticker),
    })),
  }))
  lists.push({
    key: "follow", label: "모델 따라 사기", how: `${bookStrategy.name} 전략이 지금 들고 있는 비중대로 나눕니다.`, exit: EXIT_TEXT.follow, evidence: null,
    items: book.positions.filter((p) => !p.exit_pending).map((p) => ({
      market: p.market, ticker: p.ticker, name: p.name, price: p.price, stop: p.stop, weight_pct: p.weight_pct, held: false,
      note: `비중 ${pct(p.weight_pct, 1, false)}, 수익률 ${pct(p.return_pct)}`, linked: reportedTickers.has(p.ticker),
    })),
  })

  return (
    <>
      <PageHeader
        title="내 돈이면 몇 주"
        description="금액을 쓰면 살 종목과 주수, 손절가가 나옵니다. 방법마다 그 돈을 모두 쓴다고 보고 계산하니, 여러 방법을 함께 쓰려면 금액을 나눠 넣으세요."
        meta={`${date(ideasData.as_of)} 종가, 1달러 ${num(ideasData.usdkrw, 1)}원. 살 때 비용 0.3%를 뺐습니다`}
      />
      <OrderSizer lists={lists} usdkrw={ideasData.usdkrw} initial={DEFAULT_CAPITAL} />
      <Section id="record" title="추천은 실제로 맞았나" description="추천한 날마다 목록을 저장해 두고, 공개한 뒤 처음 열린 시가에 산 것으로 채점합니다. 안내한 대로 8% 내리거나 50일 평균 아래로 내려가면 다음 시가에 팔고, 비용 0.3%씩을 뺍니다. 지수는 같은 기간의 코스피와 S&P 500이고, 시가가 없어 사고파는 날은 전날 종가를 씁니다.">
        <TrackRecord lists={ideasData.lists.flatMap((l) => l.record ? [{ key: l.key, label: LABEL[l.key], record: l.record }] : [])} />
      </Section>
      <p className="mt-8 max-w-3xl text-xs/relaxed break-keep text-pretty text-muted-foreground">
        신호 종목은 채택한 전략의 매수 신호이고, 강한 종목 두 가지는 신호와 상관없이 실험 페이지의 규칙으로 고릅니다. 국내 대형주 전체에 같은 규칙을 쓰면 지수보다 낮아서 목록을 만들지 않았습니다. 이름 옆의 보유는 모델 포트폴리오가 들고 있다는 뜻입니다.
        정해 둔 규칙의 계산 결과이며 수익을 보장하지 않습니다.
      </p>
    </>
  )
}
