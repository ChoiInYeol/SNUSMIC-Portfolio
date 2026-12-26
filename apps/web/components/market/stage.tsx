import { cn } from "@workspace/ui/lib/utils"

import type { Stage } from "@/lib/schemas"

// An industry is strong or weak (median RS against 50) and rising or falling (against a month ago). The data's own names are its keys; a reader sees these.
export const STAGE_NAME: Record<Stage, string> = { 주도: "강세 지속", 둔화: "강세 둔화", 개선: "회복 중", 부진: "약세 지속" }
export const STAGE_TEXT: Record<Stage, string> = {
  주도: "강하고 더 강해지는 업종",
  둔화: "강하지만 약해지는 업종",
  개선: "약하지만 강해지는 업종",
  부진: "약하고 더 약해지는 업종",
}
export const STAGE_FILL: Record<Stage, string> = {
  주도: "bg-primary",
  둔화: "bg-[color-mix(in_oklch,var(--primary)_45%,var(--card))]",
  개선: "bg-chart-4",
  부진: "bg-chart-muted",
}
/** The same colours as values, for what the map paints itself. */
export const STAGE_COLOR: Record<Stage, string> = {
  주도: "var(--primary)",
  둔화: "color-mix(in oklch, var(--primary) 45%, var(--card))",
  개선: "var(--chart-4)",
  부진: "var(--chart-muted)",
}

export function StageDot({ stage }: { stage: Stage }) {
  return <span aria-hidden className={cn("size-2 shrink-0 rounded-full", STAGE_FILL[stage])} />
}

export function StageMark({ stage, className }: { stage: Stage | null; className?: string }) {
  if (!stage) return <span className="text-muted-foreground">–</span>
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap", className)} title={STAGE_TEXT[stage]}>
      <StageDot stage={stage} />
      {STAGE_NAME[stage]}
    </span>
  )
}

/** Marks a share that a followed strategy holds. */
export function Held() {
  return <span className="shrink-0 rounded-sm bg-highlight ended:hidden px-1 py-0.5 text-[0.65rem] leading-none font-medium text-highlight-foreground">보유</span>
}
