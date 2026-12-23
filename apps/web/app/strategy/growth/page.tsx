import { IconCheck, IconMinus, IconX } from "@tabler/icons-react"
import type { Metadata } from "next"
import Link from "next/link"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { FamilyGraph } from "@/components/growth/family-graph"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { growthData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import type { Growth } from "@/lib/schemas"

export const metadata: Metadata = {
  title: "리포트 전략 가계도",
  description: "학회 리포트 신호를 묶는 모든 방법을 계산하고, 조건 하나만 다른 전략끼리 이은 그래프.",
}

const years = ([from, to]: string[]) => `${from!.slice(0, 4)}~${to!.slice(0, 4)}년`
const month = (value: string) => value.replace("-", ".")
const tint = (v: number) => `color-mix(in oklch, var(${v > 0 ? "--up" : "--down"}) ${Math.round(Math.min(1, Math.abs(v) / 4) * 28)}%, transparent)`
const ERAS = [{ key: "old", name: "2007~2018년" }, { key: "new", name: "2019년 이후" }] as const
const WAYS = [{ key: "hold", name: "1년 보유" }, { key: "target", name: "목표가 매도" }, { key: "trend", name: "추세추종" }] as const

export default function GrowthPage() {
  const d = growthData
  const windows = [
    { value: "seen" as const, label: "앞 기간", span: `${month(d.periods.seen[0]!)}~${month(d.periods.seen[1]!)}` },
    { value: "later" as const, label: "뒤 기간", span: `${month(d.periods.later[0]!)}~${month(d.periods.later[1]!)}` },
    { value: "old" as const, label: "과거", span: years(d.periods.old) },
  ]
  const trials = d.nodes.flatMap((n) => ("at" in n ? [] : [n])).sort((a, b) => b.t - a.t)
  const same = (e: Growth["effects"][number]) => (Math.min(e.seen, e.later, e.old) > 0 || Math.max(e.seen, e.later, e.old) < 0)
  const axes = [...new Set(d.effects.map((e) => e.axis))]
  const last = d.bundles.at(-1)!, first = d.bundles[0]!

  return (
    <>
      <nav aria-label="경로" className="mb-3 text-xs text-muted-foreground">
        <Link href="/strategy" className="tap-area underline-offset-4 hover:underline">전략</Link> / 리포트 전략 가계도
      </nav>
      <PageHeader
        title="리포트 전략 가계도"
        description={`리포트 신호와 매도 방법을 묶는 ${num(d.settings)}가지를 두 시기에 모두 계산하고, 조건 하나만 다른 것끼리 이었습니다.`}
        meta={`${date(d.as_of)} 종가 기준 백테스트 ${num(d.runs)}회`}
      />

      <Section id="tree" className="mt-0" title="가계도" description="점은 신호 조합이고, 큰 점은 조건을 하나씩 바꿔 가면 많은 조합이 모이는 곳입니다. 고른 기간의 초과수익이 전체 평균보다 높으면 붉은색, 낮으면 푸른색입니다.">
        <figure>
          <FamilyGraph nodes={d.nodes} bridges={d.bridges} families={d.families} axes={d.axes} average={d.average} windows={windows.map(({ value, label }) => ({ value, label }))} />
          <figcaption className="mt-2 text-xs/relaxed break-keep text-muted-foreground">
            모이는 조합이 많은 점부터 그렸고, 이 점들로 모이는 조합이 전체의 {pct(d.covered, 0, false)}입니다. 점선은 서로 다른 계열에서 조건이 가장 비슷한 조합끼리 이은 것이고, 속이 빈 작은 점은 신호 묶음에 더해 본 가설입니다.
          </figcaption>
        </figure>
      </Section>

      <Section id="found" title="신호를 묶은 효과" description={`도움이 된 신호를 ${first.signals}개에서 ${last.signals}개로 늘리면 세 기간 모두 나아졌습니다. 하지만 앞 기간에 성적이 좋았던 조합이 뒤에도 좋지는 않았습니다. 두 기간 성적의 상관은 ${d.agree.later.toFixed(2)}입니다.`}>
        <div className="max-w-3xl rounded-xl border">
          <Table>
            <TableCaption className="sr-only">묶은 신호 수와 기간별 지수 대비 연 초과수익 평균</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">연 초과수익 평균</TableHead>
                {windows.map((w) => <TableHead key={w.value} scope="col" className="text-right">{w.label}<span className="block text-[0.7rem] font-normal text-muted-foreground">{w.span}</span></TableHead>)}
              </TableRow>
            </TableHeader>
            <TableBody>
              {[{ name: "모든 조합", row: d.average }, ...d.bundles.map((b) => ({ name: `도움이 된 신호 ${b.signals}개`, row: b })), { name: "앞 기간 상위 0.1%", row: d.top }].map(({ name, row }) => (
                <TableRow key={name}>
                  <th scope="row" className="p-2 text-left font-medium break-keep">{name}</th>
                  {windows.map((w) => <TableCell key={w.value} className="text-right"><Signed value={row[w.value]} />p</TableCell>)}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section id="now" title="전략 비교" description="신호 묶음은 앞 기간에서 조건마다 평균이 높았던 쪽만 모은 전략입니다. 과거 기간의 리포트는 어떤 전략을 만들 때도 쓰지 않았습니다.">
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">리포트 전략별 기간별 CAGR과 MDD</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">CAGR / MDD</TableHead>
                {windows.map((w) => <TableHead key={w.value} scope="col" className="text-right">{w.label}<span className="block text-[0.7rem] font-normal text-muted-foreground">{w.span}</span></TableHead>)}
              </TableRow>
            </TableHeader>
            <TableBody>
              {d.strategies.map((s) => (
                <TableRow key={s.key}>
                  <th scope="row" className="p-2 text-left font-medium break-keep">{s.name}</th>
                  {windows.map((w) => (
                    <TableCell key={w.value} className="text-right whitespace-nowrap">
                      <span className={s[w.value].cagr > s[w.value].index_cagr ? "font-semibold" : ""}><Signed value={s[w.value].cagr} /></span> <span className="text-muted-foreground">/ {pct(s[w.value].mdd)}</span>
                    </TableCell>
                  ))}
                </TableRow>
              ))}
              <TableRow>
                <th scope="row" className="p-2 text-left font-normal text-muted-foreground">코스피</th>
                {windows.map((w) => <TableCell key={w.value} className="text-right whitespace-nowrap text-muted-foreground">{pct(d.strategies[0]![w.value].index_cagr)} / {pct(d.strategies[0]![w.value].index_mdd)}</TableCell>)}
              </TableRow>
            </TableBody>
          </Table>
        </div>
        <p className="mt-2 text-xs/relaxed break-keep text-muted-foreground">굵은 숫자는 지수보다 높은 CAGR입니다. 코스피는 배당을 포함하며, 2020년 7월 전은 KODEX 200의 분배금으로 계산했습니다. 과거 기간의 &ldquo;학회 리포트 RS 상위&rdquo;는 시장 전체 RS 자료가 없어 RS 70 이상 조건을 빼고 계산했습니다.</p>
        <h3 className="mt-6 mb-2 text-sm font-semibold">신호 묶음의 목표</h3>
        <ul className="max-w-3xl divide-y rounded-xl border bg-card">
          {d.goals.map((g) => {
            const [Icon, text] = g.now == null ? [IconMinus, "기록 전"] as const : g.reached ? [IconCheck, "달성"] as const : [IconX, "미달"] as const
            return (
              <li key={g.name} className="grid grid-cols-[auto_1fr_auto] items-center gap-3 px-4 py-2 text-sm">
                <Icon aria-hidden className={g.reached ? "size-4" : "size-4 text-muted-foreground/60"} />
                <span className="break-keep">{g.name} <span className="text-xs text-muted-foreground">목표 {pct(g.need)}{g.name.includes("MDD") ? " 이내" : "p"}</span></span>
                <span className="text-right whitespace-nowrap tabular-nums">{g.now != null && `${pct(g.now)}${g.name.includes("MDD") ? "" : "p"} `}<span className="text-xs text-muted-foreground">{text}</span></span>
              </li>
            )
          })}
        </ul>
      </Section>

      <Section id="groups" title="업종별 리포트 이후 1년" description="목표가가 있는 매수 리포트를 발표 다음 거래일 시가에 사서 1년간 추적한 평균입니다. 전체로 보면 두 시기 모두 목표가에 팔거나 추세를 따르기보다 1년 보유의 평균 수익이 높았습니다.">
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">업종별 목표가 도달률과 매도 방법별 평균 수익률</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">업종</TableHead><TableHead scope="col">발표 시기</TableHead>
                <TableHead scope="col" className="text-right">리포트</TableHead>
                <TableHead scope="col" className="text-right">목표가 도달</TableHead>
                <TableHead scope="col" className="text-right">도달 후 6개월</TableHead>
                {WAYS.map((w) => <TableHead key={w.key} scope="col" className="text-right">{w.name}</TableHead>)}
              </TableRow>
            </TableHeader>
            <TableBody>
              {d.groups.flatMap((g) => ERAS.map((e, i) => {
                const row = g[e.key], best = Math.max(...WAYS.map((w) => row[w.key]))
                return (
                  <TableRow key={`${g.key}-${e.key}`} className={i ? "" : "border-b-0"}>
                    {i === 0 && <th scope="rowgroup" rowSpan={2} className="p-2 text-left align-top font-medium break-keep">{g.name}</th>}
                    <TableCell className="whitespace-nowrap text-muted-foreground">{e.name}</TableCell>
                    <TableCell className="text-right">{num(row.reports)}건</TableCell>
                    <TableCell className="text-right">{pct(row.hit, 0, false)}</TableCell>
                    <TableCell className="text-right"><Signed value={row.after} digits={0} /></TableCell>
                    {WAYS.map((w) => <TableCell key={w.key} className={row[w.key] === best ? "text-right font-semibold" : "text-right"}><Signed value={row[w.key]} digits={0} /></TableCell>)}
                  </TableRow>
                )
              }))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section id="effects" title="조건별 효과" description="다른 조건을 모두 고르게 섞은 상태에서 그 조건을 쓴 조합의 초과수익이 평균과 얼마나 달랐는지입니다. 색이 있는 줄은 세 기간의 방향이 같습니다.">
        <div className="max-w-3xl rounded-xl border">
          <Table>
            <TableCaption className="sr-only">조건별 연 초과수익 차이</TableCaption>
            <TableHeader>
              <TableRow><TableHead scope="col">조건</TableHead><TableHead scope="col">값</TableHead>{windows.map((w) => <TableHead key={w.value} scope="col" className="text-right">{w.label}</TableHead>)}</TableRow>
            </TableHeader>
            <TableBody>
              {axes.flatMap((axis) => {
                // Two choices mirror each other, so one line says both.
                const own = d.effects.filter((e) => e.axis === axis), rows = own.length === 2 ? own.filter((e) => e.chosen) : own
                return rows.map((e, i) => (
                  <TableRow key={`${axis}-${e.value}`}>
                    {i === 0 && <th scope="rowgroup" rowSpan={rows.length} className="p-2 text-left align-top font-medium break-keep">{axis}</th>}
                    <TableCell className={e.chosen ? "font-semibold break-keep" : "break-keep"}>{e.value}</TableCell>
                    {windows.map((w) => <TableCell key={w.value} className={same(e) ? "text-right font-medium" : "text-right text-muted-foreground"} style={same(e) ? { background: tint(e[w.value]) } : undefined}>{pct(e[w.value]).replace("%", "")}</TableCell>)}
                  </TableRow>
                ))
              })}
            </TableBody>
          </Table>
        </div>
        <p className="mt-2 text-xs text-muted-foreground">단위는 연 %p, 굵은 값이 신호 묶음의 선택입니다. 선택지가 둘이면 고른 쪽만 적었습니다.</p>
      </Section>

      <Section id="ideas" title="더해 본 가설" description={`신호 묶음에 가설 ${d.tried}개를 하나씩 더해 봤고 ${d.kept ? `${d.kept}개를 채택했습니다` : "채택한 것은 없습니다"}. 세 기간 모두 나아지고 t값이 3 이상이어야 채택합니다.`}>
        <div className="max-w-3xl rounded-xl border">
          <Table>
            <TableCaption className="sr-only">가설별 연 초과수익 차이와 t값</TableCaption>
            <TableHeader>
              <TableRow><TableHead scope="col">가설</TableHead>{windows.map((w) => <TableHead key={w.value} scope="col" className="text-right">{w.label}</TableHead>)}<TableHead scope="col" className="text-right">t값</TableHead></TableRow>
            </TableHeader>
            <TableBody>
              {trials.slice(0, 12).map((n, i) => (
                <TableRow key={i}>
                  <th scope="row" className="p-2 text-left font-normal break-keep">{n.name}</th>
                  {windows.map((w) => <TableCell key={w.value} className="text-right"><Signed value={n[w.value]} />p</TableCell>)}
                  <TableCell className="text-right">{n.t.toFixed(1)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
        <p className="mt-2 text-xs text-muted-foreground">t값이 높은 12개입니다. 나머지는 공개 저장소의 시험 기록에 있습니다.</p>
      </Section>

      <Section id="notes" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed break-keep text-muted-foreground">
          <li>신호 묶음은 {date(d.since)}에 확정했습니다. 실력은 그날 이후의 기록으로만 판단합니다.</li>
          <li>거래세, 수수료, 슬리피지를 반영했고 개별 종목의 배당은 제외했습니다. 과거 기간은 국내 종목만 있습니다.</li>
          <li>업종은 지금 분류를 과거에도 썼습니다. 2007~2018년 바이오 리포트는 27건뿐이라 참고용입니다.</li>
        </ul>
      </Section>
    </>
  )
}
