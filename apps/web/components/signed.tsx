import { cn } from "@workspace/ui/lib/utils"

import { direction, pct } from "@/lib/format"

// The sign is written out, so direction never depends on color alone.
export function Signed({ value, digits = 1, className }: { value: number | null | undefined; digits?: number; className?: string }) {
  const d = direction(value)
  return (
    <span className={cn("tabular-nums", d === "up" && "text-up", d === "down" && "text-down", value == null && "text-muted-foreground", className)}>
      {pct(value, digits)}
    </span>
  )
}
