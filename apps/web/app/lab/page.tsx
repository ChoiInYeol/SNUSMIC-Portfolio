import { IconAlertTriangle } from "@tabler/icons-react"
import type { Metadata } from "next"
import Link from "next/link"
import { Alert, AlertDescription, AlertTitle } from "@workspace/ui/components/alert"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { BreakoutTest } from "@/components/lab/breakout-test"
import { ReportStrength } from "@/components/lab/report-strength"
import { RuleLab } from "@/components/lab/rule-lab"
import { SlotCompare } from "@/components/lab/slot-compare"
import { SlotLab } from "@/components/lab/slot-lab"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { labData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import { beating, cagrOf, NO_SWAP, POOLS } from "@/lib/lab"

export const metadata: Metadata = {
  title: "실험",
  description: "자리를 10칸으로 정해 두고, 더 강한 종목이 나타나면 갈아타는 규칙을 지수와 견준 백테스트.",
}

export default function LabPage() {
  const d = labData
  const lowCost = `편도 ${num(d.costs.low_friction_pct * 100)}bp면`
  const single = (key: (typeof POOLS)[number]["key"], margin: string) => cagrOf(d.slots[key], "한 종목 한 칸", margin) ?? 0
  const change = (key: (typeof POOLS)[number]["key"]) => single(key, "25% 강하면") - single(key, NO_SWAP)
  const better = POOLS.filter((p) => change(p.key) > 0).map((p) => p.label)
  const worse = POOLS.filter((p) => change(p.key) <= 0).map((p) => p.label)
  const verdict = [
    better.length && `${better.join(", ")}에서는 갈아타는 쪽이 높았고`,
    worse.length && `${worse.join(", ")}에서는 낮았습니다`,
  ].filter(Boolean).join(", ").replace(/높았고$/, "높았습니다")
  const last = d.reports.days.length - 1
  const broke = POOLS.filter((p) => d.slots[p.key].breakout.cagr_pct > d.slots[p.key].index.cagr_pct).map((p) => p.label)
  const brokeTitle = broke.length === POOLS.length ? "돌파할 때만 사면 세 곳 모두 지수보다 높았습니다"
    : broke.length ? `돌파할 때만 사면 ${broke.join(", ")}에서만 지수보다 높았습니다` : "돌파할 때만 사도 지수를 넘지 못했습니다"

  return (
    <>
      <PageHeader
        title="더 강한 종목으로 갈아타면"
        description="살 수 있는 돈은 정해져 있습니다. 손절선에 닿지 않았어도 더 강한 종목이 나타나면 자리를 내주는 게 나을까요? 자리를 10칸으로 정해 두고 시험했습니다."
        meta={<>{date(d.as_of)}까지의 일봉. 전략 페이지의 순위와 모델 포트폴리오에는 쓰지 않는 연구입니다. <Link href="/lab/overfit" className="underline underline-offset-4">이 값들이 우연인지 검사한 결과</Link></>}
      />

      <Section
        id="answer"
        title={better.length && worse.length ? "시장마다 답이 달랐습니다" : better.length ? "갈아타는 쪽이 나았습니다" : "갈아타도 낫지 않았습니다"}
        description={`한 종목에 한 칸씩 줄 때 ${verdict}. 아래에는 같은 시장의 지수를 사서 보유한 것보다 높았던 방식만 남겼습니다. 시험한 조합 ${d.slots.REPORTS.grid.length}개 중 ${POOLS.map((p) => `${p.label} ${beating(d.slots[p.key])}개`).join(", ")}입니다.`}
      >
        <SlotCompare slots={d.slots} />
      </Section>

      <Alert className="mt-6">
        <IconAlertTriangle aria-hidden />
        <AlertTitle>국내 대형과 미국 대형은 실제보다 좋게 나옵니다</AlertTitle>
        <AlertDescription>
          지금 큰 회사들의 과거를 시험한 것이라 그 사이 망하거나 작아진 회사가 빠져 있습니다. 지수를 이겼다는 결과도 그만큼 깎아서 보세요. 학회 리포트는 그때 이미 고른 종목이라 이 문제가 거의 없습니다.
        </AlertDescription>
      </Alert>

      <Section
        id="slots"
        title="슬롯 교체 자세히"
        description={`미너비니 추세 템플릿을 통과하고 RS가 70 이상인 종목만 삽니다. 50일선이 깨지거나 산 값에서 8% 내리면 팔고, 후보가 정한 만큼 더 강하면 가장 약한 자리를 비워 옮깁니다. 종가로 정하고 다음 거래일 시가에 거래합니다. 팔 때 거래세 ${pct(d.costs.sell_tax_pct, 2, false)}, 사고팔 때마다 슬리피지와 수수료 ${pct(d.costs.friction_pct, 2, false)}를 뺐습니다.`}
      >
        <SlotLab slots={d.slots} draws={d.draws} lowCost={lowCost} />
      </Section>

      <Section
        id="breakout"
        title={brokeTitle}
        description="윌리엄 오닐의 방식입니다. 추세 템플릿을 통과하고 가중 RS가 70 이상인 종목이 50거래일 중 가장 높은 종가를 평소 거래량의 1.5배 이상으로 만든 날에만 삽니다. 산 값에서 7% 내리면 바로 팔고, 50일선이 깨질 때까지는 들고 갑니다. 10칸에 한 종목 한 칸, 교체는 하지 않습니다. 기존 규칙은 템플릿만 통과하면 아무 날에나 사고 8%에서 손절하는 같은 10칸 규칙입니다."
      >
        <BreakoutTest slots={d.slots} draws={d.draws} />
        <p className="mt-3 max-w-3xl text-xs/relaxed break-keep text-pretty text-muted-foreground">
          위의 결과를 본 뒤에 하나 더 시험한 규칙입니다. 값은 처음 돌리기 전에 정했고, 이 결과를 보고 고치지 않았습니다. 가중 RS는 3개월, 6개월, 12개월 RS를 5:3:2로 더한 값으로, 시장 페이지에 나옵니다.
        </p>
      </Section>

      <Section
        id="rules"
        title="강한 종목만 골라 담으면"
        description="월말 종가로 고르고 다음 거래일 시가에 사는 월간 포트폴리오 중 지수보다 높았던 규칙입니다. 같은 목록을 똑같이 나눠 산 전체 균등과의 차이만 규칙의 효과로 볼 수 있습니다. 배당과 환율은 넣지 않았습니다."
      >
        <RuleLab rules={d.rules} lowCost={lowCost} />
      </Section>

      <Section
        id="reports"
        title="리포트가 나올 때 이미 강했던 종목"
        description={`매수 리포트 ${num(d.reports.n)}건을 발간 직전의 RS로 나눠 1년 동안 시장을 얼마나 이겼는지 봤습니다. RS와 1년 초과수익의 순위상관은 ${num(d.reports.rho, 2)}(p = ${num(d.reports.p, 2)})${d.reports.p > 0.05 ? "로, 발간 때의 강함은 그 뒤 성적을 거의 설명하지 못했습니다" : "입니다"}.`}
      >
        <div className="grid items-start gap-6 lg:grid-cols-2 [&>*]:min-w-0">
          <ReportStrength reports={d.reports} />
          <div className="rounded-xl border">
            <Table>
              <TableCaption className="sr-only">발간 직전 RS별 1년 뒤 시장 대비 초과수익</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">발간 직전</TableHead>
                  <TableHead scope="col" className="text-right">리포트</TableHead>
                  <TableHead scope="col" className="text-right">1년 평균</TableHead>
                  <TableHead scope="col" className="text-right">95% 구간</TableHead>
                  <TableHead scope="col" className="text-right">중앙값</TableHead>
                  <TableHead scope="col" className="text-right">시장을 이김</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {d.reports.groups.map((g) => (
                  <TableRow key={g.label}>
                    <th scope="row" className="p-2 text-left font-medium whitespace-nowrap">{g.label}</th>
                    <TableCell className="text-right">{num(g.n[last])}</TableCell>
                    <TableCell className="text-right"><Signed value={g.mean[last]} />p</TableCell>
                    <TableCell className="text-right">{pct(g.lo[last], 0)} ~ {pct(g.hi[last], 0)}</TableCell>
                    <TableCell className="text-right"><Signed value={g.median[last]} />p</TableCell>
                    <TableCell className="text-right">{pct(g.beat_pct, 0, false)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </div>
      </Section>
      <p className="mt-8 text-xs/relaxed text-muted-foreground">국내와 미국 대형주 시험에 쓴 일봉의 출처는 네이버 증권입니다.</p>
    </>
  )
}
