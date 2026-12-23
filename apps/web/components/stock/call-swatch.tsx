import { cn } from "@workspace/ui/lib/utils"

/** A club's report as the chart marks it, for the legend and the list. */
export function CallSwatch({ strong = false }: { strong?: boolean }) {
  return <span aria-hidden className={cn("h-3 w-4 shrink-0 rounded-[3px] border border-highlight-foreground/35", strong ? "bg-highlight-foreground" : "bg-highlight")} />
}
