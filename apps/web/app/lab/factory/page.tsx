import { IconCheck, IconMinus, IconX } from "@tabler/icons-react"
import type { Metadata } from "next"
import Link from "next/link"
import { Fragment } from "react"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { factoryData } from "@/lib/data"
import { date, num, pct, REPO_URL } from "@/lib/format"
import type { Factory } from "@/lib/schemas"

export const metadata: Metadata = {
  title: "알파 팩토리",
  description: "매매 조건을 켜고 끄며 수많은 조합을 시험하고, 같은 기준으로 판정한 결과.",
}

const LISTS = [{ key: "REPORTS", name: "리포트 종목" }, { key: "KOSPI200", name: "코스피 200" }, { key: "KOSDAQ150", name: "코스닥 150" }] as const
const LIST_NAME = Object.fromEntries(LISTS.map((l) => [l.key, l.name]))
const GATES = [
  { key: "signal", name: "신호", what: "점수가 높은 종목이 다음 달 실제로 더 올랐으면 통과" },
  { key: "later", name: "뒤 기간", what: "탐색에 쓰지 않은 뒤 40% 기간에 지수를 넘으면 통과" },
  { key: "neighbours", name: "이웃 설정", what: "한 단계 바꾼 설정의 80% 이상이 뒤 기간에 지수를 넘으면 통과" },
  { key: "walk", name: "연도별 선택", what: "해마다 그 전까지 가장 좋았던 설정을 골라도 지수를 넘으면 통과" },
  { key: "sure", name: "우연 배제", what: "초과수익의 t값이 3보다 크면 통과. 시험 횟수가 많아 기준을 2보다 높였습니다" },
] as const

type Effect = Factory["effects"][number]
const values = (e: Effect) => Object.values(e.lists).flatMap((l) => (l ? [l.seen, l.later] : []))
/** Helped, or hurt, in every list it was tried on (two at least) and in both periods. */
const verdict = (e: Effect) => (Object.keys(e.lists).length < 2 ? null : values(e).every((v) => v > 0) ? "up" : values(e).every((v) => v < 0) ? "down" : null)
const tint = (v: number) => `color-mix(in oklch, var(${v > 0 ? "--up" : "--down"}) ${Math.round(Math.min(1, Math.abs(v) / 10) * 28)}%, transparent)`

function Gate({ passed }: { passed: boolean | null }) {
  const [Icon, text] = passed == null ? [IconMinus, "해당 없음"] as const : passed ? [IconCheck, "통과"] as const : [IconX, "탈락"] as const
  return (
    <TableCell className="text-center">
      <Icon aria-hidden className={passed ? "mx-auto size-4 text-foreground" : "mx-auto size-4 text-muted-foreground/60"} />
      <span className="sr-only">{text}</span>
    </TableCell>
  )
}

