import { cn } from "@workspace/ui/lib/utils"

import { STAGE_NAME, STAGE_TEXT } from "@/lib/rotation"
import type { Stage } from "@/lib/schemas"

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
