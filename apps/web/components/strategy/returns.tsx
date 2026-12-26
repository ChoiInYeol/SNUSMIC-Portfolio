"use client"

import { KpiList } from "@/components/kpi"
import { LiveStamps } from "@/components/live/live"
import { Section } from "@/components/section"
import { Signed, SignedWon } from "@/components/signed"
import { useCapital } from "@/lib/capital"
import { date, num } from "@/lib/format"
import { monthDay } from "@/lib/moments"
import type { Earned } from "@/lib/schemas"
import { earlyText, elsewhere, entryOf, ETFS, fundOf, grown, winsOf } from "@/lib/signals"
import { amountText } from "@/lib/sizing"

import type { NowProps } from "./now"
import { Purchases, type PurchaseRow } from "./purchases"

/** What the shares of a strategy have made since they came in, those it holds and those it has sold, and what the reader's money would have made in it and elsewhere. */
export function Returns({ strategy }: { strategy: NowProps }) {
  const { key, as_of, items, signal, leaving, sold, published, indices, usdkrw } = strategy, [capital] = useCapital(key), levels = { indices, usdkrw }
  const held: PurchaseRow[] = [...items.flatMap((i) => entryOf(i) ?? []), ...leaving.map((p) => ({ ...p, leaving: true }))]
  if (!held.some((p) => p.entry_date)) return null // all of it is bought at the next open
  const wins = winsOf(sold), funds = [...new Set([...held, ...sold.picks].map((p) => p.index).concat(signal?.indexes.map((i) => i.key) ?? []))]
  return (
    <Section
      id="returns" title="편입 종목 수익률" className="mt-7" action={<LiveStamps shares={held} asOf={monthDay(as_of)} />}
      description="모델 포트폴리오에 편입한 종목의 현재 수익률과 편출한 종목의 실현 수익률입니다. 환율과 거래비용을 반영한 원화 기준입니다."
    >
      <div className="flex flex-col gap-6">
        {signal && <Whole signal={signal} capital={capital} asOf={as_of} />}
        <Titled title="보유 종목"><Purchases rows={held} asOf={as_of} levels={levels} /></Titled>
        {sold.picks.length > 0 && (
          <Titled title="최근 1년 편출 종목" note={sold.scored > 0 && <>승률 {wins.rate}({wins.of}), 평균 실현 수익률 <Signed value={sold.avg_return_pct} />, 벤치마크 평균 <Signed value={sold.avg_index_pct} />{sold.scored > sold.picks.length && `. 최근 ${num(sold.picks.length)}종목만 표시합니다.`}</>}>
            <Purchases sold rows={sold.picks} asOf={as_of} levels={levels} />
          </Titled>
        )}
        <p className="max-w-4xl text-xs/relaxed text-pretty text-muted-foreground">
          {earlyText([...held.map((p) => p.day), sold.day], published)} 편입가와 편출가는 배당과 액면분할을 반영한 수정주가입니다. 벤치마크는 {funds.map((index) => `${fundOf(index)}(${ETFS[index]})`).join(", ")}입니다.
        </p>
      </div>
    </Section>
  )
}

const Titled = ({ title, note, children }: { title: string; note?: React.ReactNode; children: React.ReactNode }) => (
  <section aria-label={title} className="flex min-w-0 flex-col gap-3">
    <div className="flex flex-col gap-0.5"><h3 className="text-sm font-semibold">{title}</h3>{note && <p className="text-xs/relaxed text-pretty text-muted-foreground tabular-nums">{note}</p>}</div>
    {children}
  </section>
)

/** The strategy as a whole on the reader's own money, and the same money kept elsewhere: what it costs not to follow it, or to follow it. */
function Whole({ signal, capital, asOf }: { signal: Earned; capital: number; asOf: string }) {
  const [index] = signal.indexes
  return (
    <>
      <div className="flex flex-col gap-2">
        <KpiList className="lg:grid-cols-3" items={[
          { label: "누적 수익률", value: <Signed value={signal.return_pct} />, detail: `${amountText(capital)} → ${amountText(grown(capital, signal.return_pct))}` },
          { label: "벤치마크", value: <Signed value={index!.return_pct} />, detail: fundOf(index!.key) },
          { label: "초과 수익률", value: index!.return_pct === null ? "–" : <Signed value={signal.return_pct - index!.return_pct} points />, detail: "누적 수익률에서 벤치마크를 뺀 값" },
        ]} />
        <p className="text-xs/relaxed text-pretty text-muted-foreground tabular-nums">{date(signal.entry_date)} 시가 ~ {date(asOf)} 종가. 보유 종목 가운데 가장 먼저 편입한 종목의 편입일부터 계산합니다.</p>
      </div>
      <Titled title="기회비용" note={`같은 기간 ${amountText(capital)}을 전략 대신 현금이나 지수 ETF로 보유했을 때, 전략과의 손익 차이입니다.`}>
        <KpiList className="lg:grid-cols-3" items={elsewhere(signal, capital).map(({ name, made, worth, against }) => ({ label: `${name} 보유 시`, value: <SignedWon value={against} />, detail: <>수익률 <Signed value={made} />, 평가금액 {amountText(worth)}</> }))} />
      </Titled>
    </>
  )
}