export default function FactoryPage() {
  const { effects, strategies, tried } = factoryData
  const groups = [...new Set(effects.map((e) => e.group))]
  const always = effects.filter((e) => verdict(e))
  const judged = strategies.filter((s) => !s.made), passed = judged.filter((s) => Object.values(s.gates).every((g) => g !== false)).length

  return (
    <>
      <nav aria-label="경로" className="mb-3 text-xs text-muted-foreground">
        <Link href="/strategy" className="tap-area underline-offset-4 hover:underline">전략</Link> / <Link href="/lab" className="tap-area underline-offset-4 hover:underline">실험</Link> / 알파 팩토리
      </nav>
      <PageHeader
        title="알파 팩토리"
        description={`전략을 정해진 형식으로 적고 조건을 켜고 끄며 설정 ${num(tried)}가지를 시험했습니다. 다섯 기준을 모두 통과한 전략은 ${passed ? `${passed}개입니다` : "아직 없습니다"}.`}
        meta={<>{date(factoryData.as_of)} 종가 기준 백테스트. <Link href="/strategy/growth" className="tap-area underline underline-offset-4">리포트 전략 가계도</Link></>}
      />

      <Section id="always" className="mt-0" title="어디서나 같았던 조건" description="시험한 모든 목록과 두 기간에서 같은 방향으로 작용한 조건입니다. 숫자는 연 초과수익 차이의 평균입니다.">
        <div className="grid gap-4 md:grid-cols-2">
          {([["up", "도움이 됨"], ["down", "손해가 됨"]] as const).map(([way, title]) => (
            <div key={way} className="rounded-xl border bg-card">
              <h3 className="border-b px-4 py-3 text-sm font-semibold">{title}</h3>
              <ul className="divide-y">
                {always.filter((e) => verdict(e) === way).map((e) => ({ ...e, mean: values(e).reduce((a, b) => a + b, 0) / values(e).length })).sort((a, b) => Math.abs(b.mean) - Math.abs(a.mean)).map((e) => (
                  <li key={`${e.group}-${e.name}`} className="flex items-baseline justify-between gap-3 px-4 py-2 text-sm">
                    <span className="break-keep"><span className="text-muted-foreground">{e.group}</span> <span className="font-medium">{e.name}</span></span>
                    <span className={way === "up" ? "shrink-0 font-semibold text-up tabular-nums" : "shrink-0 font-semibold text-down tabular-nums"}>{pct(e.mean)}p</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </Section>

      <Section id="effects" title="조건별 효과" description="다른 조건을 고르게 섞은 상태에서 그 조건만 바꿨을 때의 연 초과수익 차이입니다. 앞 숫자는 탐색 기간, 뒤 숫자는 확인 기간입니다.">
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">매매 조건별 초과수익 차이</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">조건</TableHead>
                {LISTS.map((l) => <TableHead key={l.key} scope="col" className="text-right">{l.name}</TableHead>)}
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
                        const v = e.lists[l.key]
                        const same = v && v.seen * v.later > 0
                        return (
                          <TableCell key={l.key} className={same ? "text-right whitespace-nowrap font-medium" : "text-right whitespace-nowrap text-muted-foreground"} style={same ? { background: tint((v.seen + v.later) / 2) } : undefined}>
                            {v ? `${pct(v.seen, 1).replace("%", "")} / ${pct(v.later, 1).replace("%", "")}` : "–"}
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
        <p className="mt-2 text-xs/relaxed break-keep text-muted-foreground">단위는 연 %p. 색이 있는 칸은 두 기간의 방향이 같습니다. 종목 조건은 껐을 때와, 나머지는 같은 묶음의 평균과 비교했습니다.</p>
      </Section>

      <Section id="strategies" title="전략별 판정" description="초과수익은 시장 조건과 대기 자산(시장), 목록 자체(목록), 목록 안에서 고른 효과(종목 선택)로 나눴습니다. 전체 기간의 연 %p입니다.">
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">전략별 초과수익의 구성과 다섯 기준의 통과 여부</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">전략</TableHead>
                <TableHead scope="col" className="text-right">CAGR / 지수</TableHead>
                <TableHead scope="col" className="text-right">시장</TableHead>
                <TableHead scope="col" className="text-right">목록</TableHead>
                <TableHead scope="col" className="text-right">종목 선택</TableHead>
                {GATES.map((g) => <TableHead key={g.key} scope="col" className="text-center">{g.name}</TableHead>)}
              </TableRow>
            </TableHeader>
            <TableBody>
              {strategies.map((s) => (
                <TableRow key={s.key}>
                  <th scope="row" className="min-w-56 p-2 text-left font-medium break-keep">
                    <a href={`${REPO_URL}/blob/main/strategies/${s.key}.toml`} className="tap-area underline-offset-4 hover:underline">{s.name}</a>
                    <span className="block text-[0.7rem] font-normal text-muted-foreground">{LIST_NAME[s.universe]}. {s.source}</span>
                  </th>
                  <TableCell className="text-right whitespace-nowrap">{pct(s.all_cagr)} / {pct(s.all_index_cagr)}</TableCell>
                  <TableCell className="text-right">{pct(s.all_timing).replace("%", "")}</TableCell>
                  <TableCell className="text-right">{pct(s.all_list).replace("%", "")}</TableCell>
                  <TableCell className={s.all_pick > 0 ? "text-right font-semibold" : "text-right"}>{pct(s.all_pick).replace("%", "")}</TableCell>
                  {s.made ? <TableCell colSpan={GATES.length} className="text-center text-xs text-muted-foreground">{date(s.made)} 이후 기록으로 판정</TableCell> : GATES.map((g) => <Gate key={g.key} passed={s.gates[g.key]} />)}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
        <dl className="mt-3 grid gap-x-8 gap-y-1.5 text-xs/relaxed break-keep sm:grid-cols-2 [&_dd]:inline [&_dd]:text-muted-foreground [&_dt]:me-1.5 [&_dt]:inline [&_dt]:font-medium">
          {GATES.map((g) => <div key={g.key}><dt>{g.name}</dt><dd>{g.what}</dd></div>)}
        </dl>
      </Section>

      <Section id="notes" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed break-keep text-muted-foreground">
          <li>&ldquo;이후 기록으로 판정&rdquo;은 위 결과를 본 뒤 만든 규칙입니다. 과거 성과가 좋게 나올 수밖에 없어 만든 날 이후의 기록만 인정합니다.</li>
          <li>앞 60% 기간에서 찾은 설정을 뒤 40% 기간으로 확인했습니다. 뒤 기간도 그동안 연구하며 본 기간이라 완전히 새로운 시험은 아닙니다.</li>
          <li>거래세, 수수료, 슬리피지를 반영했고 개별 종목의 배당은 제외했습니다. 상장폐지된 종목도 포함합니다.</li>
          <li>논문 전략은 상위 종목을 사는 쪽만 옮겼습니다. 재무제표 자료가 없어 가치와 수익성 전략은 시험하지 못했습니다.</li>
        </ul>
      </Section>
    </>
  )
}
