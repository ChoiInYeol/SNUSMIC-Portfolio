"use client"

import { IconStar, IconStarFilled } from "@tabler/icons-react"
import { Toggle } from "@workspace/ui/components/toggle"
import { cn } from "@workspace/ui/lib/utils"

import { toggleWatch, useWatched } from "./use-shelf"

/** Puts a share on this device's watchlist, or takes it off. `label` writes the word beside the star. */
export function WatchButton({ ticker, name, label = false, className }: { ticker: string; name: string; label?: boolean; className?: string }) {
  const on = useWatched(ticker)
  return (
    <Toggle variant={label ? "outline" : "default"} size={label ? "lg" : "default"} pressed={on} onPressedChange={() => toggleWatch(ticker)} aria-label={`${name} 관심 종목`} className={cn("shrink-0", !label && "aria-pressed:bg-transparent", className)}>
      {on ? <IconStarFilled aria-hidden className="text-chart-4" /> : <IconStar aria-hidden className="text-muted-foreground" />}
      {label && "관심"}
    </Toggle>
  )
}
