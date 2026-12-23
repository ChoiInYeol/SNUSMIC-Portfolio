import type { Metadata } from "next"
import Link from "next/link"
import { Fragment } from "react"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { endsOf, toneOf } from "@/components/charts/dots"
import { tint } from "@/components/charts/heat-table"
import { EffectKey, EffectTable, type EffectColumn } from "@/components/lab/effect-table"
import { StrategyFiles } from "@/components/lab/strategy-files"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { StrategyNav } from "@/components/strategy/strategy-nav"
import { factoryData } from "@/lib/data"
import { date, num, pct, REPO_URL } from "@/lib/format"
import type { Factory } from "@/lib/schemas"

export const metadata: Metadata = {
  title: "알파 팩토리",
  description: "매매 조건을 켜고 끄며 수많은 조합을 시험하고, 같은 기준으로 판정한 결과.",
}

const LISTS = [{ key: "REPORTS", name: "리포트 종목" }, { key: "KOSPI200", name: "코스피 200" }, { key: "KOSDAQ150", name: "코스닥 150" }] as const
const COLUMNS: EffectColumn[] = [{ name: "고른 기간", look: "hollow" }, { name: "그 뒤", look: "full" }]

type Effect = Factory["effects"][number]
const mean = (values: number[]) => values.reduce((a, b) => a + b, 0) / values.length
/** One condition averaged over the lists it was tried on. It points one way when every list and both periods agree, on two lists at least. */
function summary(e: Effect) {
  const lists = Object.values(e.lists).filter((l) => l !== undefined), all = lists.flatMap((l) => [l.seen, l.later])
  return { group: e.group, name: e.name, values: [mean(lists.map((l) => l.seen)), mean(lists.map((l) => l.later))], all, way: lists.length < 2 ? "mixed" as const : toneOf(all) }
}

export default function FactoryPage() {
  const { effects, strategies, tried } = factoryData
  const groups = [...new Set(effects.map((e) => e.group))], rows = effects.map(summary)
  const of = (way: "up" | "down") => rows.filter((r) => r.way === way).sort((a, b) => Math.abs(mean(b.all)) - Math.abs(mean(a.all)))
  const judged = strategies.filter((s) => !s.made), passed = judged.filter((s) => Object.values(s.gates).every((g) => g !== false)).length
  const helped = of("up"), hurt = of("down"), reach = Math.max(...endsOf([...helped, ...hurt].flatMap((r) => r.all)).map(Math.abs)) // one unit for both tables

  return (
    <>
      <StrategyNav current="/lab/factory" />
      <PageHeader
        title="알파 팩토리"
        description={`논문과 이 사이트의 전략을 같은 형식으로 적고, 조건을 켜고 끄며 설정 ${num(tried)}가지를 시험했습니다. 다섯 기준을 모두 통과한 전략은 ${passed ? `${passed}개입니다` : "아직 없습니다"}.`}
        meta={`${date(factoryData.as_of)} 종가 기준 백테스트`}
      />

      <Section id="strategies" className="mt-0" title="전략별 판정" description="앞 60% 기간의 성적으로 설정을 고르고 그 뒤 기간으로 확인했습니다. 전체 초과수익에는 고른 기간이 들어 있어 실제보다 좋게 보입니다.">
        <StrategyFiles strategies={strategies} source={`${REPO_URL}/blob/main/strategies`} />
      </Section>

      <Section
        id="effects" title="조건별 효과" description="그 조건만 바꿨을 때 달라진 연 초과수익(%p)의 평균입니다. 시험한 모든 목록과 두 기간에서 같은 방향이었던 조건입니다."
        action={<EffectKey columns={COLUMNS} />}
      >
        <div className="grid items-start gap-x-6 gap-y-6 lg:grid-cols-2">
          <div className="flex min-w-0 flex-col gap-2"><h3 className="text-sm font-semibold">도움이 된 조건 {helped.length}개</h3><EffectTable caption="어디서나 도움이 된 조건" columns={COLUMNS} rows={helped} ends={[0, reach]} /></div>
          <div className="flex min-w-0 flex-col gap-2"><h3 className="text-sm font-semibold">손해가 된 조건 {hurt.length}개</h3><EffectTable caption="어디서나 손해가 된 조건" columns={COLUMNS} rows={hurt} ends={[-reach, 0]} /></div>
        </div>
        <details className="mt-3">
          <summary className="tap-area w-fit cursor-pointer text-xs underline-offset-4 hover:underline">모든 조건의 목록별 수치 {effects.length}개</summary>
          <div className="mt-3 overflow-hidden rounded-xl border">
            <Table>
              <TableCaption className="sr-only">매매 조건별 초과수익 차이</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">조건</TableHead>
                  {LISTS.map((l) => <TableHead key={l.key} scope="col" className="text-right break-keep whitespace-normal">{l.name}</TableHead>)}
                </TableRow>
              </TableHeader>
              <TableBody>
                {groups.map((group) => (
                  <Fragment key={group}>
                    <TableRow className="hover:bg-transparent"><th scope="colgroup" colSpan={LISTS.length + 1} className="px-2 pt-4 pb-1 text-left text-xs font-semibold">{group}</th></TableRow>
                    {effects.filter((e) => e.group === group).map((e) => (
                      <TableRow key={e.name}>
                        <th scope="row" className="p-2 text-left font-normal break-keep">{e.name}</th>
                        {LISTS.map((l) => {
                          const v = e.lists[l.key], same = v && v.seen * v.later > 0
                          return (
                            <TableCell key={l.key} className={same ? "text-right font-medium" : "text-right text-muted-foreground"} style={same ? tint((v.seen + v.later) / 2, 10) : undefined}>
                              {v ? `${pct(v.seen).replace("%", "")} / ${pct(v.later).replace("%", "")}` : "–"}
                            </TableCell>
                          )
                        })}
                      </TableRow>
                    ))}
                  </Fragment>
                ))}
              </TableBody>
            </Table>
          </div>
          <p className="mt-2 text-xs/relaxed break-keep text-muted-foreground">앞이 고른 기간, 뒤가 그 뒤입니다. 색이 있는 칸은 두 기간의 방향이 같습니다. 종목 조건은 껐을 때와, 나머지는 같은 묶음의 평균과 비교했습니다.</p>
        </details>
      </Section>

      <Section id="notes" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed break-keep text-muted-foreground">
          <li>그 뒤 기간도 연구하며 이미 본 기간이라 완전히 새로운 시험은 아닙니다.</li>
          <li>리포트 신호 조합은 고른 기간의 성적으로 뽑은 설정입니다. <Link href="/strategy/growth" className="tap-area underline underline-offset-4">신호 조합</Link> 화면의 신호 묶음은 조건별 평균으로 정한 다른 설정입니다.</li>
          <li>거래세, 수수료, 슬리피지를 반영했고 개별 종목의 배당은 제외했습니다. 상장폐지된 종목도 포함합니다.</li>
          <li>논문 전략은 상위 종목을 사는 쪽만 옮겼습니다. 재무제표 자료가 없어 가치와 수익성 전략은 시험하지 못했습니다.</li>
        </ul>
      </Section>
    </>
  )
}
