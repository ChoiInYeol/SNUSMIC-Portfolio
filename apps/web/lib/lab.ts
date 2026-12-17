import type { Lab, SlotTest } from "@/lib/schemas"

export const POOLS = [
  { key: "REPORTS", label: "학회 리포트", index: "코스피" },
  { key: "KR", label: "국내 대형", index: "KODEX 200" },
  { key: "US", label: "미국 대형", index: "SPY" },
] as const satisfies { key: keyof Lab["slots"]; label: string; index: string }[]
export type Pool = (typeof POOLS)[number]["key"]

export const NO_SWAP = "교체 안 함"
export const slotName = (r: Pick<SlotTest["rows"][number], "pile" | "margin">) =>
  r.margin === NO_SWAP ? `${r.pile}, 교체 안 함` : `${r.pile}, ${r.margin} 교체`

/** Every way tried with ten slots, whether it beat the index or was dropped. */
export const cagrOf = (t: SlotTest, pile: string, margin: string) =>
  [...t.rows, ...t.dropped].find((r) => r.pile === pile && r.margin === margin)?.cagr_pct
export const beating = (t: SlotTest) => t.grid.filter((g) => g.cagr_pct !== null).length

/** Cell background for a gap against the index in %p: red above, blue below, strongest at 20%p. Text stays ink. */
export function tint(gap: number): string {
  const share = Math.round(Math.min(1, Math.abs(gap) / 20) * 30)
  return `color-mix(in oklch, var(${gap >= 0 ? "--up" : "--down"}) ${share}%, transparent)`
}

/** scripts/backtest/slots.py: how far slots may pile up on one share. */
export const PILE_TEXT: Record<string, string> = {
  "한 종목 한 칸": "같은 종목은 한 칸까지만",
  "힘에 비례": "강한 정도만큼 여러 칸",
  "힘의 제곱": "강한 종목에 더 많이 쏠리게",
  "한 종목 집중": "가장 강한 종목이 모든 칸",
}
