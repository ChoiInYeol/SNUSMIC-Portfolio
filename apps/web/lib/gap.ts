import type { Quote } from "@/lib/prices/contract"
import type { Market } from "@/lib/schemas"

import { dayOf } from "./moments.ts"
import { sessionAfter } from "./prices/session.ts"

/**
 * An index against its moving average, now. The pipeline publishes the gap at a close (verdict/factory/live.py: the close over
 * the mean of the last days, that day included); the close and the gap give the level of the average, and the latest
 * price is measured against that. Of the average's own move since then only the day's step is missing: over 1,128 days
 * the figure was off by 0.1%p at the median, and on the wrong side of the line only within 0.1%p of it.
 */
export type Gap = { gap: number; as_of: string }

/** Within this many % of the average the side can still turn with the close. */
export const UNDECIDED = 0.3

/** Null when the quote is not from the published day or the session after it: then the published gap is all we know. */
export function gapNow({ gap, as_of }: Gap, quote: Quote | undefined, market: Market): { gap: number; line: number } | null {
  if (!quote) return null
  const day = dayOf(market, quote.at)
  const close = day === as_of ? quote.price : day === sessionAfter(market, as_of) ? quote.previous : null
  if (!close) return null
  const line = close / (1 + gap / 100)
  return { gap: (quote.price / line - 1) * 100, line }
}

/** What the rule would hold if it decided on this gap: null is too close to call. */
export const leaning = (gap: number): "up" | "down" | null => (Math.abs(gap) < UNDECIDED ? null : gap > 0 ? "up" : "down")
