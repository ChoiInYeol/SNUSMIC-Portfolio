import { IconFileText } from "@tabler/icons-react"

import { pct, price, textUrl } from "@/lib/format"
import type { Report } from "@/lib/schemas"

export const STANCE: Record<Report["stance"], string> = { buy: "매수", soft_buy: "중립", sell: "매도" }
export const ISSUE: Record<string, string> = {
  no_price_on_or_after_report_date: "시세 없음",
  delisted: "상장폐지",
  missing_report_date: "발간일 모름",
  missing_market_prices: "시세 없음",
}

/** The small second line of a table head. */
export const Detail = ({ children }: { children: string }) => <span className="block text-[0.65rem] leading-tight font-normal text-muted-foreground">{children}</span>

export function Target({ r }: { r: Report }) {
  if (r.target == null) return <span className="text-muted-foreground">–</span>
  return (
    <span className="flex flex-col items-end">
      <span>{price(r.target, r.market)}</span>
      <span className="text-[0.7rem] text-muted-foreground">{pct(r.upside_pct)}</span>
    </span>
  )
}

export function Hit({ r }: { r: Report }) {
  if (r.target_hit == null) return <span className="text-muted-foreground">–</span>
  return r.target_hit
    ? <span className="font-medium">{r.days_to_target != null && `${r.days_to_target}일 만에 `}도달</span>
    : <span className="text-muted-foreground">미도달</span>
}

export function Sources({ r }: { r: Report }) {
  return (
    <span className="inline-flex flex-wrap gap-x-2">
      {r.pdf_url && <a href={r.pdf_url} className="tap-area underline-offset-4 hover:underline" target="_blank" rel="noreferrer">PDF</a>}
      <a href={textUrl(r.text_path)} className="tap-area inline-flex items-center gap-0.5 underline-offset-4 hover:underline" target="_blank" rel="noreferrer">
        <IconFileText aria-hidden className="size-3.5" />텍스트
      </a>
    </span>
  )
}
