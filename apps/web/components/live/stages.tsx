"use client"

import { useId } from "react"

import { InlineScript } from "@/components/inline-script"
import { useNow } from "@/components/live/use-now"

/**
 * For what depends on the hour it is read at, on a page built hours before. The HTML carries one version for each
 * stretch between two `turns` (ms) and a script picks one before the first paint; once the page runs, the clock decides.
 * `at` is a moment in the right stretch, `now` the exact time or null.
 */
export function Stages({ turns, className, children }: { turns: number[]; className?: string; children: (at: Date, now: Date | null) => React.ReactNode }) {
  const now = useNow(), id = useId()
  if (now) return <div className={className}>{children(now, now)}</div>
  const from = [0, ...new Set(turns)].sort((a, b) => a - b)
  return (
    <>
      {from.map((start, i) => <div key={start} data-stage={id} hidden={i > 0} suppressHydrationWarning className={className}>{children(new Date(start), null)}</div>)}
      {from.length > 1 && <InlineScript html={`{const s=${JSON.stringify(from)},n=Date.now();document.querySelectorAll('[data-stage="${id}"]').forEach((e,i)=>{e.hidden=n<s[i]||n>=(s[i+1]??Infinity)})}`} />}
    </>
  )
}
