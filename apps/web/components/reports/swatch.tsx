import { cn } from "@workspace/ui/lib/utils"

import { RESULTS, UNPRICED } from "@/lib/wall"

/** A square of the wall beside the number it belongs to. Only on the wall itself is it `lit`; elsewhere it stays flat. */
export function Swatch({ look, lit, className }: { look: number; lit?: boolean; className?: string }) {
  const { fill } = RESULTS[look]!
  return <span aria-hidden className={cn("inline-block size-2.5 shrink-0 rounded-[3px]", (lit || look === UNPRICED) && fill, className)} style={lit || look === UNPRICED ? undefined : flat(fill)} />
}

/** A result's colour without its light, which would drown a thin strip or a list. */
export const flat = (fill: string) => ({ background: `var(--${fill})` })
