import type { Metadata } from "next"
import Link from "next/link"

import { OverfitChecks } from "@/components/lab/overfit-checks"
import { SlotCounts } from "@/components/lab/slot-counts"
import { SurfaceMap } from "@/components/lab/surface-map"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { overfitData } from "@/lib/data"
import { date, num } from "@/lib/format"
import { score } from "@/lib/overfit"

export const metadata: Metadata = {
  title: "과최적화 검사",
  description: "전략의 설정값이 우연히 맞아떨어진 것인지, 주변 값을 모두 돌려 확인한 기록.",
}

export default function OverfitPage() {
  const { rules, pass, as_of } = overfitData
  const clean = rules.filter((r) => score(r) === 4)
  const provable = rules.filter((r) => r.passed.bootstrap)
  const slots = rules.filter((r) => r.axes.some((a) => a.key === "slots"))
  const total = rules.reduce((n, r) => n + r.settings, 0)
  return (
    <>
      <PageHeader
        title="그 값이라서 좋았을까"
        description={`슬롯 10칸, 손절 8%, 36개월 보유. 이런 값이 우연히 맞아떨어진 한 점인지, 근처 어디를 골라도 괜찮은 넓은 고원인지 보려고 주변 값 ${num(total)}가지를 모두 돌렸습니다.`}
        meta={<>{date(as_of)}까지. 지금 쓰는 값을 바꾸지 않는 점검입니다. <Link href="/lab" className="underline underline-offset-4">슬롯 교체 실험으로</Link></>}
      />

      <Section
        id="checks"
        title={clean.length ? `${rules.length}개 중 ${clean.length}개가 네 검사를 모두 통과했습니다` : "네 검사를 모두 통과한 규칙은 없습니다"}
        description={`${provable.length ? `지수를 이긴 것이 운이 아니라고 할 수 있는 규칙은 ${provable.length}개입니다.` : "지수와의 차이가 운이 아니라고 할 만큼 뚜렷한 규칙도 없습니다."} 통과 기준은 결과를 보기 전에 정했습니다. 통과해도 앞으로 잘된다는 뜻은 아니고, 과최적화의 흔적을 찾지 못했다는 뜻입니다.`}
      >
        <OverfitChecks rules={rules} />
        <dl className="mt-4 grid gap-x-8 gap-y-3 text-xs/relaxed break-keep text-pretty sm:grid-cols-2 [&_dd]:text-muted-foreground [&_dt]:font-medium">
          <div><dt>옆 값도 지수를 이기나</dt><dd>값 하나만 한 칸 옮긴 조합들. {num(pass.neighbours)}% 이상이 지수보다 높으면 통과입니다.</dd></div>
          <div><dt>절반으로 골라도 통하나</dt><dd>기간을 16토막 내 절반에서 1등을 뽑고 나머지 절반에서 중간보다 못하면 실패입니다. 실패가 {num(pass.pbo)}%보다 적으면 통과. 어느 값이나 비슷한 고원에서도 절반 가까이 나오니 첫 검사와 함께 보세요.</dd></div>
          <div><dt>과거로만 골라도 이기나</dt><dd>해마다 그 전해까지의 성적만 보고 주변까지 고르게 좋은 값을 골라 1년씩 이어 붙였습니다. 지수보다 높으면 통과입니다.</dd></div>
          <div><dt>운이 아니라고 할 수 있나</dt><dd>한 달씩 묶은 수익률을 무작위로 2,000번 다시 뽑아 지수와의 연간 차이를 쟀습니다. 구간 전체가 0보다 크면 통과입니다.</dd></div>
        </dl>
      </Section>

      <Section
        id="terrain"
        title="값을 바꾸면 성적이 어떻게 변하나"
        description="고원이라면 지금 값 주변이 넓게 붉습니다. 한 칸만 붉고 옆이 푸르면 그 값은 우연일 가능성이 큽니다."
      >
        <SurfaceMap rules={rules} />
      </Section>

      <Section
        id="slot-counts"
        title="슬롯은 몇 칸이 맞나"
        description="다른 값은 그대로 두고 칸 수만 바꿨습니다. 한 종목에 넣는 돈은 전체를 칸 수로 나눈 만큼입니다. 칸이 적으면 몇 종목이 성적을 정해서, 높게 나와도 같은 일이 반복된다고 보기 어렵습니다."
      >
        <SlotCounts rules={slots} />
      </Section>

      <p className="mt-8 max-w-3xl text-xs/relaxed break-keep text-pretty text-muted-foreground">
        전략은 원화로 환산하고 배당을 더한 지수와, 슬롯 교체는 각 시장의 배당을 뺀 지수와 비교했습니다. 국내와 미국 대형은 지금 큰 회사들만 시험해 실제보다 좋게 나옵니다. 최대 샤프 전략은 칸 수 대신 한 종목 상한을 바꿨습니다(상한 33%면 3종목 이상). 36개월 보유는 이 점검에서 36개월 한 값만 좋게 나와 공개 전략에서 뺐고, 근거로 여기에만 남겼습니다.
      </p>
    </>
  )
}
