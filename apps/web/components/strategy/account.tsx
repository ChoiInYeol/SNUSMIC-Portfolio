import { TimeChart } from "@/components/charts/time-chart"
import { KpiList } from "@/components/kpi"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { navData, strategiesData } from "@/lib/data"
import { date, krw } from "@/lib/format"
import { ACCOUNT, payIns, worthOf } from "@/lib/performance"
import { INSTRUMENTS } from "@/lib/prices/instruments"
import { amountText } from "@/lib/sizing"

import { lookOf } from "./lines"

const TEN_THOUSAND = 10_000 // won: finer than the chart can show, and half the bytes
const round = (values: (number | null)[]) => values.map((v) => (v === null ? null : Math.round(v / TEN_THOUSAND) * TEN_THOUSAND))

/** The same savings since July 2023, paid every month into each strategy and into the index of each. Worked out from the daily values. */
export function Account() {
  const from = navData.dates.findIndex((day) => day >= ACCOUNT.start), dates = navData.dates.slice(from)
  const worth = (key: string) => worthOf(dates, 0, navData.lines.find((l) => l.key === key)!.values.slice(from), ACCOUNT), paid = worthOf(dates, 0, undefined, ACCOUNT), principal = paid.at(-1)!
  const lines = [...strategiesData.map((s) => ({ key: s.key as string, label: s.short, width: 3 as const })), ...strategiesData.map((s) => ({ key: s.index as string, label: INSTRUMENTS[s.index].name, width: 2 as const }))].map((l) => ({ ...l, ...lookOf(l), values: worth(l.key) }))
  const last = payIns(dates, 0, dates.length - 1, ACCOUNT).at(-1)!

  return (
    <Section
      id="account" title="모의 계좌"
      description={`${date(dates[0])}에 ${amountText(ACCOUNT.first)}으로 시작해 매월 첫 거래일에 ${amountText(ACCOUNT.monthly)}(지금은 ${amountText(last.amount)})을 넣었다고 보고 계산한 평가액입니다. 지금까지 넣은 돈은 ${krw(principal)}입니다.`}
    >
      <div className="flex flex-col gap-4">
        <KpiList items={lines.map((l) => ({ label: `${l.label}에 넣었다면`, value: krw(l.values.at(-1)), detail: <>넣은 돈 대비 <Signed value={(l.values.at(-1)! / principal - 1) * 100} /></> }))} />
        <TimeChart
          label="모의 계좌의 평가액과 넣은 돈" dates={dates} format="krw"
          series={[...lines.map((l) => ({ ...l, values: round(l.values) })), { key: "principal", label: "넣은 돈", color: "--chart-muted", values: round(paid), dash: "dotted" }]}
        />
      </div>
    </Section>
  )
}
