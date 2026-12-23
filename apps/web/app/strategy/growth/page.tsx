import { IconCheck, IconMinus, IconX } from "@tabler/icons-react"
import type { Metadata } from "next"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { DotKey, Dots, endsOf, toneOf } from "@/components/charts/dots"
import { Combinations } from "@/components/growth/combinations"
import type { Period } from "@/components/growth/combos"
import { Deciles } from "@/components/growth/deciles"
import { EffectKey, EffectTable, type EffectColumn } from "@/components/lab/effect-table"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { StrategyNav } from "@/components/strategy/strategy-nav"
import { agreement, distances, place, regions, turned, type Place } from "@/lib/closeness"
import { growthData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"

export const metadata: Metadata = {
  title: "신호 조합",
  description: "학회 리포트 신호와 매도 방법을 묶는 모든 조합을 세 기간에 계산한 결과.",
}

const month = (value: string) => value.replace("-", ".")
const ERAS = [{ key: "old", name: "2007~2018년" }, { key: "new", name: "2019년 이후" }] as const
const WAYS = [{ key: "hold", name: "1년 보유", look: "full" }, { key: "target", name: "목표가 매도", look: "hollow" }, { key: "trend", name: "추세추종", look: "tick" }] as const
const PASS = 3 // the t value an idea needs, as verdict/factory/grow.py asks (SURE)

const COLUMNS: EffectColumn[] = [{ name: "그 전", look: "tick" }, { name: "고른 기간", look: "hollow" }, { name: "그 뒤", look: "full" }]

export default function GrowthPage() {
  const d = growthData, most = d.bundles.at(-1)!
  const periods: Period[] = [
    { key: "old", role: "그 전", span: `${d.periods.old[0]!.slice(0, 4)}~${d.periods.old[1]!.slice(0, 4)}년` },
    { key: "seen", role: "고른 기간", span: d.periods.seen.map(month).join("~") },
    { key: "later", role: "그 뒤", span: d.periods.later.map(month).join("~") },
  ]
  const combos = d.nodes.flatMap((n) => ("at" in n ? [{ kind: n.kind, at: n.at, old: n.old, seen: n.seen, later: n.later }] : [])).sort((a, b) => b.later - a.later)
  const choices = combos.map((c) => c.at), far = distances(choices)
  const places = turned(place(far), combos.map((c) => c.later), combos.map((c) => c.seen)).map(([x, y]): Place => [Number(x.toFixed(2)), Number(y.toFixed(2))])
  const trials = d.nodes.flatMap((n) => ("at" in n ? [] : [n])).sort((a, b) => b.t - a.t)
  // Two choices on a condition mirror each other: the one that helped says both.
  const effects = d.effects.filter((e) => d.effects.filter((other) => other.axis === e.axis).length > 2 || e.chosen).map((e) => ({ group: e.axis, name: e.value, values: [e.old, e.seen, e.later] }))
  effects.push({ group: "도움이 된 신호", name: `${most.signals}개를 함께 봄`, values: [most.old - d.average.old, most.seen - d.average.seen, most.later - d.average.later] })
  const least = (values: number[]) => Math.min(...values.map(Math.abs))
  const steady = effects.filter((e) => toneOf(e.values) !== "mixed").sort((a, b) => least(b.values) - least(a.values)), others = effects.filter((e) => !steady.includes(e))
  const after = endsOf(d.groups.flatMap((g) => ERAS.flatMap((e) => WAYS.map((w) => g[e.key][w.key]))), 10)

  return (
    <>
      <StrategyNav current="/strategy/growth" />
      <PageHeader
        title="신호 조합"
        description={`리포트 신호와 매도 방법을 묶는 ${num(d.settings)}가지를 세 기간에 모두 계산했습니다. 전략은 가운데 기간의 성적만 보고 골랐습니다.`}
        meta={`${date(d.as_of)} 종가 기준 백테스트 ${num(d.runs)}회`}
      />

      <Section id="map" className="mt-0" title="조합 지도" description={`고른 기간에 지수를 연 ${Math.floor(Math.min(...combos.map((c) => c.seen)))}%p 넘게 앞선 조합 ${combos.length}개입니다. 가까울수록 조건이 비슷하고, 선으로 이어진 조합은 조건 하나만 다릅니다.`}>
        <Combinations combos={combos} axes={d.axes} average={d.average} periods={periods} places={places} parts={regions(choices, places).map(({ axis, value }) => ({ axis, value }))} />
      </Section>

      <Section id="ranks" title="전체 조합의 순위별 성적" description={`고른 기간의 성적순으로 10등분한 연 초과수익입니다. 두 기간 성적의 상관은 ${d.agree.later.toFixed(2)}로, 순위가 그 뒤의 성적을 알려 주지 못했습니다.`}>
        <Deciles groups={d.deciles} periods={periods} />
      </Section>

      <Section id="now" title="리포트 전략 비교" description="신호 묶음은 조건마다 고른 기간의 평균이 높았던 쪽을 모은 전략입니다.">
        <ul className="divide-y overflow-hidden rounded-xl border sm:hidden">
          {d.strategies.map((s) => (
            <li key={s.key} className="px-3 py-3 text-xs">
              <h3 className="mb-2 text-sm font-medium break-keep">{s.name}</h3>
              <dl className="grid grid-cols-3 gap-2 tabular-nums">
                {periods.map((p) => (
                  <div key={p.key}>
                    <dt className="text-muted-foreground">{p.role}</dt>
                    <dd className="text-sm font-semibold"><Signed value={s[p.key].gap} />p</dd>
                    <dd className="text-[0.7rem] text-muted-foreground">CAGR {pct(s[p.key].cagr)}<br />MDD {pct(s[p.key].mdd)}</dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ul>
        <div className="hidden overflow-hidden rounded-xl border sm:block">
          <Table>
            <TableCaption className="sr-only">리포트 전략의 기간별 연 초과수익, CAGR, MDD</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">연 초과수익</TableHead>
                {periods.map((p) => <TableHead key={p.key} scope="col" className="text-right">{p.role}<span className="block text-[0.7rem] font-normal text-muted-foreground">{p.span}</span></TableHead>)}
              </TableRow>
            </TableHeader>
            <TableBody>
              {d.strategies.map((s) => (
                <TableRow key={s.key}>
                  <th scope="row" className="p-2 text-left font-medium break-keep">{s.name}</th>
                  {periods.map((p) => (
                    <TableCell key={p.key} className="text-right">
                      <span className="text-sm font-semibold"><Signed value={s[p.key].gap} />p</span>
                      <span className="block text-[0.7rem] text-muted-foreground">CAGR {pct(s[p.key].cagr)} <span className="ms-1">MDD {pct(s[p.key].mdd)}</span></span>
                    </TableCell>
                  ))}
                </TableRow>
              ))}
              <TableRow className="border-t-2">
                <th scope="row" className="p-2 text-left font-normal text-muted-foreground">코스피</th>
                {periods.map((p) => { const { index_cagr, index_mdd } = d.strategies[0]![p.key]; return <TableCell key={p.key} className="text-right text-[0.7rem] text-muted-foreground">CAGR {pct(index_cagr)} <span className="ms-1">MDD {pct(index_mdd)}</span></TableCell> })}
              </TableRow>
            </TableBody>
          </Table>
        </div>
        <h3 className="mt-6 mb-2 text-sm font-semibold">신호 묶음의 목표</h3>
        <ul className="grid gap-x-8 text-xs sm:grid-cols-2">
          {d.goals.map((g) => {
            const fall = g.name.includes("MDD"), [Icon, text] = g.now == null ? [IconMinus, "기록 전"] as const : g.reached ? [IconCheck, "달성"] as const : [IconX, "미달"] as const
            return (
              <li key={g.name} className="grid grid-cols-[auto_1fr_auto] items-center gap-2 border-b py-2">
                <Icon aria-hidden className={g.reached ? "size-4" : "size-4 text-muted-foreground/60"} />
                <span className="break-keep">{g.name} <span className="text-muted-foreground">목표 {pct(g.need)}{fall ? " 이내" : "p"}</span></span>
                <span className="text-right font-medium whitespace-nowrap tabular-nums">{g.now != null && `${pct(g.now)}${fall ? "" : "p"} `}<span className="font-normal text-muted-foreground">{text}</span></span>
              </li>
            )
          })}
        </ul>
      </Section>

      <Section
        id="effects" title="조건별 효과" description="그 조건을 쓴 조합의 연 초과수익이 전체 평균과 얼마나 달랐는지입니다(%p). 세 기간 모두 같은 방향이었던 조건입니다."
        action={<EffectKey columns={COLUMNS} />}
      >
        <EffectTable caption="세 기간의 방향이 같은 조건" columns={COLUMNS} rows={steady} ends={endsOf(steady.flatMap((e) => e.values), 1)} />
        <details className="mt-3">
          <summary className="tap-area w-fit cursor-pointer text-xs underline-offset-4 hover:underline">기간마다 방향이 달랐던 조건 {others.length}개</summary>
          <div className="mt-3"><EffectTable caption="기간마다 방향이 다른 조건" columns={COLUMNS} rows={others} ends={endsOf(others.flatMap((e) => e.values), 1)} /></div>
        </details>
      </Section>

      <Section id="ideas" title="더해 본 가설" description={`신호 묶음에 가설 ${d.tried}개를 하나씩 더해 봤고 ${d.kept ? `${d.kept}개를 채택했습니다` : "채택한 것은 없습니다"}. 세 기간 모두 나아지고 t값이 ${PASS} 이상이어야 채택합니다.`}>
        <table className="w-full max-w-3xl text-xs tabular-nums">
          <caption className="sr-only">t값이 높은 가설 {trials.length}개</caption>
          <thead className="text-muted-foreground"><tr className="border-b [&>th]:pb-1.5 [&>th]:font-normal"><th scope="col" className="text-left">t값이 높은 {trials.length}개</th><td className="relative w-2/5"><span aria-hidden className="absolute bottom-1.5 -translate-x-1/2 whitespace-nowrap" style={{ left: `${(PASS / (PASS + 0.5)) * 100}%` }}>채택 기준 {PASS}</span></td><th scope="col" className="text-right">t값</th></tr></thead>
          <tbody>
            {trials.map((n) => (
              <tr key={n.name} className="[&>*]:py-1.5">
                <th scope="row" className="pe-3 text-left font-normal break-keep">{n.name}</th>
                <td>
                  <span aria-hidden className="relative block h-2.5">
                    <span className="absolute inset-y-0 left-0 rounded-r-[3px] bg-muted-foreground/45" style={{ width: `${(Math.max(0, n.t) / (PASS + 0.5)) * 100}%` }} />
                    <span className="absolute -inset-y-2 border-l border-foreground/70" style={{ left: `${(PASS / (PASS + 0.5)) * 100}%` }} />
                  </span>
                </td>
                <td className="w-12 text-right">{n.t.toFixed(1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <Section
        id="groups" title="업종별 매도 방법" description="목표가가 있는 매수 리포트를 발표 다음 거래일 시가에 사서 1년간 추적한 평균 수익률입니다."
        action={<span className="flex flex-wrap gap-x-4 text-xs text-muted-foreground">{WAYS.map((w) => <DotKey key={w.key} look={w.look}>{w.name}</DotKey>)}</span>}
      >
        <div className="overflow-hidden rounded-xl border">
          <Table>
            <TableCaption className="sr-only">업종별 목표가 도달률과 매도 방법별 평균 수익률</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">업종</TableHead>
                <TableHead scope="col">발표 시기</TableHead>
                <TableHead scope="col" className="w-1/3 min-w-32" aria-label="매도 방법별 평균 수익률" />
                {WAYS.map((w) => <TableHead key={w.key} scope="col" className="hidden text-right md:table-cell">{w.name}</TableHead>)}
                <TableHead scope="col" className="hidden text-right sm:table-cell">목표가 도달</TableHead>
                <TableHead scope="col" className="hidden text-right sm:table-cell">리포트</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {d.groups.flatMap((g) => ERAS.map((e, i) => {
                const row = g[e.key], best = Math.max(...WAYS.map((w) => row[w.key]))
                return (
                  <TableRow key={`${g.key}-${e.key}`} className={i ? undefined : "border-b-0"}>
                    {i === 0 && <th scope="rowgroup" rowSpan={2} className="p-2 text-left align-top font-medium break-keep">{g.name}</th>}
                    <TableCell className="text-muted-foreground">{e.name}</TableCell>
                    <TableCell>
                      <Dots ends={after} dots={[...WAYS].reverse().map((w) => ({ value: row[w.key], look: w.look }))} />
                      <span aria-hidden className="block text-[0.7rem] text-muted-foreground tabular-nums md:hidden">{WAYS.map((w) => pct(row[w.key], 0)).join(" / ")}</span>
                      <span className="sr-only md:hidden">{WAYS.map((w) => `${w.name} ${pct(row[w.key], 0)}`).join(", ")}</span>
                    </TableCell>
                    {WAYS.map((w) => <TableCell key={w.key} className={row[w.key] === best ? "hidden text-right font-semibold md:table-cell" : "hidden text-right text-muted-foreground md:table-cell"}>{pct(row[w.key], 0)}</TableCell>)}
                    <TableCell className="hidden text-right sm:table-cell">{pct(row.hit, 0, false)}</TableCell>
                    <TableCell className="hidden text-right text-muted-foreground sm:table-cell">{num(row.reports)}건</TableCell>
                  </TableRow>
                )
              }))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section id="notes" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed break-keep text-muted-foreground">
          <li>신호 묶음은 {date(d.since)}에 확정했습니다. 실력은 그날 이후의 기록으로만 판단합니다.</li>
          <li>지도의 조합은 조건을 하나씩 바꿔 고른 기간의 성적을 높일 때 가장 많이 거치는 120개와 신호 묶음, 고른 기간 1위입니다. 점은 이웃이 많을수록 크고, 지도 위 거리와 실제로 다른 조건 수의 순위 상관은 {agreement(far, places).toFixed(2)}입니다.</li>
          <li>전체 평균은 지도의 조합이 아니라 계산한 {num(d.settings)}가지 모두의 평균입니다.</li>
          <li>연 초과수익은 월 수익률의 차이를 연으로 환산한 값이라 CAGR의 차이와 조금 다릅니다. 코스피는 배당을 포함합니다.</li>
          <li>거래세, 수수료, 슬리피지를 반영했고 개별 종목의 배당은 제외했습니다. 그 전 기간은 국내 종목만 있고, 업종은 지금 분류를 과거에도 썼습니다.</li>
        </ul>
      </Section>
    </>
  )
}
