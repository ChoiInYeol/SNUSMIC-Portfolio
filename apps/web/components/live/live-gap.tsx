"use client"

import { Tick, useFresh } from "@/components/live/live"
import { Signed } from "@/components/signed"
import { gapNow, type Gap } from "@/lib/gap"
import { INSTRUMENTS, type InstrumentKey } from "@/lib/prices/instruments"

/** An index against its moving average, as one number: the published gap until a price arrives. `of` may be the fund that carries the index. */
export function LiveGap({ of, published, next, className }: { of: InstrumentKey; published: Gap; /** The session after the published close. */ next: string; className?: string }) {
  const gap = gapNow(published, useFresh(of), INSTRUMENTS[of].market, next)?.gap ?? published.gap
  return <Tick value={gap}><Signed value={gap} className={className} /></Tick>
}
