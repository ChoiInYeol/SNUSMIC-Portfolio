import { cn } from "@workspace/ui/lib/utils"

import type { Factory } from "@/lib/schemas"

export type MarketState = Factory["states"][number]

/** The KOSPI (coloured) and its 200-day average (grey) as they lie in each state: just crossed, or long on one side. */
const SKETCH: Record<MarketState["key"], { average: string; price: string }> = {
  turned_up: { average: "M2 12 C14 14 24 13 38 10", price: "M2 17 L7 20 L12 18 L17 21 L24 13 L28 14 L33 7 L38 3" },
  up: { average: "M2 21 C14 20 26 16 38 11", price: "M2 14 L8 9 L13 12 L20 6 L25 9 L32 3 L38 4" },
  turned_down: { average: "M2 12 C14 9 24 10 38 13", price: "M2 6 L7 3 L12 5 L17 3 L24 11 L28 10 L33 17 L38 21" },
  down: { average: "M2 3 C14 4 26 8 38 13", price: "M2 10 L8 15 L13 12 L20 18 L25 15 L32 21 L38 20" },
}

/** A state of the market as a small drawing, beside its name. */
export function StateSketch({ state, className }: { state: MarketState["key"]; className?: string }) {
  const { average, price } = SKETCH[state]
  return (
    <svg aria-hidden viewBox="0 0 40 24" className={cn("h-6 w-10 shrink-0 overflow-visible", className)} fill="none" strokeLinecap="round" strokeLinejoin="round">
      <path d={average} className="stroke-muted-foreground/55" strokeWidth="1.5" strokeDasharray="0.5 3" />
      <path d={price} className={state.endsWith("up") ? "stroke-up" : "stroke-down"} strokeWidth="1.75" />
    </svg>
  )
}
