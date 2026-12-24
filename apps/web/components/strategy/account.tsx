import { TimeChart } from "@/components/charts/time-chart"
import { KpiList } from "@/components/kpi"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { ideasData, navData } from "@/lib/data"
import { date, krw } from "@/lib/format"
import { ACCOUNT, payIns, worthOf } from "@/lib/performance"
import { amountText } from "@/lib/sizing"

const TEN_THOUSAND = 10_000 // won: finer than the chart can show, and half the bytes
const round = (values: (number | null)[]) => values.map((v) => (v === null ? null : Math.round(v / TEN_THOUSAND) * TEN_THOUSAND))

/** Savings paid into the strategy every month since July 2023, and the same money paid into the KOSPI. Worked out from the daily values. */
export function Account() {
  const from = navData.dates.findIndex((day) => day >= ACCOUNT.start), dates = navData.dates.slice(from)
  const lineOf = (key: string) => navData.lines.find((l) => l.key === key)!.values.slice(from)
  const own = worthOf(dates, 0, navData.lines[0]!.values.slice(from), ACCOUNT), kospi = worthOf(dates, 0, lineOf("KOSPI"), ACCOUNT), paid = worthOf(dates, 0, undefined, ACCOUNT)
  const [value, index, principal] = [own, kospi, paid].map((v) => v.at(-1)!) as [number, number, number]
  const gain = (worth: number) => <Signed value={(worth / principal - 1) * 100} />, last = payIns(dates, 0, dates.length - 1, ACCOUNT).at(-1)!

  return (
    <Section
      id="account" title="모의 계좌"
      description={`${date(dates[0])}에 ${amountText(ACCOUNT.first)}으로 시작해 매월 첫 거래일에 ${amountText(ACCOUNT.monthly)}(지금은 ${amountText(last.amount)})을 넣었다고 가정한 계산입니다. ${date(ideasData.evidence.made)}까지는 백테스트입니다.`}
    >
      <div className="flex flex-col gap-4">
        <KpiList items={[
          { label: "평가액", value: krw(value), detail: <>원금 대비 {gain(value)}</> },
          { label: "납입 원금", value: krw(principal) },
          { label: "손익", value: <span className={value >= principal ? "text-up" : "text-down"}>{value > principal && "+"}{krw(value - principal)}</span> },
          { label: "코스피에 넣었다면", value: krw(index), detail: <>원금 대비 {gain(index)}</> },
        ]} />
        <TimeChart
          label="모의 계좌 평가액과 납입 원금" dates={dates} format="krw" mark={{ day: ideasData.evidence.made, label: "규칙 공개" }}
          series={[
            { key: "value", label: "평가액", color: "--chart-1", values: round(own), area: true },
            { key: "kospi", label: "코스피에 넣었다면", color: "--foreground", values: round(kospi) },
            { key: "principal", label: "납입 원금", color: "--chart-muted", values: round(paid), dash: "dotted" },
          ]}
        />
      </div>
    </Section>
  )
}
