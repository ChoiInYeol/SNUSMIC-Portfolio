import Link from "next/link"

import { ideasData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import { LIST_TEXT, nowText } from "@/lib/sizing"

/** The strategy the buy list follows: what each quarter of the money holds now, and when it is decided again. */
export function DualStatus() {
  const list = ideasData.lists.find((l) => l.key === "steady")!
  const { trend, evidence, decision } = list
  if (!trend) return null
  const stocks = list.items.filter((i) => i.rs != null).reduce((sum, i) => sum + i.weight_pct, 0)
  return (
    <div className="rounded-xl border bg-card">
      <div className="flex flex-col gap-1.5 px-5 pt-5">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3">
          <h3 className="text-2xl font-bold tracking-tight">{LIST_TEXT.steady.title}</h3>
          <Link href="/ideas?list=steady" className="tap-area text-xs text-muted-foreground underline-offset-4 hover:underline">몇 주 살지 보기</Link>
        </div>
        <p className="max-w-3xl text-sm/relaxed break-keep text-muted-foreground">{nowText(list)} 코스피는 {trend.average}일선보다 {pct(Math.abs(trend.gap), 1, false)} {trend.gap > 0 ? "높습니다" : "낮습니다"}.</p>
        {decision.map((line) => <p key={line} className="text-sm font-medium break-keep">{line}</p>)}
      </div>
      <ul className="grid grid-cols-2 gap-px border-t mt-4 bg-border sm:grid-cols-4" aria-label="자금 4분의 1씩의 보유와 다음 판단일">
        {trend.parts.map((p, i) => (
          <li key={i} className="flex flex-col gap-0.5 bg-card px-5 py-3">
            <span className="text-sm font-semibold">{p.up ? "주식" : "올웨더"}</span>
            <span className="text-xs text-muted-foreground tabular-nums">다음 판단 {date(p.next).slice(5)}</span>
          </li>
        ))}
      </ul>
      <p className="border-t px-5 py-3 text-xs/relaxed break-keep text-muted-foreground">
        지금 주식 비중 {pct(stocks, 0, false)}.{evidence && ` ${evidence.start.slice(0, 4)}년 이후 백테스트 CAGR ${pct(evidence.cagr_pct)}(코스피 ${pct(evidence.index_cagr_pct)}), MDD ${pct(evidence.mdd_pct)}.${evidence.low > 0 ? "" : " 지수를 이긴다고 입증된 것은 아닙니다."}`}
        {ideasData.track && ` 공개 후 ${num(ideasData.track.dates.length)}거래일 수익률 ${pct(ideasData.track.rule.at(-1)!)}(코스피 ${pct(ideasData.track.index.at(-1)!)}).`}
      </p>
    </div>
  )
}
