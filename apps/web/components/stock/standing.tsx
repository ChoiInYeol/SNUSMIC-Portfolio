import { RsTrack } from "@/components/market/rs-track"
import { num } from "@/lib/format"
import type { Stock } from "@/lib/schemas"

// Percentiles are published so that 99 is the good end, which for PER and PBR is the lowest. Here every row runs from low to high.
const MEASURES = [
  { key: "earnings", label: "PER", flip: true }, { key: "book", label: "PBR", flip: true }, { key: "roe", label: "ROE", flip: false },
  { key: "growth", label: "영업이익 증가율", flip: false }, { key: "foreign", label: "외국인 지분율", flip: false }, { key: "dividend", label: "배당수익률", flip: false },
] as const

/** Where the share stands in its market. Ranks only: the figures behind them may not be shown. `smallest` is the last rank by size. */
export function Standing({ stock, smallest }: { stock: Stock; smallest: number }) {
  const rows = [
    ...(stock.size ? [{ key: "size", label: "시가총액", at: 100 * (1 - (stock.size - 1) / smallest), text: <span className="font-semibold">{num(stock.size)}위</span> }] : []),
    ...MEASURES.flatMap(({ key, label, flip }) => {
      const rank = stock[key], at = rank == null ? null : flip ? 100 - rank : rank
      return at == null ? [] : [{ key, label, at, text: <>{at >= 50 ? "높은 순" : "낮은 순"} <span className="font-semibold">상위 {at >= 50 ? 100 - at : at}%</span></> }]
    }),
  ]
  return (
    <div className="grid grid-cols-[auto_1fr_auto] items-center gap-x-4 gap-y-3 text-sm">
      <p aria-hidden className="col-start-2 -mb-2 flex justify-between text-[0.65rem] text-muted-foreground"><span>낮음</span><span>높음</span></p>
      <dl className="col-span-3 grid grid-cols-subgrid gap-y-3">
        {rows.map(({ key, label, at, text }) => (
          <div key={key} className="col-span-3 grid grid-cols-subgrid items-center">
            <dt className="text-muted-foreground">{label}</dt>
            <dd aria-hidden><RsTrack now={at} before={null} className="w-full" /></dd>
            <dd className="text-right tabular-nums">{text}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}
export const hasStanding = (stock: Stock) => stock.size != null || MEASURES.some((m) => stock[m.key] != null)
