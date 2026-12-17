import { cn } from "@workspace/ui/lib/utils"

import type { Stage } from "@/lib/schemas"

// An industry is strong or weak (median RS against 50) and rising or falling (against a month ago).
export const STAGE_TEXT: Record<Stage, string> = {
  주도: "강하고 더 강해짐",
  둔화: "강하지만 식는 중",
  개선: "약하지만 살아나는 중",
  부진: "약하고 더 약해짐",
}
export const STAGE_FILL: Record<Stage, string> = {
  주도: "bg-primary",
  둔화: "bg-[color-mix(in_oklch,var(--primary)_45%,var(--card))]",
  개선: "bg-chart-4",
  부진: "bg-chart-muted",
}

export function StageMark({ stage, className }: { stage: Stage | null; className?: string }) {
  if (!stage) return <span className="text-muted-foreground">–</span>
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap", className)} title={STAGE_TEXT[stage]}>
      <span aria-hidden className={cn("size-2 rounded-full", STAGE_FILL[stage])} />
      {stage}
    </span>
  )
}

/** Marks a share the model book owns. */
export function Held() {
  return <span className="shrink-0 rounded-sm bg-highlight px-1 py-0.5 text-[0.65rem] leading-none font-medium text-highlight-foreground">보유</span>
}
