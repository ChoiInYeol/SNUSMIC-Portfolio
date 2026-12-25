import { cn } from "@workspace/ui/lib/utils"

import { Swatch } from "@/components/charts/time-chart"
import { Signed } from "@/components/signed"
import { besideIndex, worstYear } from "@/lib/factory"
import { pct } from "@/lib/format"
import type { Factory } from "@/lib/schemas"

export type Method = Factory["methods"][number]
/** The ways that choose by past results; the others take what they are given. */
export const CHOOSING: Method["key"][] = ["five", "three", "all", "alike", "top"]

/** The ways to choose side by side: growth a year as bars, with a line for the KOSPI and one for no choice at all. */
export function ChoiceMethods({ methods, years, index, none }: { methods: Method[]; years: number[]; index: Method; none: Method }) {
  const all = methods.map((m) => m.cagr), most = Math.ceil(Math.max(...all) / 5) * 5, least = Math.min(0, Math.floor(Math.min(...all) / 5) * 5)
  const x = (value: number) => ((value - least) / (most - least)) * 100
  const worst = (m: Method) => { const found = worstYear(years, m.years); return found ? `${found.year}년 ${pct(found.gap)}p` : "없음" }
  const bar = (m: Method) => (
    <span aria-hidden className="relative block h-3">
      <span className={cn("absolute inset-y-0", m.cagr < 0 ? "rounded-l-[3px]" : "rounded-r-[3px]", CHOOSING.includes(m.key) ? "bg-chart-3" : m.key === "rule" ? "bg-chart-1" : m === index ? "bg-foreground" : "bg-chart-muted")} style={{ left: `${x(Math.min(0, m.cagr))}%`, right: `${100 - x(Math.max(0, m.cagr))}%`, opacity: m.key === "five" || !CHOOSING.includes(m.key) ? 1 : 0.5 }} />
      <span className="absolute -inset-y-0.5 border-l-2 border-foreground lg:-inset-y-3" style={{ left: `${x(index.cagr)}%` }} />
      <span className="absolute -inset-y-0.5 border-l-2 border-dotted border-foreground/60 lg:-inset-y-3" style={{ left: `${x(none.cagr)}%` }} />
    </span>
  )
  const rows = (list: Method[]) => list.map((m) => (
    <tr key={m.key} className="border-b align-top last:border-0">
      <th scope="row" className="py-3 pe-4 text-left"><span className="block text-sm font-medium">{m.name}</span><span className="block max-w-md text-xs/relaxed font-normal text-pretty text-muted-foreground">{m.note}</span></th>
      <td className="pt-4">{bar(m)}</td>
      <td className="ps-3 pt-3 text-right text-sm font-semibold">{pct(m.cagr)}</td>
      {m === index ? <td colSpan={3} /> : (
        <>
          <td className="ps-3 pt-3.5 text-right"><Signed value={m.gap} points /></td>
          <td className="ps-3 pt-3.5 text-right text-muted-foreground">{years.length}년 중 {m.ahead}년</td>
          <td className="ps-3 pt-3.5 text-right text-muted-foreground">{worst(m)}</td>
        </>
      )}
      <td className="ps-3 pt-3.5 text-right text-muted-foreground">{pct(m.mdd)}</td>
    </tr>
  ))
  const cards = (list: Method[]) => list.map((m) => (
    <li key={m.key} className="flex flex-col gap-1.5 py-3 text-xs/relaxed">
      <p className="flex items-baseline justify-between gap-3 text-sm"><span className="font-medium">{m.name}</span><span className="shrink-0 font-semibold tabular-nums"><span className="sr-only">연평균 수익률 </span>{pct(m.cagr)}</span></p>
      {bar(m)}
      <p className="mt-1 text-muted-foreground tabular-nums">{m !== index && `코스피보다 ${besideIndex(m.gap)}. 코스피보다 높았던 해 ${years.length}년 중 ${m.ahead}년, 가장 크게 뒤진 해 ${worst(m)}. `}최대 낙폭(월말 기준) {pct(m.mdd)}.</p>
      <p className="text-muted-foreground">{m.note}</p>
    </li>
  ))
  const pick = (...keys: Method["key"][]) => methods.filter((m) => keys.includes(m.key))
  const groups = [{ name: "과거 성적을 보고 고르는 방법", list: pick(...CHOOSING) }, { name: "고르지 않고 정해 둔 방법", list: pick("rule", "mix") }, { name: "지수를 그대로 보유", list: pick("KOSPI", "SP500") }]
  return (
    <figure className="flex flex-col gap-4">
      <figcaption className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-foreground tabular-nums">
        <span className="inline-flex items-center gap-1.5"><Swatch color="--foreground" />{index.name} 연 {pct(index.cagr, 1, false)}</span>
        <span className="inline-flex items-center gap-1.5"><Swatch color="--foreground" dash="dotted" />{none.name} 연 {pct(none.cagr, 1, false)}</span>
      </figcaption>
      <table className="hidden w-full table-fixed text-xs tabular-nums lg:table">
        <caption className="sr-only">고르는 방법별 연평균 수익률과 코스피와의 차이</caption>
        <colgroup><col /><col className="w-60" /><col className="w-20" /><col className="w-24" /><col className="w-24" /><col className="w-32" /><col className="w-28" /></colgroup>
        <thead className="text-muted-foreground">
          <tr className="border-b align-bottom [&>th]:pb-2 [&>th]:font-normal [&>th:not(:first-child)]:ps-3">
            <th scope="col" className="text-left">방법</th><th scope="col" colSpan={2} className="text-right">연평균 수익률(CAGR)</th><th scope="col" className="text-right">코스피와의<br />차이(연)</th><th scope="col" className="text-right">코스피보다<br />높았던 해</th><th scope="col" className="text-right">가장 크게<br />뒤진 해</th><th scope="col" className="text-right">최대 낙폭(MDD)<br />월말 기준</th>
          </tr>
        </thead>
        {groups.map((g) => <tbody key={g.name}><tr><th scope="rowgroup" colSpan={7} className="pt-5 pb-1 text-left text-xs font-semibold">{g.name}</th></tr>{rows(g.list)}</tbody>)}
      </table>
      <div className="flex flex-col gap-4 lg:hidden">
        {groups.map((g) => <section key={g.name}><h3 className="text-sm font-semibold">{g.name}</h3><ul className="divide-y">{cards(g.list)}</ul></section>)}
      </div>
    </figure>
  )
}
